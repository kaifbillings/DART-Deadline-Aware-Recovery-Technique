"""Inspect recorded DART queue prediction errors after auditing study evidence."""
import csv,json
from pathlib import Path
import numpy as np
root=Path('results/feasibility-v2-evidence/results/feasibility-v2-stalls')
rows=[];details=[]
for p in sorted(root.glob('*response_stall-deadline-*.json')):
 if p.name.endswith('-input.json'):continue
 r=json.loads(p.read_text());prefix=[(v['prefix_attempt']['ended']-v['prefix_attempt']['started'])*1000 for v in r['records'] if 'ended' in v.get('prefix_attempt',{})];errors=[];suffix=[];late=0
 for rec in r['records']:
  a=next((a for a in rec['attempts'] if a['path']=='local' and 'started' in a),None)
  if not a:continue
  estimate=rec['queue_samples'][-1]['estimate']*1000;actual=(a['started']-a['queued_at'])*1000
  errors.append(actual-estimate);suffix.append(a['compute_ms']);late+=a['ended']>rec['deadline']
  details.append({'margin_ms':r['configuration']['margin_ms'],'request':rec['request_id'],'queue_estimate_ms':estimate,'queue_actual_ms':actual,'queue_error_ms':actual-estimate,'suffix_ms':a['compute_ms'],'completion_lateness_ms':(a['ended']-rec['deadline'])*1000})
 rows.append({'margin_ms':r['configuration']['margin_ms'],'late_continuations':late,'prefix_p95_ms':float(np.percentile(prefix,95)),'suffix_p95_ms':float(np.percentile(suffix,95)),'queue_underestimate_p95_ms':float(np.percentile(errors,95))})
assert len(rows)==3 and len(details)==90
out=Path('results/feasibility-v2-analysis');(out/'timing-diagnostics.json').write_text(json.dumps(rows,indent=2),encoding='utf-8')
with (out/'timing-diagnostics.csv').open('w',newline='') as f:
 w=csv.DictWriter(f,fieldnames=list(details[0]));w.writeheader();w.writerows(details)
