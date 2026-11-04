"""Compact scientific figure from audited admission aggregates."""
import argparse,json,os
from pathlib import Path
os.environ.setdefault('MPLCONFIGDIR',str(Path('.cache/matplotlib').resolve()))
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
p=argparse.ArgumentParser();p.add_argument('--analysis',required=True);p.add_argument('--output',required=True);a=p.parse_args()
rows=json.loads((Path(a.analysis)/'aggregate.json').read_text())
variants=sorted({r['variant'] for r in rows});y=np.arange(len(variants))
def variant_label(v):
 if '/' in v:
  policy,mode=v.split('/',1)
  return variant_label(policy)+' / '+mode
 if v.startswith('immediate-pressure-'):return 'Immediate'
 if '-timeout-' in v:return v.split('-')[0].capitalize()+' '+v.rsplit('-',1)[1]+' ms'
 if '-reserve-' in v:return 'DART prefix reserve '+v.rsplit('-',1)[1]
 return {'local':'Local only','no_recovery':'No recovery','immediate-pressure-3':'Immediate',
         'immediate':'Immediate','fixed':'Fixed','adaptive':'Adaptive','deadline':'DART'}.get(v,v)
fig,axes=plt.subplots(1,2,figsize=(12,max(5,len(variants)*.55)),layout='constrained')
for j,(scenario,label,color) in enumerate((('healthy','Healthy','#2563eb'),('response_stall','500 ms reply stalls','#ea580c'))):
 group={r['variant']:r for r in rows if r['scenario']==scenario}
 for ax,key,mult,title in zip(axes,('timely','source_ms'),(100,1),('Timely completion (%)','Source execution (ms/submission)')):
  values=[group[v][key]*mult for v in variants]
  bars=ax.barh(y+(j-.5)*.36,values,height=.34,label=label,color=color)
  ax.bar_label(bars,fmt='%.3f' if key=='timely' else '%.2f',padding=3,fontsize=8)
  ax.set_xlabel(title);ax.set_yticks(y,[variant_label(v) for v in variants]);ax.grid(axis='x',alpha=.2);ax.set_axisbelow(True)
for ax in axes:ax.invert_yaxis()
axes[1].tick_params(axis='y',labelleft=False,left=False)
axes[0].set_xlim(0,115);axes[1].set_xlim(0,max(r['source_ms'] for r in rows)*1.18)
axes[1].legend(loc='lower center',bbox_to_anchor=(.5,1.01),ncol=2,fontsize=9)
fig.suptitle('Admission-aware split inference: tuning evidence')
fig.supxlabel('ResNet-50 layer 2 | 25 requests/s | 500 ms deadline | source execution is not energy',fontsize=10)
out=Path(a.output);out.parent.mkdir(parents=True,exist_ok=True);fig.savefig(out,dpi=170);plt.close(fig)
print(out)
