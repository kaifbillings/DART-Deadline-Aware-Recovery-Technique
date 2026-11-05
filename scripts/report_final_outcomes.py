"""Render condition-specific results from the frozen two-session decision."""
import json
from pathlib import Path
from statistics import mean
from dart.runtime import file_hash


def main():
    out = Path('reports/final-v1-results')
    evidence = Path('results/final-v1-evidence')
    data = json.loads((out/'summary.json').read_text())
    assert data['mode']=='evaluate' and len(data['trials'])==48
    rows = data['trials']
    groups = data['groups']
    labels = {'local':'Local-only','dart-eager':'Eager DART','dart-reserved':'Reserved DART','adaptive-reserved':'Reserved adaptive'}
    refs = {(r['seed'],r['condition'],r['variant']):r for r in rows}
    ids=set()
    for r in rows:
        path=evidence/f"final-v1-session-{r['session']}"/f"{r['seed']}-{r['condition']}-{r['variant']}.json"
        assert file_hash(path)==r['report_sha256']
        report=json.loads(path.read_text())
        ids.update(x['image_id'] for x in report['records'])
    text=['# Held-out evaluation of DART recovery','',
          f"The frozen evaluation completed 48 trials and 28,800 submissions across {len(ids):,} unique held-out images. Each session used a fresh helper and two fresh seeds. Each seed selected 600 distinct images, paired across all four treatments and three conditions. Percent correct before deadline uses every submission as its denominator.",'',
          'The release followed controller calibration, tuning-only verification and the protocol freeze. Keeping the partition sealed would have preserved an unused test resource but left the claims supported only by tuning data. Releasing it tests the fixed design on previously unused images and schedules. These results are final observations for this protocol. Controller revisions informed by these outcomes require separate unused evaluation data.','']
    text+=['Reserved DART preserved service in all three conditions. Its mean Jetson execution was 0.84% below local-only for TCP interruption and 2.53% below for healthy connectivity, with savings on each of the four seeds. Under delayed replies the mean was 0.34% below local-only, but two seed pairs cost more, so the frozen efficiency criterion failed. Reserved adaptive also passed service and efficiency for interruption and healthy connectivity, and cost less than reserved DART on every interruption seed. The experiment supports the shared reserved-recovery approach in those conditions; a unique execution advantage for the DART timer was not established.','']
    for condition,title in [('disconnect','TCP interruption'),('healthy','Healthy connectivity'),('reply_stall','Delayed replies')]:
        text += [f'## {title}','','| Treatment | Timely / submitted | Correct before deadline | Source ms/request | Every-seed service | Lower source than local on every seed and service preserved |',
                 '|---|---:|---:|---:|---|---|']
        for variant,label in labels.items():
            subset=[r for r in rows if r['condition']==condition and r['variant']==variant]
            g=next(x for x in groups if x['condition']==condition and x['variant']==variant)
            timely=sum(round(r['summary']['submitted']*r['summary']['deadline_completion_rate']) for r in subset)
            text.append(f"| {label} | {timely}/2400 | {mean(r['summary']['J'] for r in subset):.3%} | {g['mean_source_ms']:.3f} | {'Pass' if g['service_pass'] else 'Fail'} | {('Reference' if variant=='local' else 'Pass' if g['efficiency_pass'] else 'Fail')} |")
        losses=[r for r in rows if r['condition']==condition and not r['service_pass']]
        if losses:
            text+=['','Service failures retained in the decision:']
            for r in losses:
                ref=refs[r['seed'],condition,'local']
                comparisons=[('whole trial',r['summary'],ref['summary'])]
                if condition=='disconnect':
                    comparisons.extend((p,r['phases'][p]['score'],ref['phases'][p]['score']) for p in ('before','during','after'))
                for scope,s,b in comparisons:
                    if s['J']<b['J'] or s['deadline_completion_rate']<b['deadline_completion_rate']:
                        text.append(f"- Seed {r['seed']}, {labels[r['variant']]}, {scope}: timely {s['deadline_completion_rate']:.3%} versus local {b['deadline_completion_rate']:.3%}; J {s['J']:.3%} versus local {b['J']:.3%}; {s['rejected']} rejected, {s['expired']} expired.")
        text+=['','Reserved DART minus comparator, ms of Jetson execution per submission. Negative values favor reserved DART.','',
               '| Session / seed | Versus local | Versus eager | Versus adaptive | Reserved service |','|---|---:|---:|---:|---|']
        for session in ['A','B']:
            subset=[r for r in rows if r['session']==session and r['condition']==condition and r['variant']=='dart-reserved']
            diffs=[]
            for r in subset:
                d=[r['source_ms']-refs[r['seed'],condition,v]['source_ms'] for v in ('local','dart-eager','adaptive-reserved')]
                diffs.append(d)
                text.append(f"| {session} / {r['seed']} | {d[0]:+.3f} | {d[1]:+.3f} | {d[2]:+.3f} | {'Pass' if r['service_pass'] else 'Fail'} |")
            text.append(f"| {session} mean | "+' | '.join(f'{mean(column):+.3f}' for column in zip(*diffs))+' | |')
        text+=['','| Arrival phase / treatment | Timely | Correct before deadline | Source ms/request |','|---|---:|---:|---:|']
        for phase in ('before','during','after'):
            for v,label in labels.items():
                samples=[r['phases'][phase] for r in rows if r['condition']==condition and r['variant']==v]
                text.append(f"| {phase} / {label} | {mean(p['score']['deadline_completion_rate'] for p in samples):.3%} | {mean(p['score']['J'] for p in samples):.3%} | {mean(p['source_ms'] for p in samples):.3f} |")
        if condition=='disconnect':
            text+=['','| Seed / policy | Interrupted | Recovered locally by deadline after cut | First fresh remote result after restore (ms) |','|---|---:|---:|---:|']
            for r in rows:
                if r['condition']==condition:
                    latency=r['first_fresh_ms']
                    text.append(f"| {r['seed']} / {labels[r['variant']]} | {len(r['interrupted'])} | {len(r['recovered'])} | {round(latency,1) if latency is not None else 'None'} |")
        text.append('')
    peaks=[max(r['peaks'][i] for r in rows) for i in range(3)]
    text+=['## Audit','',f"Peaks were {peaks[0]} pending requests, {peaks[1]} actual remote attempts and {peaks[2]:,} activation bytes. All trials drained retained activations, reservations and remote attempts. Comparable prediction disagreements with local-only: {sum(r['disagreements_with_local'] for r in rows)}. Rejections: {sum(r['summary']['rejected'] for r in rows)}. Expirations: {sum(r['summary']['expired'] for r in rows)}. Failed records: {sum(r['summary']['failed'] for r in rows)}.",'',
           'Session A initially stopped while loading the first case because selected evaluation images were absent on the Jetson. No request was measured. The failed plan, input and startup log are retained in results/final-v1-evidence/startup-failure. The exact frozen image union was copied from the prepared Mac dataset and verified against all manifest hashes. Session A restarted with the same plan and a fresh helper. Session B used another fresh helper. Both sessions ran in 25 W mode 1 with Wi-Fi power saving off. No measured outcome was replaced.','',
           'Session B initially timed out at helper readiness before its first trial. Its plan and input are retained in results/final-v1-evidence/B-readiness-failure. After the Mac was awakened, the unused helper was stopped and B restarted with a fresh helper and the same planned cases.','',
           'Archive SHA-256 digests:','']
    for session in ['A','B']:
        text.append(f"- {session}: `{file_hash(evidence/f'final-v1-session-{session}.tar.gz')}`")
    text+=['','See [per-seed scores and phase details](summary.json) and the [frozen protocol](../../docs/FINAL_EVALUATION_V1.md). TCP interruptions were imposed on the inference connection. Time to the first fresh remote result includes health detection, a new arrival, admission and inference. Source time measures host-return execution and includes losing work. Four paired seeds support a descriptive decision under the tested conditions.']
    (out/'README.md').write_text('\n'.join(text)+'\n',encoding='utf-8')


if __name__=='__main__':
    main()
