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
