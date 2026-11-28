import threading,time,unittest
from concurrent.futures import ThreadPoolExecutor
import torch
from dart.models import SplitResNet
from dart.service import HelperServer
from dart.connectivity import probe
from dart.recovery import remote_attempt
from dart.study import plans,trial
from dart.work_metrics import summarize

class StudyTests(unittest.TestCase):
 def test_stalls_hold_responses_without_closing_or_blocking_health(self):
  torch.set_num_threads(1); model=SplitResNet(weights='random');act=model.prefix(model.input(),'layer3').cpu()
  with HelperServer(('127.0.0.1',0),model,max_response_hold_ms=500) as server:
   thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
   try:
    metadata=dict(type='infer',run_id='test',request_id='1',identity=model.identity,split='layer3',response_hold_ms=500)
    with ThreadPoolExecutor(1) as pool:
     f=pool.submit(remote_attempt,'127.0.0.1',server.server_address[1],3,metadata,act)
     time.sleep(.1);start=time.perf_counter();self.assertEqual(probe('127.0.0.1',server.server_address[1],1,model.identity),server.instance_id)
     self.assertLess(time.perf_counter()-start,.4);result=f.result();self.assertIsNone(result['error']);self.assertGreaterEqual(result['ended']-result['started'],.5)
    metadata['response_hold_ms']=501
    self.assertIsNotNone(remote_attempt('127.0.0.1',server.server_address[1],1,metadata,act)['error'])
   finally:server.shutdown();thread.join()
 def test_screen_is_paired_and_search_budget_equal(self):
  screen,tuning=plans({'splits':{'layer3':{'split_end_to_end':{'p95_ms':100}}}})
  self.assertEqual(len(screen),24);self.assertEqual(len(tuning),24)
  for block in {c['block'] for c in screen+tuning}:
   group=[c for c in screen+tuning if c['block']==block]
   self.assertTrue(all(trial(c)['arrivals_seconds']==trial(group[0])['arrivals_seconds'] for c in group))
  for policy in ('fixed','adaptive','deadline'):
   self.assertEqual(sum(c['policy']==policy for c in tuning),6)
 def test_work_includes_late_losing_continuations_and_unknown_helper(self):
  records=[dict(deadline=1,status='completed',completion=.7,winner='remote',prefix_attempt={'started':0,'ended':.1},attempts=[{'path':'remote','prediction':1,'ended':.7,'compute_ms':10},{'path':'local','started':.6,'ended':1.1,'compute_ms':500}])]
  work=summarize(records,'deadline',1)
  self.assertAlmostEqual(work['source_execution_ms'],600);self.assertEqual(work['nonwinning_continuation_ms'],500);self.assertEqual(work['continuations_with_observed_timely_remote_result'],1)
  records[0]['attempts'][0]['compute_ms']=None
  self.assertEqual(summarize(records,'deadline',1)['unknown_helper_attempts'],1)

 def test_adaptive_learns_successful_reply_after_local_wins(self):
  import asyncio
  from types import SimpleNamespace
  from dart.queued import execute
  torch.set_num_threads(1); model=SplitResNet(weights='random')
  with HelperServer(('127.0.0.1',0),model,response_delay=.4) as server:
   thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
   args=SimpleNamespace(max_live=4,activation_limit_bytes=4000000,fixed_ms=1,rate=1,duration=.6,seed=0,arrivals='fixed',deadline_ms=1000,label=None,policy='adaptive',split='layer3',host='127.0.0.1',port=server.server_address[1],transport_timeout=2,margin_ms=0,health_interval=.1,health_timeout=1,arrival_offsets=[0],fault_intervals=[])
   try: report=asyncio.run(execute(args,model,{'full':.1,'prefix':.05,'suffix':.05},[model.input()]))
   finally: server.shutdown();thread.join()
  self.assertEqual(report['records'][0]['winner'],'local')
  self.assertEqual(report['adaptive_success_observations'],1)

 def test_preflight_uses_calibrated_probe_timeout(self):
  from unittest.mock import patch
  from dart.experiment import wait_idle
  with patch('dart.experiment.probe',return_value='instance') as fake:
   self.assertEqual(wait_idle('host',1,{},probe_timeout=1.2),'instance')
   self.assertEqual(fake.call_args.args[2],1.2)
