"""Summarize paired tuning confirmation; bootstrap runs, never individual requests."""
import json
from pathlib import Path
from dart.analysis import paired_interval
p=Path('results/feasibility-v2-analysis')
rows=[r for r in json.loads((p/'rows.json').read_text()) if r['study']=='confirmation']
local={r['seed']:r for r in rows if r['policy']=='local'}
split={r['seed']:r for r in rows if r['policy']=='no_recovery'}
assert len(local)==len(split)==5 and local.keys()==split.keys()
metrics={k:paired_interval({s:split[s][k] for s in split},{s:local[s][k] for s in local}) for k in ('J','deadline_completion_rate','source_execution_ms_per_submission')}
reductions={s:100*(1-split[s]['source_execution_ms_per_submission']/local[s]['source_execution_ms_per_submission']) for s in local}
metrics['source_work_reduction_percent']=paired_interval(reductions,{s:0 for s in local})
summary={'scope':'Five paired 30-second tuning runs, not held-out evaluation. Differences are split minus local. Bootstrap intervals are descriptive with only five runs. Same-session temporal dependence is not ruled out.','paired_intervals':metrics,'aggregates':{}}
for label,group in [('local',local),('split',split)]:
 vals=list(group.values());n=sum(r['submitted'] for r in vals);admitted=n-sum(r['rejected'] for r in vals)
 summary['aggregates'][label]={'submitted':n,'completed':sum(r['completed'] for r in vals),'rejected':sum(r['rejected'] for r in vals),'expired':sum(r['expired'] for r in vals),'J':sum(r['J']*r['submitted'] for r in vals)/n,'timely_fraction':sum(r['completed'] for r in vals)/n,'source_execution_ms_per_submission':sum(r['source_execution_ms'] for r in vals)/n,'source_execution_ms_per_admitted_request':sum(r['source_execution_ms'] for r in vals)/admitted}
(p/'confirmation-summary.json').write_text(json.dumps(summary,indent=2),encoding='utf-8')
print(json.dumps(summary,indent=2))
