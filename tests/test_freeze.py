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
  helper=object.__new__(HelperServer); helper.allowed_peer='192.0.2.1'
  self.assertTrue(helper.verify_request(None,('192.0.2.1',1234)))
  self.assertFalse(helper.verify_request(None,('192.0.2.2',1234)))
