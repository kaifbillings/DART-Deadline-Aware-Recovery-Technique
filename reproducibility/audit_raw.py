"""Audit raw archives locally, without images, PyTorch, or hardware."""
import argparse
import hashlib
import json
from pathlib import Path
import random
import tarfile
import gzip
import shutil
import tempfile
from contextlib import contextmanager
from reproduce import ROOT, HERE, read, require, same, sha, checked_rows, key, verify_files
from dart.analysis import score
from dart.work_metrics import summarize


@contextmanager
def open_archive(path):
    # A disk-backed temporary tar avoids repeatedly inflating a large gzip file
    # when paired trial order differs from archive member order. No member paths
    # are extracted, and the temporary file is removed on exit.
    with tempfile.TemporaryFile(suffix='.tar') as scratch:
        with gzip.open(path,'rb') as source:
            shutil.copyfileobj(source,scratch,1024*1024)
        scratch.seek(0)
        with tarfile.open(fileobj=scratch,mode='r:') as tar:
            yield tar


def audit(archives):
    inventory=verify_files();count=0;peaks=[0,0,0]
    for asset in inventory['raw_assets']:
        path=archives/asset['name']
        require(path.is_file() and sha(path)==asset['sha256'],f"Missing or changed archive: {path}")
        print(f'Auditing {asset["name"]}',flush=True)
        with open_archive(path) as tar:
            members={m.name:m for m in tar.getmembers() if m.isfile()}
            def load(name):
                f=tar.extractfile(members[name]);return json.load(f)
            for session in asset['sessions']:
                folder=session['prefix'];stage=asset['stage']
                plan=load(folder+'/plan.json');cases=plan['cases'] if isinstance(plan,dict) else plan
                recorded=load(folder+'/decision.json')
                expected=[r for r in checked_rows(stage) if r['seed'] in session['seeds']]
                require(same(recorded,expected),f'{folder}: decision export differs')
                index={key(r):r for r in expected}
                require(len(cases)==len(index),f'{folder}: plan count differs')
                if stage=='boundary':
                    require(all(len({(c['rate'],c['deadline_ms']) for c in cases[i:i+3]})==3 for i in range(0,len(cases),3)),'Operating points are not interleaved')
                for c in cases:
                    name=(f"{c['rate']}-{c['deadline_ms']}-" if stage=='boundary' else '')+f"{c['seed']}-{c['condition']}-{c['variant']}"
                    report=load(folder+'/'+name+'.json');raw_spec=tar.extractfile(members[folder+'/'+name+'-input.json']).read();spec=json.loads(raw_spec)
                    require(report['trial_sha256']==hashlib.sha256(raw_spec).hexdigest(),'Trial digest differs')
                    require(spec==c['spec'] and report['arrival_offsets']==spec['arrivals_seconds'],'Arrival schedule differs')
                    require(all(report['configuration'][k]==v for k,v in c['params'].items()),'Policy parameters differ')
                    cfg=read(ROOT/'configs/studies/final-v1/protocol.json')
                    require(report['profile_sha256']==cfg['profile_sha256'],'Profile differs')
                    require(report['identity']==read(ROOT/cfg['profile'])['identity'],'Model identity differs')
                    manifest=ROOT/('configs/frozen/imagenet-partitions-v1/evaluation.json' if stage=='initial' else f"configs/studies/{'boundary' if stage=='boundary' else 'timer'}-confirm-v1/{c['seed']}.json")
                    require(report['input_manifest_sha256']==sha(manifest),'Image manifest digest differs')
                    population=read(manifest)['records'];sample=random.Random(c['seed']).sample(population,len(spec['arrivals_seconds']))
                    records=report['records'];require([(r['image_id'],r['label']) for r in records]==[(r['path'],r['label']) for r in sample],'Images/labels differ')
                    summary=score(records);work=summarize(records,c['params']['policy'],24)
                    r=index[(c.get('rate',25),c.get('deadline_ms',500),c['seed'],c['condition'],c['variant'])]
                    require(same(summary,report['summary']) and same(summary,r['summary']),'Raw service score differs')
                    require(same(work,report['work']) and same(work['source_execution_ms_per_submission'],r['source_ms']),'Raw source work differs')
                    for j,(field,cap) in enumerate([('pending_peak_requests',8),('remote_peak_requests',8),('activation_committed_peak_bytes',16777216)]):
                        require(report[field]<=cap,'Resource cap exceeded');peaks[j]=max(peaks[j],report[field])
                    require(all(report[k]==0 for k in ['activation_remaining_bytes','activation_reserved_remaining_bytes','remote_remaining_requests']),'Resources failed to drain')
                    require(summary['failed']==0,'Runtime failures')
                    require(all(not r.get('prefix_attempt',{}).get('error') and not any(a.get('error') for a in r['attempts'] if a['path']=='local') for r in records),'Local execution error')
                    windows=spec['outage_intervals_seconds'];events=report['fault_events']
                    require([(e['unavailable'],e['scheduled_offset']) for e in events]==[(flag,t) for start,end in windows for flag,t in [(True,start),(False,end)]],'Fault events differ')
                    if stage=='initial':
                        phase_ranges=[('before',0,8),('during',8,14),('after',14,24)]
                    else:
                        bounds=[0]+[x for pair in windows for x in pair]+[24]
                        phase_ranges=[(f'{a}-{b}',a,b) for a,b in zip(bounds,bounds[1:])]
                    for label,a,b in phase_ranges:
                        calculated=score([q for q,t in zip(records,spec['arrivals_seconds']) if a<=t<b])
                        stored=r['phases'][label];require(same(calculated,stored.get('score',stored)),'Phase service differs')
                    if stage=='initial' and c['seed']==9511 and c['condition']=='disconnect' and c['variant']=='dart-reserved':
                        excerpt=read(HERE/'evidence/request195.json')
                        require(excerpt['report_sha256']==hashlib.sha256(tar.extractfile(members[folder+'/'+name+'.json']).read()).hexdigest(),'Timeline source digest differs')
                        require(excerpt['request']==next(q for q in records if str(q['request_id'])=='195'),'Timeline request differs')
                    count+=1
                print(f'Audited {folder}: {len(cases)} trials',flush=True)
    require(count==368,'Expected all 368 manuscript trials')
    return {'audited_trials':count,'peak_pending_remote_bytes':peaks,'status':'pass'}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--archives',type=Path,required=True);p.add_argument('--output',type=Path);a=p.parse_args()
    result=audit(a.archives)
    if a.output:
        require(not a.output.exists(),'Use a new output path');a.output.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result))
