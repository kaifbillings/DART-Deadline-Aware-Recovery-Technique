"""Check actual CUDA host-activation lifetimes while completed jobs remain referenced."""
import argparse,asyncio,gc,weakref
from pathlib import Path
from dart.lifecycle import ActivationStore
from dart.models import SplitResNet
from dart.queued import LocalQueue
from dart.runtime import configure,device_for,manifest,write_json
from dart.settings import implementation_hash
p=argparse.ArgumentParser();p.add_argument('--output',required=True);a=p.parse_args()
if Path(a.output).exists():raise FileExistsError(a.output)
configure('.cache/torch');model=SplitResNet('resnet50','pretrained',device_for('cuda'))
x=model.input(seed=7100);expected=int(model.full(x).cpu().argmax())
async def check():
 queue=LocalQueue();worker=asyncio.create_task(queue.worker());jobs=[];checks=[]
 try:
  for split in ('layer2','layer3'):
   store=ActivationStore(16*1024*1024)
   prefix=queue.submit(lambda:model.prefix(x,split).cpu(),0);jobs.append(prefix)
   result=await prefix.future;activation=result.pop('value');reference=weakref.ref(activation)
   assert store.retain(split,activation)
   tensor=store.acquire(split)
   suffix=queue.submit(lambda tensor=tensor:model.suffix(tensor,split).cpu(),0,lambda:store.release(split));jobs.append(suffix)
   tensor=None;activation=None
   result=await suffix.future;prediction=int(result.pop('value').argmax())
   await queue.queue.join();store.release(split);gc.collect()
   assert prediction==expected and store.used==0 and reference() is None
   assert all(job.fn is None and job.finalize is None for job in jobs)
   checks.append(dict(split=split,prediction_agrees=True,activation_object_collected=True,
                      completed_jobs_still_referenced=len(jobs),activation_peak_bytes=store.peak,activation_remaining_bytes=store.used))
  return checks
 finally:
  queue.queue.put_nowait(None);await worker;queue.executor.shutdown()
checks=asyncio.run(check())
write_json(a.output,dict(kind='synthetic_cuda_activation_lifetime_check',checks=checks,identity=model.identity,
 environment=manifest(model.device),implementation_sha256=implementation_hash(),evaluation_images_used=0))
print(checks)
