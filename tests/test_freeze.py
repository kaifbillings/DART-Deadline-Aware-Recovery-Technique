import hashlib,json,tempfile,unittest
from pathlib import Path
from dart.partitions import partition
from dart.dataset import load_records
from dart.calibrate import calibration_records
from dart.service import HelperServer

class FreezeTests(unittest.TestCase):
 def test_balanced_disjoint_deterministic_and_prior_exposure(self):
  records=[{'path':f'{c}/{i}.jpg','label':c} for c in range(3) for i in range(8)]
  seen={'0/7.jpg','1/6.jpg'}
  result=partition(records,seen,'seed',(2,2,2,2))
  self.assertEqual(result,partition(list(reversed(records)),seen,'seed',(2,2,2,2)))
  all_paths=[r['path'] for rows in result.values() for r in rows]
  self.assertEqual(len(set(all_paths)),24)
  self.assertTrue(seen <= {r['path'] for r in result['development']})
  for rows in result.values():
   self.assertEqual([sum(r['label']==c for r in rows) for c in range(3)],[2,2,2])
  with self.assertRaises(ValueError): partition(records,{'0/0.jpg','0/1.jpg','0/2.jpg'},'seed',(2,2,2,2))
 def test_mutation_and_heldout_calibration_rejected(self):
  with tempfile.TemporaryDirectory() as d:
   root=Path(d); image=root/'x.jpg';image.write_bytes(b'original')
   record={'path':'x.jpg','label':0,'sha256':hashlib.sha256(b'original').hexdigest()}
   p=root/'manifest.json'; data={'dataset':'ILSVRC2012 validation','partition':'evaluation','partition_schema':1,'records':[record]}
   p.write_text(json.dumps(data))
   with self.assertRaises(ValueError): calibration_records(p,root,0)
   self.assertEqual(len(load_records(p,root,1)),1)
   image.write_bytes(b'modified')
   with self.assertRaises(ValueError): load_records(p,root,1)
 def test_helper_peer_allowlist(self):
  import threading
  from types import SimpleNamespace
  import torch
  from dart.connectivity import probe
  model=SimpleNamespace(identity={},device=torch.device('cpu'))
  with HelperServer(('127.0.0.1',0),model,allowed_peer='192.0.2.1') as server:
   thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
   try:
    with self.assertRaises((OSError,EOFError)):
     probe('127.0.0.1',server.server_address[1],1,{})
   finally: server.shutdown();thread.join()

 def test_purpose_and_frozen_settings_cannot_be_overridden(self):
  from types import SimpleNamespace
  from dart.dataset import validate_partition
  from dart.settings import apply_settings, KEYS, implementation_hash
  with tempfile.TemporaryDirectory() as d:
   root=Path(d); f=root/'input.json'; f.write_text(json.dumps({'partition':'evaluation','partition_schema':1,'count':0,'records':[]}))
   with self.assertRaises(ValueError): validate_partition(f,'tuning')
   with self.assertRaises(ValueError): validate_partition(f,'development')
   validate_partition(f,'evaluation')
   settings=root/'settings.json'; h=hashlib.sha256(f.read_bytes()).hexdigest()
   settings.write_text(json.dumps({'schema':1,'implementation_sha256':implementation_hash(),'parameters':dict.fromkeys(KEYS,1),'inputs':{k+'_sha256':h for k in ('plan','profile','manifest')}}))
   args=SimpleNamespace(settings=str(settings),plan=str(f),profile=str(f),manifest=str(f))
   for override in ('--fixed-ms=12', '--capacity-fallback=local', '--arrival-reserve-prefixes=2', '--early-admission-reserve-slots=3', '--admission-resume-pending=1', '--admission-scheduling=per_request', '--recovery-dispatch=reserved'):
    with self.assertRaises(ValueError): apply_settings(args,[override])
   apply_settings(args,[])
   f.write_text('changed')
   with self.assertRaises(ValueError): apply_settings(args,[])
 def test_tuning_and_evaluation_traces_are_independent(self):
  from dart.planning import make_plan
  from dart.experiment import validate_plan
  tune=make_plan(40,25,3,seed_start=1000,purpose='tuning',jitter=True)
  final=make_plan(40,25,3,seed_start=10000,purpose='evaluation',jitter=True)
  validate_plan(tune);validate_plan(final)
  signatures=lambda p:{tuple(t['arrivals_seconds']) for t in p['runs']}
  self.assertFalse(signatures(tune)&signatures(final))

 def test_incomplete_calibration_cannot_be_frozen(self):
  from dart.freeze_settings import derive
  for data in ({'kind':'invalid_calibration'}, {'kind':'representative_calibration','full':{'count':999}}):
   with self.assertRaises(ValueError): derive(data)

class LoadedProfileTests(unittest.TestCase):
 def test_explicit_loaded_budget_and_legacy_profile(self):
  from types import SimpleNamespace
  from unittest.mock import patch
  from dart.profile import load_costs
  identity={'weights':'test'};model=SimpleNamespace(identity=identity,device='cpu')
  environment=dict.fromkeys(('device','machine','hostname','platform','torch','torchvision','threads','precision'),'test')
  with tempfile.TemporaryDirectory() as d,patch('dart.profile.manifest',return_value=environment):
   path=Path(d)/'profile.json'
   profile={'cost_contract':'host_return_v1','identity':identity,'environment':environment,'full':{'p95_ms':40},'splits':{'layer2':{'prefix':{'p95_ms':20},'host_suffix':{'p95_ms':30}}}}
   path.write_text(json.dumps(profile));self.assertEqual(load_costs(path,model,'layer2'),{'full':.04,'prefix':.02,'suffix':.03})
   profile['splits']['layer2']['prefix']={'budget_ms':27,'selection':'maximum context p99'}
   path.write_text(json.dumps(profile));self.assertEqual(load_costs(path,model,'layer2')['prefix'],.027)
   profile['splits']['layer2']['prefix']['budget_ms']=-1
   path.write_text(json.dumps(profile))
   with self.assertRaises(ValueError):load_costs(path,model,'layer2')
