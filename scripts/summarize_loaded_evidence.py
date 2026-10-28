"""Regenerate aggregate work, raw-evidence checksums and sampled telemetry summaries."""
import hashlib,json
from pathlib import Path
rows=json.loads(Path('reports/loaded-v3/confirmation/rows.json').read_text());out=[]
for split in ('layer3','layer2'):
 for scenario in ('healthy','response_stall'):
  for policy in ('local','no_recovery','fixed','adaptive','deadline'):
   g=[r for r in rows if r['split']==split and r['scenario']==scenario and r['policy']==policy];assert len(g)==5
   n=sum(r['submitted'] for r in g);d={'split':split,'scenario':scenario,'policy':policy,'submitted':n}
   for k in ('completed','rejected','expired','executed_local_continuations','prefix_attempts_executed','rejected_after_prefix','continuations_with_observed_timely_remote_result'):d[k]=sum(r[k] for r in g)
   for k in ('source_execution_ms','prefix_execution_ms','local_execution_ms'):d[k+'_per_submission']=sum(r[k] for r in g)/n
   out.append(d)
Path('reports/loaded-v3/confirmation/aggregate.json').write_text(json.dumps(out,indent=2),encoding='utf-8')
b=Path('results/loaded-v3-evidence');h=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
e={'archives':{p.name:h(p) for p in b.glob('*.tar.gz')},'plans':{p.name:h(p) for p in (b/'configs/studies/loaded-v3').glob('*.json')},'reports':{}}
for study in ('loaded-v3-screen-r2','loaded-v3-confirmation'):
 idx=json.loads((b/'results'/study/'index.json').read_text());e['reports'][study]={v['report']:v['sha256'] for v in idx['runs'].values()}
Path('reports/loaded-v3/evidence-hashes.json').write_text(json.dumps(e,indent=2),encoding='utf-8')
telemetry={}
for name in ('loaded-v3-screen-r2','loaded-v3-confirmation'):
 data=json.loads((b/'results'/(name+'-telemetry.json')).read_text());thermal={}
 for r in data['samples']:
  for k,v in r['thermal_celsius'].items():thermal[k]=max(thermal.get(k,v),v)
 telemetry[name]={'samples':len(data['samples']),'maximum_sampled_celsius':thermal,'scope':'Five-second sampling, not proof of absence of transient throttling or an energy measurement'}
Path('reports/loaded-v3/telemetry-summary.json').write_text(json.dumps(telemetry,indent=2),encoding='utf-8')
