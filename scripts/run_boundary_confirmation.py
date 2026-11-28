"""Paired timer comparison on tuning images only. Run from the repository root."""
import argparse
import json
import random
import subprocess
import sys
from pathlib import Path

from dart.analysis import score
from dart.dataset import validate_partition
from dart.experiment import validate_trial, wait_idle
from dart.runtime import file_hash, write_json
from dart.settings import implementation_hash
from dart.study import trial
from dart.work_metrics import summarize
from run_final_v1 import CONFIG, DIGEST, decisions

SEEDS = ()
WINDOWS = {'long': [[8, 14]], 'short': [[4, 6], [10, 12], [16, 18]]}
# Rounded healthy tuning p90, from 660 observed successful remote attempts.
FIXED_MS = 264


def cases(cfg):
    for seed in SEEDS:
        schedules = [('healthy', [])] + [(f'{fault}-{shape}', windows)
            for fault in ('disconnect', 'stall') for shape, windows in WINDOWS.items()]
        rng = random.Random(seed)
        rng.shuffle(schedules)
        for condition, windows in schedules:
            variants = ['local', 'dart-reserved', 'adaptive-reserved', 'fixed-reserved']
            rng.shuffle(variants)
            for variant in variants:
                base = cfg['variants'].get(variant, {'policy': 'fixed', 'fixed_ms': FIXED_MS})
                params = dict(cfg['base_parameters'])
                params.update(base, purpose='evaluation')
                params.pop('trial_timeout')
                if variant != 'local':
                    params.update(recovery_dispatch='reserved', arrival_reserve_prefixes=2)
                scenario = condition.split('-')[0]
                spec = trial(dict(policy=params['policy'], seed=seed, rate=cfg['rate'],
                    duration=cfg['duration'], deadline_ms=cfg['deadline_ms'], block=f'{seed}-{condition}',
                    scenario=scenario, stall_intervals_seconds=windows if scenario=='stall' else [],
                    response_hold_ms=cfg['response_hold_ms'] if scenario=='stall' else 0))
                if scenario=='disconnect':
                    spec['outage_intervals_seconds']=windows
                validate_trial(spec, cfg['duration'])
                yield dict(seed=seed, condition=condition, variant=variant, params=params, spec=spec)


def audit(report, case, cfg, spec_path, ids):
    spec, params = case['spec'], case['params']
    records = report['records']
    assert report['trial_sha256']==file_hash(spec_path)
    assert report['profile_sha256']==cfg['profile_sha256']
    assert report['input_manifest_sha256']==cfg['confirmation_manifest_hash']
    assert report['arrival_offsets']==spec['arrivals_seconds']
    assert all(report['configuration'][k]==v for k,v in params.items())
    assert [(r['image_id'],r['label']) for r in records]==ids
    s = score(records)
    assert s==report['summary'] and s['failed']==0
    work = summarize(records, params['policy'], cfg['duration'])
    assert work==report['work']
    assert all(report[k]<=cap for k,cap in [('pending_peak_requests',8),('remote_peak_requests',8),
                                            ('activation_committed_peak_bytes',16777216)])
    assert all(report[k]==0 for k in ('activation_remaining_bytes','activation_reserved_remaining_bytes','remote_remaining_requests'))
    for r in records:
        assert not r.get('prefix_attempt',{}).get('error')
        assert not any(a.get('error') for a in r['attempts'] if a['path']=='local')
    windows=spec['outage_intervals_seconds']
    events=report['fault_events']
    assert [(e['unavailable'],e['scheduled_offset']) for e in events]==[
        pair for start,end in windows for pair in [(True,start),(False,end)]]
    bounds=[0]+[x for pair in windows for x in pair]+[cfg['duration']]
    phases={f'{a}-{b}':score([r for r,t in zip(records,spec['arrivals_seconds']) if a<=t<b])
            for a,b in zip(bounds,bounds[1:])}
    cuts=[]
    for i in range(0,len(events),2):
        down,up=(report['source_start']+e['actual_offset'] for e in events[i:i+2])
        end=report['source_start']+(events[i+2]['actual_offset'] if i+2<len(events) else cfg['duration']+cfg['deadline_ms']/1000)
        hits=[]; recovered=[]; fresh=[]
        for r in records:
            for a in r['attempts']:
                if a['path']!='remote':
                    continue
                if a.get('error') and a['started']<=down<=a['ended']:
                    hits.append(r['request_id'])
                    if r['winner']=='local' and down<=r['completion']<=r['deadline']:
                        recovered.append(r['request_id'])
                if up<=r['arrival'] and a['ended']<end and a.get('prediction') is not None:
                    fresh.append((a['ended']-up)*1000)
        cuts.append(dict(interrupted=hits,recovered=recovered,first_fresh_ms=min(fresh,default=None)))
    return dict(seed=case['seed'],condition=case['condition'],variant=case['variant'],summary=s,
                phases=phases,source_ms=work['source_execution_ms_per_submission'],work=work,cuts=cuts,
                remote_wins=sum(r['winner']=='remote' for r in records))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--host',required=True)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--session',choices=['A','B'],required=True)
    args=p.parse_args()
    assert file_hash(CONFIG)==DIGEST
    cfg=json.loads(CONFIG.read_text())
    assert implementation_hash()==cfg['implementation_sha256'] and file_hash(Path(cfg['profile']))==cfg['profile_sha256']
    global SEEDS
    root=Path('configs/studies/boundary-confirm-v1')
    frozen=json.loads((root/'protocol.json').read_text())
    assert file_hash(Path(__file__))==frozen['runner_sha256']
    SEEDS=frozen['sessions'][args.session]
    identity=json.loads(Path(cfg['profile']).read_text())['identity']
    out=args.output
    out.mkdir(parents=True,exist_ok=False)
    points=[(25,500),(30,500),(25,400)]
    pools=[]
    for rate,deadline in points:
        point_cfg=dict(cfg,rate=rate,deadline_ms=deadline)
        pools.append([dict(c,rate=rate,deadline_ms=deadline) for c in cases(point_cfg)])
    plan=[]
    rng=random.Random(1001000+SEEDS[0])
    for index in range(len(pools[0])):
        order=list(range(len(points)))
        rng.shuffle(order)
        plan.extend(pools[j][index] for j in order)
    assert len(plan)==120
    assert all(len({(c['rate'],c['deadline_ms']) for c in plan[i:i+3]})==3
               for i in range(0,len(plan),3))
    write_json(out/'plan.json',plan)
    rows=[]
    for case in plan:
        cfg.update(rate=case['rate'],deadline_ms=case['deadline_ms'])
        name='{rate}-{deadline_ms}-{seed}-{condition}-{variant}'.format(**case)
        manifest=root/(str(case['seed'])+'.json')
        cfg['confirmation_manifest_hash']=frozen['manifests'][str(case['seed'])]
        assert file_hash(manifest)==cfg['confirmation_manifest_hash']
        validate_partition(manifest,'evaluation')
        population=json.loads(manifest.read_text())['records']
        spec_path=out/(name+'-input.json')
        dst=out/(name+'.json')
        write_json(spec_path,case['spec'])
        wait_idle(args.host,50052,identity,probe_timeout=2.2)
        cmd=[sys.executable,'-m','dart.queued','--trial',str(spec_path),'--profile',cfg['profile'],
             '--manifest',str(manifest),'--dataset-root','data/imagenet','--host',args.host,'--port','50052','--output',str(dst)]
        for k,v in case['params'].items():
            cmd.extend(['--'+k.replace('_','-'),str(v)])
        with (out/(name+'.log')).open('w') as log:
            subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT,check=True,timeout=180)
        sample=random.Random(case['seed']).sample(population,len(case['spec']['arrivals_seconds']))
        row=audit(json.loads(dst.read_text()),case,cfg,spec_path,[(r['path'],r['label']) for r in sample])
        row.update(rate=case['rate'],deadline_ms=case['deadline_ms'])
        rows.append(row)
        write_json(out/'rows.json',rows)
        print(name,flush=True)
    for rate,deadline in points:
        decisions([r for r in rows if (r['rate'],r['deadline_ms'])==(rate,deadline)])
    for r in rows:
        if r['condition'].startswith('disconnect'):
            ref=next(b for b in rows if (b['rate'],b['deadline_ms'],b['seed'],b['condition'],b['variant'])==(r['rate'],r['deadline_ms'],r['seed'],r['condition'],'local'))
            r['service_pass'] &= all(s[k]>=ref['phases'][phase][k] for phase,s in r['phases'].items()
                                    for k in ('deadline_completion_rate','J'))
        r['efficiency_pass']=r['service_pass'] and r['source_delta_vs_local']<0
    write_json(out/'decision.json',rows)


if __name__=='__main__':
    main()

