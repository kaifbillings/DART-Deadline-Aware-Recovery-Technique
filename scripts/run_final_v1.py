"""Run one frozen session. Verification always uses the tuning partition."""
import argparse
import json
from pathlib import Path
import random
import subprocess
import sys

from dart.analysis import score
from dart.dataset import validate_partition
from dart.experiment import validate_trial, wait_idle
from dart.runtime import file_hash, write_json
from dart.settings import implementation_hash
from dart.study import trial
from dart.work_metrics import summarize

CONFIG = Path('configs/studies/final-v1/protocol.json')
DIGEST = '079cf8a093999da8614d260c0a52c155de888eae955c35a76414efa28b794983'


def make_cases(cfg, seeds, purpose):
    cases = []
    for seed in seeds:
        conditions = cfg['conditions'].copy()
        random.Random(f'condition-{seed}').shuffle(conditions)
        for condition in conditions:
            variants = list(cfg['variants'])
            random.Random(f'{seed}-{condition}').shuffle(variants)
            for variant in variants:
                params = dict(cfg['base_parameters'], **{})
                params.update(cfg['variants'][variant], purpose=purpose)
                params.pop('trial_timeout')
                spec = trial(dict(policy=params['policy'], seed=seed, rate=cfg['rate'],
                    duration=cfg['duration'], deadline_ms=cfg['deadline_ms'], block=f'{seed}-{condition}',
                    scenario=condition, stall_intervals_seconds=[cfg['window_seconds']] if condition=='reply_stall' else [],
                    response_hold_ms=cfg['response_hold_ms'] if condition=='reply_stall' else 0))
                if condition=='disconnect':
                    spec['outage_intervals_seconds']=[cfg['window_seconds']]
                validate_trial(spec,cfg['duration'])
                cases.append(dict(variant=variant,condition=condition,seed=seed,spec=spec,params=params))
    return cases


def audit(report, case, spec_path, cfg, manifest_hash, expected_ids):
    spec,params = case['spec'],case['params']
    records=report['records']
    assert report['trial_sha256']==file_hash(spec_path) and report['input_manifest_sha256']==manifest_hash
    assert report['profile_sha256']==cfg['profile_sha256']
    assert all(report['configuration'][k]==v for k,v in params.items())
    assert report['arrival_offsets']==spec['arrivals_seconds']
    assert [(r['image_id'],r['label']) for r in records]==expected_ids
    assert report['summary']==score(records) and report['summary']['failed']==0
    work=summarize(records,params['policy'],cfg['duration'])
    assert report['work']==work
    peaks=[report[k] for k in ('pending_peak_requests','remote_peak_requests','activation_committed_peak_bytes')]
    assert all(v<=limit for v,limit in zip(peaks,[8,8,16777216]))
    assert all(report[k]==0 for k in ('activation_remaining_bytes','activation_reserved_remaining_bytes','remote_remaining_requests'))
    events=report['fault_events']
    if case['condition']=='disconnect':
        assert [(e['unavailable'],e['scheduled_offset']) for e in events]==[(True,8),(False,14)]
    else:
        assert not events
    phases={}
    for name,left,right in [('before',0,8),('during',8,14),('after',14,24)]:
        group=[r for r,t in zip(records,spec['arrivals_seconds']) if left<=t<right]
        phases[name]=dict(score=score(group),source_ms=summarize(group,params['policy'],right-left)['source_execution_ms_per_submission'])
    fresh=[]; interrupted=[]; recovered=[]; remote_errors=0
    for r in records:
        assert not r.get('prefix_attempt',{}).get('error')
        for a in r['attempts']:
            if a['path']!='remote':
                assert not a.get('error')
                continue
            remote_errors+=bool(a.get('error'))
            if events:
                down,up=[report['source_start']+e['actual_offset'] for e in events]
                if a.get('error') and a['started']<=down<=a['ended']:
                    interrupted.append(r['request_id'])
                    if r['winner']=='local' and down<=r['completion']<=r['deadline']:
                        recovered.append(r['request_id'])
                if r['arrival']>=up and a.get('prediction') is not None:
                    fresh.append(1000*(a['ended']-up))
    return dict(seed=case['seed'],condition=case['condition'],variant=case['variant'],
                summary=report['summary'],source_ms=work['source_execution_ms_per_submission'],
                phases=phases,peaks=peaks,remote_errors=remote_errors,interrupted=interrupted,
                recovered=recovered,first_fresh_ms=min(fresh,default=None))


def decisions(rows):
    refs={(r['seed'],r['condition']):r for r in rows if r['variant']=='local'}
    for r in rows:
        ref=refs[r['seed'],r['condition']]
        scopes=[(r['summary'],ref['summary'])]
        if r['condition']=='disconnect':
            scopes.extend((v['score'],ref['phases'][name]['score']) for name,v in r['phases'].items())
        r['service_pass']=all(s[k]>=base[k] for s,base in scopes for k in ('J','deadline_completion_rate'))
        r['source_delta_vs_local']=r['source_ms']-ref['source_ms']
    return rows


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('mode',choices=['verify','evaluate'])
    p.add_argument('--session',choices=['A','B'])
    p.add_argument('--release-held-out',action='store_true')
    p.add_argument('--host',required=True)
    p.add_argument('--output',required=True,type=Path)
    args=p.parse_args()
    if args.mode=='evaluate' and not (args.session and args.release_held_out):
        p.error('Evaluation requires a session and explicit held-out release.')
    if args.mode=='verify' and (args.session or args.release_held_out):
        p.error('Verification only accepts tuning inputs.')
    assert file_hash(CONFIG)==DIGEST
    cfg=json.loads(CONFIG.read_text())
    purpose='tuning' if args.mode=='verify' else 'evaluation'
    part=cfg['partitions'][purpose]
    manifest=Path('configs/frozen/imagenet-partitions-v1')/part['file']
    assert file_hash(manifest)==part['sha256'] and file_hash(Path(cfg['profile']))==cfg['profile_sha256']
    assert implementation_hash()==cfg['implementation_sha256']
    validate_partition(manifest,purpose)
    population=json.loads(manifest.read_text())['records']
    seeds=cfg['verification_seeds'] if args.mode=='verify' else cfg['session_seeds'][args.session]
    cases=make_cases(cfg,seeds,purpose)
    out=args.output
    out.mkdir(parents=True,exist_ok=False)
    write_json(out/'plan.json',dict(protocol_sha256=DIGEST,mode=args.mode,session=args.session,cases=cases))
    identity=json.loads(Path(cfg['profile']).read_text())['identity']
    rows=[]
    for case in cases:
        name=f"{case['seed']}-{case['condition']}-{case['variant']}"
        spec_path=out/(name+'-input.json')
        dst=out/(name+'.json')
        write_json(spec_path,case['spec'])
        wait_idle(args.host,50052,identity,probe_timeout=2.2)
        command=[sys.executable,'-m','dart.queued','--trial',str(spec_path),'--profile',cfg['profile'],
                 '--manifest',str(manifest),'--dataset-root','data/imagenet','--host',args.host,'--port','50052','--output',str(dst)]
        for k,v in case['params'].items():
            command.extend(['--'+k.replace('_','-'),str(v)])
        with (out/(name+'.log')).open('w') as log:
            subprocess.run(command,stdout=log,stderr=subprocess.STDOUT,timeout=180,check=True)
        sampled=random.Random(case['seed']).sample(population,len(case['spec']['arrivals_seconds']))
        row=audit(json.loads(dst.read_text()),case,spec_path,cfg,part['sha256'],[(r['path'],r['label']) for r in sampled])
        rows.append(dict(report_sha256=file_hash(dst),**row))
        write_json(out/'rows.json',rows)
        print(f'{len(rows)}/{len(cases)} {name} timely={row["summary"]["deadline_completion_rate"]}',flush=True)
    write_json(out/'decision.json',decisions(rows))


if __name__=='__main__':
    main()
