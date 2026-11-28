"""Regenerate manuscript evidence without PyTorch, images, or hardware."""
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path
import statistics
import sys

ROOT = Path(__file__).resolve().parents[1]
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / 'src'))
POINTS = [(25, 500), (30, 500), (25, 400)]
POLICIES = ['dart-reserved', 'adaptive-reserved', 'fixed-reserved']
CONDITIONS = ['healthy', 'disconnect-long', 'disconnect-short', 'stall-long', 'stall-short']
SEEDS = [10011, 10012, 10021, 10022]


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def sha(path):
    with Path(path).open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def require(ok, message):
    if not ok:
        raise ValueError(message)


def same(a, b):
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(same(a[k], b[k]) for k in a)
    if isinstance(a, (float, int)) and isinstance(b, (float, int)):
        return math.isclose(a, b, rel_tol=1e-10, abs_tol=1e-8)
    return a == b


def verify_files():
    inventory = read(HERE / 'manifest.json')
    for name, digest in inventory['files'].items():
        path = ROOT / name
        require(path.is_file() and sha(path) == digest, f'File hash mismatch: {name}')
    cfg = read(ROOT / 'configs/studies/final-v1/protocol.json')
    h = hashlib.sha256()
    for path in sorted((ROOT / 'src/dart').glob('*.py')):
        h.update(path.name.encode()); h.update(path.read_bytes().replace(b'\r\n', b'\n'))
    require(h.hexdigest() == cfg['implementation_sha256'], 'Frozen controller implementation differs')
    require(sha(ROOT / cfg['profile']) == cfg['profile_sha256'], 'Frozen profile differs')
    for stage, runner in [('boundary-confirm-v1','run_boundary_confirmation.py'),('timer-confirm-v1','run_timer_confirmation.py')]:
        frozen = read(ROOT / 'configs/studies' / stage / 'protocol.json')
        require(sha(ROOT / 'scripts' / runner) == frozen['runner_sha256'], f'{stage} runner differs')
        for seed, digest in frozen['manifests'].items():
            require(sha(ROOT / 'configs/studies' / stage / f'{seed}.json') == digest, f'{stage} image manifest differs')
    return inventory


def key(r):
    return r.get('rate',25), r.get('deadline_ms',500), r['seed'], r['condition'], r['variant']


def service_pass(row, ref):
    scopes = [(row['summary'], ref['summary'])]
    if row['condition'].startswith('disconnect'):
        require(row['phases'].keys() == ref['phases'].keys(), 'TCP phase mismatch')
        scopes += [(v.get('score',v),ref['phases'][name].get('score',ref['phases'][name])) for name,v in row['phases'].items()]
    return all(s[k] >= b[k] for s,b in scopes for k in ('deadline_completion_rate','J'))


def checked_rows(stage):
    rows = sum([read(HERE / 'evidence' / stage / f'{session}.json') for session in ('A','B')], [])
    indexed = {key(r):r for r in rows}
    require(len(indexed) == len(rows), f'Duplicate trial in {stage}')
    for r in rows:
        k = key(r);ref = indexed[(*k[:-1], 'local')]
        ok = service_pass(r,ref)
        delta = r['source_ms']-ref['source_ms']
        require(ok == r['service_pass'], f'Service gate differs: {k}')
        require(same(delta,r['source_delta_vs_local']), f'Paired difference differs: {k}')
        if 'efficiency_pass' in r:
            require(r['efficiency_pass'] == (ok and delta < 0), f'Efficiency gate differs: {k}')
    if stage == 'boundary':
        expected={(rate,d,seed,c,v) for rate,d in POINTS for seed in SEEDS for c in CONDITIONS for v in ['local']+POLICIES}
        require(set(indexed)==expected,'Missing or extra boundary trials')
    return rows


def boundary_summary(rows):
    records=[]; passes=[]
    for rate,deadline in POINTS:
        counts={v:0 for v in POLICIES}
        for v in ['local']+POLICIES:
            for condition in CONDITIONS:
                group=[r for r in rows if key(r)[:2]==(rate,deadline) and r['variant']==v and r['condition']==condition]
                require(len(group)==4, 'Expected four paired seeds')
                service=all(r['service_pass'] for r in group)
                both=service and all(r['source_delta_vs_local']<0 for r in group)
                if v in counts: counts[v]+=int(both)
                records.append(dict(rate=rate,deadline_ms=deadline,policy=v,condition=condition,
                    service_pass=service,both_gates=both if v!='local' else 'reference',
                    submitted=sum(r['summary']['submitted'] for r in group),
                    rejected=sum(r['summary']['rejected'] for r in group),
                    mean_source_ms=statistics.mean(r['source_ms'] for r in group)))
        passes.append(dict(rate=rate,deadline_ms=deadline,**counts))
    return passes,records


def write_csv(path,rows):
    with path.open('w',newline='',encoding='utf-8') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)


def figures(rows,out):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.lines import Line2D
    colors=['#176B58','#315BA5','#A55A16'];markers=['o','s','^','D']
    labels=['Healthy','TCP 1 cut','TCP 3 cuts','Stall 1 window','Stall 3 windows']
    for landscape in (False,True):
        fig,axes=plt.subplots(1 if landscape else 3,3 if landscape else 1,figsize=(13.8,4.8) if landscape else (3.45,6.15),sharex=True)
        for ax,(rate,deadline) in zip(axes,POINTS):
            for ci,c in enumerate(CONDITIONS):
                for pi,v in enumerate(POLICIES):
                    for si,seed in enumerate(SEEDS):
                        r=next(r for r in rows if key(r)==(rate,deadline,seed,c,v))
                        x=r['source_delta_vs_local'];y=ci+(pi-1)*.23+(si-1.5)*.035
                        ax.scatter(x,y,s=24 if landscape else 13,marker=markers[si],color=colors[pi],linewidths=.3)
                        if not r['service_pass']:ax.scatter(x,y,s=45 if landscape else 30,marker='x',color='black',linewidths=.7)
            ax.axvline(0,color='gray',lw=.65);ax.set_yticks(range(5),labels,fontsize=11 if landscape else 6.8);ax.invert_yaxis()
            ax.set_title(f'{rate} requests/s, {deadline} ms deadline',fontsize=13 if landscape else 8,pad=10 if landscape else 4)
            ax.grid(axis='x',alpha=.2);ax.tick_params(axis='x',labelsize=11 if landscape else 7);ax.spines[['top','right']].set_visible(False)
        if landscape:
            fig.supxlabel('Paired Jetson execution difference (ms/request). Negative values favor the split policy.',fontsize=12,y=.02)
        else:axes[-1].set_xlabel('Paired Jetson execution difference (ms/request)\nNegative values favor the split policy',fontsize=7)
        handles=[Line2D([],[],marker='o',ls='',color=c,label=l,markersize=4) for c,l in zip(colors,['DART','Adaptive','Fixed 264 ms'])]
        fig.legend(handles=handles,loc='upper center',ncol=3,fontsize=12 if landscape else 7,frameon=False,bbox_to_anchor=(.54,1))
        if landscape:fig.subplots_adjust(left=.11,right=.99,bottom=.15,top=.80,wspace=.55)
        else:fig.subplots_adjust(left=.27,right=.98,bottom=.1,top=.93,hspace=.3)
        stem='figure1-seed-variation'+('-slides' if landscape else '')
        fig.savefig(out/(stem+'.png'),dpi=350);fig.savefig(out/(stem+'.pdf'),metadata={'CreationDate':None,'ModDate':None});plt.close(fig)
    t=read(HERE/'evidence/request195.json');q=t['request'];arrival=q['arrival']
    remote=next(a for a in q['attempts'] if a['path']=='remote');local=next(a for a in q['attempts'] if a['path']=='local')
    cut=t['source_start']+next(e['actual_offset'] for e in t['fault_events'] if e['unavailable'])
    events=[('Request arrival',arrival),('Remote attempt starts',remote['started']),('Proxy cuts TCP',cut),('Remote attempt fails',remote['ended']),('Local suffix starts',local['started']),('Correct result, class 57',q['completion']),('Deadline',q['deadline'])]
    timeline=[dict(event=e,time_ms=(v-arrival)*1000) for e,v in events]
    write_csv(out/'figure2-request195.csv',timeline)
    fig,ax=plt.subplots(figsize=(7,2.8));ax.axis('off')
    table=ax.table(cellText=[[f"{r['time_ms']:.2f}",r['event']] for r in timeline],colLabels=['Time from arrival (ms)','Recorded event'],loc='center',cellLoc='left',colWidths=[.32,.68]);table.auto_set_font_size(False);table.set_fontsize(10);table.scale(1,1.5)
    fig.tight_layout();fig.savefig(out/'figure2-request195.png',dpi=200);fig.savefig(out/'figure2-request195.pdf',metadata={'CreationDate':None,'ModDate':None});plt.close(fig)


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,default=ROOT/'results/reproduced-paper');p.add_argument('--no-figures',action='store_true');args=p.parse_args()
    verify_files()
    stages={s:checked_rows(s) for s in ('initial','timer','boundary')}
    require([len(stages[s]) for s in ('initial','timer','boundary')]==[48,80,240],'Stage trial counts differ')
    passes,records=boundary_summary(stages['boundary'])
    require([[r[v] for v in POLICIES] for r in passes]==[[3,3,5],[0,0,0],[3,2,0]],'Paper pass counts differ')
    args.output.mkdir(parents=True,exist_ok=False)
    write_csv(args.output/'table1-operating-points.csv',passes);write_csv(args.output/'boundary-condition-results.csv',records)
    for stage,number in [('initial',2),('timer',3)]:
        rows=stages[stage];groups=[]
        for condition in sorted({r['condition'] for r in rows}):
            for variant in sorted({r['variant'] for r in rows}):
                group=[r for r in rows if (r['condition'],r['variant'])==(condition,variant)]
                groups.append(dict(condition=condition,policy=variant,submitted=sum(r['summary']['submitted'] for r in group),timely=sum(round(r['summary']['deadline_completion_rate']*r['summary']['submitted']) for r in group),correct=sum(round(r['summary']['J']*r['summary']['submitted']) for r in group),correct_before_deadline_pct=100*sum(r['summary']['J']*r['summary']['submitted'] for r in group)/sum(r['summary']['submitted'] for r in group),source_ms=statistics.mean(r['source_ms'] for r in group),service_pass=all(r['service_pass'] for r in group),both_gates=all(r['service_pass'] and r['source_delta_vs_local']<0 for r in group) if variant!='local' else 'reference'))
        write_csv(args.output/f'table{number}-{stage}.csv',groups)
    write_csv(args.output/'paired-seed-differences.csv',[dict(rate=r['rate'],deadline_ms=r['deadline_ms'],seed=r['seed'],condition=r['condition'],policy=r['variant'],source_delta_ms=r['source_delta_vs_local'],service_pass=r['service_pass']) for r in stages['boundary'] if r['variant']!='local'])
    if not args.no_figures:figures(stages['boundary'],args.output)
    (args.output/'verification.json').write_text(json.dumps(dict(trials={k:len(v) for k,v in stages.items()},submissions={k:sum(r['summary']['submitted'] for r in v) for k,v in stages.items()},pass_counts=passes,scope='Checksummed recorded evidence; no new hardware measurements'),indent=2)+'\n')
    print(f'Verified 368 recorded trials. Wrote {args.output}')


if __name__=='__main__':main()
