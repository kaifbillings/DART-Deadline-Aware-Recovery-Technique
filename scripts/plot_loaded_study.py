"""Plot audited v3 results with explicit tuning scope."""
import argparse,json,os
from pathlib import Path
os.environ.setdefault('MPLCONFIGDIR',str(Path('.cache/matplotlib').resolve()))
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
p=argparse.ArgumentParser();p.add_argument('--analysis',required=True);p.add_argument('--output',required=True);a=p.parse_args()
root=Path(a.analysis);rows=json.loads((root/'rows.json').read_text());audit=json.loads((root/'audit.json').read_text());assert len(rows)==audit['complete_trials']
out=Path(a.output);out.mkdir(parents=True,exist_ok=True)
confirmation=bool(json.loads((root/'paired-comparisons.json').read_text()))
fig,axes=plt.subplots(2,2,figsize=(16,9),layout='constrained')
for col,split in enumerate(('layer3','layer2')):
 group=[r for r in rows if r['split']==split];variants=sorted({r['variant'] for r in group})
 for ax,key,label in zip(axes[:,col],('J','source_execution_ms_per_submission'),('Correct before deadline, J (%)','Source execution ms / submission')):
  for j,scenario in enumerate(('healthy','response_stall')):
   vals=[np.mean([r[key] for r in group if r['variant']==v and r['scenario']==scenario]) for v in variants]
   ax.bar(np.arange(len(variants))+(j-.5)*.36,np.array(vals)*(100 if key=='J' else 1),width=.36,label='No injected stall' if j==0 else '500 ms reply hold',color='#2563eb' if j==0 else '#b45309')
  ax.set_xticks(range(len(variants)),[v.replace('deadline-reserve-','DART reserve ').replace('_',' ') for v in variants],rotation=45,ha='right',fontsize=9);ax.set_ylabel(label);ax.grid(axis='y',alpha=.2);ax.set_axisbelow(True)
 axes[0,col].set_ylim(0,105);axes[0,col].set_title(f'{split}: {group[0]["rate"]} requests/s, {group[0]["deadline_ms"]} ms deadline')
axes[0,0].legend(ncol=2,loc='upper center',fontsize=9)
fig.suptitle('Loaded recovery v3: '+('five-seed confirmation means' if confirmation else 'one-seed candidate screen'),fontsize=16)
fig.supxlabel('Tuning data only. Source execution time is not energy. Compare work only alongside service quality and rejection counts.',fontsize=10)
fig.savefig(out/('confirmation.png' if confirmation else 'screen.png'),dpi=170);plt.close(fig)
if confirmation:
 pairs=json.loads((root/'paired-comparisons.json').read_text());fig,axes=plt.subplots(2,2,figsize=(12,8),layout='constrained')
 for col,split in enumerate(('layer3','layer2')):
  for ax,key,label,mult in zip(axes[:,col],('J','source_execution_ms_per_submission'),('J difference vs fixed (percentage points)','Source ms/submission difference vs fixed'),(100,1)):
   labels=[];values=[];lower=[];upper=[]
   for scenario in ('healthy','response_stall'):
    for policy in ('deadline','adaptive','local','no_recovery'):
     r=pairs[f'{split}/{scenario}/{policy}-minus-fixed'][key]
     labels.append(f'{policy}\n'+('healthy' if scenario=='healthy' else 'stall'));values.append(r['mean_difference']*mult);lower.append((r['mean_difference']-r['lower_95'])*mult);upper.append((r['upper_95']-r['mean_difference'])*mult)
   ax.errorbar(range(len(labels)),values,yerr=[lower,upper],fmt='o',capsize=3,color='#047857');ax.axhline(0,color='gray',linewidth=1);ax.set_xticks(range(len(labels)),labels,rotation=40,ha='right',fontsize=8);ax.set_ylabel(label);ax.grid(axis='y',alpha=.2)
  axes[0,col].set_title(split)
 fig.suptitle('Paired differences against selected fixed timeout')
 fig.supxlabel('Descriptive 95% run-bootstrap intervals; only five same-session pairs per condition. Not an equivalence test.',fontsize=10)
 fig.savefig(out/'paired-differences.png',dpi=170);plt.close(fig)
