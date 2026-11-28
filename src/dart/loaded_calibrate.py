"""Calibration-only FIFO timing under load, including dormant continuations.

Budget selection is the maximum context p99, specified before measurement.
No helper, tuning labels, or evaluation images are used to select budgets.
"""
import argparse
import asyncio
import time
from pathlib import Path
from collections import defaultdict

from .calibrate import stats
from .dataset import load_records, validate_partition
from .models import SplitResNet
from .queued import LocalQueue
from .runtime import configure, device_for, file_hash, manifest, write_json
from .settings import implementation_hash


async def run(args, model, inputs, image_ids):
    environment = await asyncio.to_thread(manifest, model.device)
    queue = LocalQueue()
    worker = asyncio.create_task(queue.worker())
    phases = []
    dispatch = []
    lag = []
    running = True
    async def tick():
        while running:
            due = time.perf_counter() + .001
            await asyncio.sleep(.001)
            lag.append(max(0, (time.perf_counter()-due)*1000))
    ticker = asyncio.create_task(tick())
    async def call(fn):
        result = await queue.submit(fn, 0).future
        if 'error' in result:
            raise RuntimeError(result['error'])
        dispatch.append(result['dispatch_delay_ms'])
        return result
    def elapsed(r):
        return (r['ended']-r['started'])*1000
    def envelope(contexts):
        return {'budget_ms':max(c['p99_ms'] for c in contexts),
                'selection':'maximum context p99; not a worst-case guarantee', 'contexts':contexts}
    try:
        expected = []
        # Establish references outside timed phases, and warm source paths.
        for x in inputs:
            r=await call(lambda x=x:model.full(x).cpu())
            expected.append(int(r['value'].argmax()))
        for split in ('layer2','layer3'):
            a=(await call(lambda:model.prefix(inputs[0],split).cpu()))['value']
            await call(lambda:model.suffix(a,split).cpu())
        dispatch.clear();lag.clear()
        contexts = [('layer2','full'),('layer2','prefix'),('layer2','mixed'),('layer3','prefix'),('layer3','mixed')]
        if getattr(args, 'include_capacity_mix', False):
            contexts += [('layer2','capacity_mix'), ('layer3','capacity_mix')]
        for rate in (10,25):
            for split,mode in contexts:
                samples=defaultdict(list);tasks=[];origin=time.perf_counter()
                async def request(i,x):
                    if mode=='full' or (mode=='capacity_mix' and i%2==0):
                        r=await call(lambda:model.full(x).cpu());samples['full'].append(elapsed(r))
                        if int(r['value'].argmax())!=expected[i]:raise ValueError('Full prediction mismatch')
                    else:
                        r=await call(lambda:model.prefix(x,split).cpu());samples['prefix'].append(elapsed(r))
                        if (mode=='mixed' and i%2==0) or (mode=='capacity_mix' and i%4==1):
                            activation=r['value']
                            # Half of prefixes receive delayed continuation, alongside future arrivals.
                            if mode=='mixed':
                                await asyncio.sleep(.18 if rate==10 else .36)
                            r=await call(lambda:model.suffix(activation,split).cpu());samples['suffix'].append(elapsed(r))
                            samples['suffix_queue_wait'].append((r['started']-r['queued_at'])*1000)
                            if int(r['value'].argmax())!=expected[i]:raise ValueError('Split prediction mismatch')
                for i,x in enumerate(inputs):
                    await asyncio.sleep(max(0,origin+i/rate-time.perf_counter()))
                    tasks.append(asyncio.create_task(request(i,x)))
                results=await asyncio.gather(*tasks,return_exceptions=True)
                errors=[r for r in results if isinstance(r,BaseException)]
                if errors:raise errors[0]
                phases.append({'rate':rate,'split':split,'mode':mode,'stats':{k:stats(v) for k,v in samples.items()}})
                print(f'Loaded calibration: {rate}/s {split} {mode}',flush=True)
        for split in ('layer2','layer3'):
            samples=[]
            for i in range(20):
                a=(await call(lambda:model.prefix(inputs[i],split).cpu()))['value']
                await asyncio.sleep(1)
                r=await call(lambda:model.suffix(a,split).cpu());samples.append(elapsed(r))
                if int(r['value'].argmax())!=expected[i]:raise ValueError('Dormant continuation mismatch')
            phases.append({'rate':0,'split':split,'mode':'dormant_1s','stats':{'suffix':stats(samples)}})
            print(f'Loaded calibration: {split} dormant',flush=True)
        splits={}
        for split in ('layer2','layer3'):
            splits[split]={key:envelope([p['stats'][metric] for p in phases if p['split']==split and metric in p['stats']]) for key,metric in [('prefix','prefix'),('host_suffix','suffix')]}
        return {'kind':'loaded_calibration_v4' if getattr(args, 'include_capacity_mix', False) else 'loaded_calibration_v3','cost_contract':'host_return_v1','identity':model.identity,
                'environment':environment,'implementation_sha256':implementation_hash(),
                'input_manifest_sha256':file_hash(args.manifest),'image_ids':image_ids,
                'configuration':vars(args),'phases':phases,'splits':splits,
                'full':envelope([p['stats']['full'] for p in phases if 'full' in p['stats']]),
                'local_dispatch':stats(dispatch),'event_loop_lag':stats(lag),
                'limitation':'Local source timing only. Fixed 10/25 per-second loads; 50% delayed continuations and 20 dormant samples per split. Dynamic clocks. No formal hard deadline guarantee.'}
    finally:
        running=False
        await ticker
        await queue.queue.join()
        queue.queue.put_nowait(None)
        await worker
        queue.executor.shutdown()


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--manifest',required=True)
    p.add_argument('--dataset-root',required=True)
    p.add_argument('--output',required=True)
    p.add_argument('--count',type=int,default=200)
    p.add_argument('--include-capacity-mix',action='store_true',
                   help='Add 50% full / 25% prefix+immediate suffix / 25% prefix-only contexts')
    args=p.parse_args()
    if args.count<20:raise ValueError('At least twenty calibration images required')
    if Path(args.output).exists():raise FileExistsError(args.output)
    validate_partition(args.manifest,'calibration')
    configure('.cache/torch')
    model=SplitResNet('resnet50','pretrained',device_for('cuda'))
    records=load_records(args.manifest,args.dataset_root,args.count,6000)
    if len(records)!=args.count:raise ValueError('Insufficient calibration images')
    inputs=[model.input(p,6000) for p,_,_ in records]
    report=asyncio.run(run(args,model,inputs,[i for _,_,i in records]))
    write_json(args.output,report)

if __name__=='__main__':main()
