"""Verify archived trials and apply the frozen condition-specific decision."""
import argparse
import json
from pathlib import Path
from statistics import mean

from dart.runtime import file_hash, write_json
from run_final_v1 import CONFIG, DIGEST, decisions, make_cases


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode',choices=['verify','evaluate'])
    parser.add_argument('directories',nargs='+',type=Path)
    parser.add_argument('--output',required=True,type=Path)
    args=parser.parse_args()
    cfg=read(CONFIG)
    assert file_hash(CONFIG)==DIGEST
    sessions=set()
    rows=[]
    for directory in args.directories:
        plan=read(directory/'plan.json')
        assert plan['protocol_sha256']==DIGEST and plan['mode']==args.mode
        session=plan['session']
        assert session not in sessions
        sessions.add(session)
        verify=args.mode=='verify'
        seeds=cfg['verification_seeds'] if verify else cfg['session_seeds'][session]
        expected=make_cases(cfg,seeds,'tuning' if verify else 'evaluation')
        assert plan['cases']==expected
        data=read(directory/'decision.json')
        assert decisions(read(directory/'rows.json'))==data and len(data)==len(expected)
        local_predictions={}
        candidates=[]
        for case,row in zip(expected,data):
            key=case['seed'],case['condition']
            variant=case['variant']
            assert (row['seed'],row['condition'],row['variant'])==(*key,variant)
            name=f'{key[0]}-{key[1]}-{variant}'
            path=directory/(name+'.json')
            assert file_hash(path)==row['report_sha256']
            report=read(path)
            spec=case['spec']
            assert spec==read(directory/(name+'-input.json'))
            assert report['trial_sha256']==file_hash(directory/(name+'-input.json'))
            conf=report['configuration']
            assert conf['fault_intervals']==spec['outage_intervals_seconds']
            assert conf['stall_intervals']==spec['stall_intervals_seconds']
            assert conf['response_hold_ms']==spec['response_hold_ms']
            assert report['summary']==row['summary']
            pred=[(r['image_id'],r['prediction']) for r in report['records']]
            if variant=='local':
                local_predictions[key]=dict(pred)
            candidates.append((key,row,pred))
        for key,row,pred in candidates:
            ref=local_predictions[key]
            row['disagreements_with_local']=sum(a!=ref[i] for i,a in pred if a is not None and ref[i] is not None)
            row['session']=session
            rows.append(row)
    assert sessions==({None} if args.mode=='verify' else {'A','B'})
    groups=[]
    for condition in cfg['conditions']:
        for variant in cfg['variants']:
            trials=[r for r in rows if r['condition']==condition and r['variant']==variant]
            passes=all(r['service_pass'] for r in trials)
            groups.append(dict(condition=condition,variant=variant,service_pass=passes,
                lower_source_every_seed=all(r['source_delta_vs_local']<0 for r in trials),
                efficiency_pass=passes and all(r['source_delta_vs_local']<0 for r in trials),
                mean_source_ms=mean(r['source_ms'] for r in trials),
                mean_delta_vs_local_ms=mean(r['source_delta_vs_local'] for r in trials)))
    write_json(args.output,dict(mode=args.mode,protocol_sha256=DIGEST,groups=groups,trials=rows))


if __name__=='__main__':
    main()
