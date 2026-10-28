import json
from pathlib import Path
import os
os.environ.setdefault('MPLCONFIGDIR', str(Path('.cache/matplotlib').resolve()))
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
rows=json.loads(Path('results/feasibility-v2-analysis/rows.json').read_text())
out=Path('docs/figures');out.mkdir(exist_ok=True)
colors={'local-layer3':'#172554','no_recovery-layer1':'#b45309','no_recovery-layer2':'#047857','no_recovery-layer3':'#7c3aed'}
labels={'local-layer3':'Local only','no_recovery-layer1':'Split layer 1','no_recovery-layer2':'Split layer 2','no_recovery-layer3':'Split layer 3'}
fig,axes=plt.subplots(2,2,figsize=(11,7),layout='constrained')
for col,deadline in enumerate((150,500)):
 for variant,color in colors.items():
  data=sorted([r for r in rows if r['study']=='feasibility' and r['deadline_ms']==deadline and r['variant']==variant],key=lambda r:r['rate'])
  for row,key in enumerate(('J','source_execution_ms_per_submission')):
   axes[row,col].plot([r['rate'] for r in data],[r[key]*(100 if row==0 else 1) for r in data],marker='o',color=color,label=labels[variant])
   axes[row,col].set_xticks([10,25,40]);axes[row,col].grid(alpha=.2);axes[row,col].set_xlabel('Offered requests/s')
 axes[0,col].set_title(f'{deadline} ms deadline');axes[0,col].set_ylim(0,105);axes[1,col].set_ylim(0,45)
axes[0,0].set_ylabel('Correct before deadline, J (%)');axes[1,0].set_ylabel('Source execution ms / submission');axes[0,1].legend(fontsize=9)
fig.suptitle('Exploratory feasibility screen - one paired seed, 10 s per trial',fontsize=14)
fig.supxlabel('Tuning data only. Compare variants within each load; image counts differ across loads.\nLower work is useful only at comparable timely-correct performance. Work is not energy.',fontsize=9)
fig.savefig(out/'feasibility-v2.png',dpi=170);plt.close(fig)
variants=['local','no_recovery','immediate','fixed-20','fixed-60','fixed-120','adaptive-20','adaptive-60','adaptive-120','deadline-0.18','deadline-5','deadline-15']
fig,axes=plt.subplots(2,1,figsize=(12,8),layout='constrained')
for ax,key,label in zip(axes,('J','source_execution_ms_per_submission'),('Correct before deadline, J (%)','Source execution ms / submission')):
 for j,scenario in enumerate(('healthy','response_stall')):
  data={r['variant']:r for r in rows if r['study']=='timeout-stalls' and r['scenario']==scenario}
  ax.bar([i+(j-.5)*.36 for i in range(len(variants))],[data[v][key]*(100 if key=='J' else 1) for v in variants],width=.36,label='No injected stall' if j==0 else '500 ms reply hold',color='#2563eb' if j==0 else '#b45309')
 ax.set_xticks(range(len(variants)),[v.replace('deadline','DART').replace('_',' ') for v in variants],rotation=35,ha='right');ax.set_ylabel(label);ax.grid(axis='y',alpha=.2);ax.set_axisbelow(True)
axes[0].set_ylim(0,100);axes[0].legend(loc='upper center',ncol=2);fig.suptitle('Timeout/stall tuning screen - layer 3, 10 requests/s, 250 ms deadline',fontsize=14)
fig.supxlabel('One seed, 60 requests per trial. Candidate selection uses tuning data; these are not held-out performance claims.',fontsize=9)
fig.savefig(out/'timeout-stalls-v2.png',dpi=170);plt.close(fig)
fig,axes=plt.subplots(1,2,figsize=(10,4.6),layout='constrained')
for variant in ('local-layer3','no_recovery-layer2'):
 data=sorted([r for r in rows if r['study']=='confirmation' and r['variant']==variant],key=lambda r:r['seed'])
 for ax,key,label in zip(axes,('deadline_completion_rate','source_execution_ms_per_submission'),('Completed before deadline (%)','Source execution ms / submission')):
  ax.plot([r['seed'] for r in data],[r[key]*(100 if key=='deadline_completion_rate' else 1) for r in data],marker='o',color=colors[variant],label=labels[variant]);ax.set_xticks([5000,5001,5002,5003,5004]);ax.set_xlabel('Paired seed');ax.set_ylabel(label);ax.grid(alpha=.2)
axes[0].set_ylim(94,101);axes[1].set_ylim(0,35);axes[1].legend()
fig.suptitle('Fresh-seed confirmation - 25 requests/s, 500 ms deadline, 30 s/trial')
fig.supxlabel('Five tuning pairs. Splitting reduced measured source work but did not preserve completion performance. Work is not energy.',fontsize=9)
fig.savefig(out/'confirmation-v2.png',dpi=170);plt.close(fig)
