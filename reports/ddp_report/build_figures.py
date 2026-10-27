"""Rebuild report figures/tables from preserved evidence; never execute a solver."""
from pathlib import Path
import csv
import hashlib
import json
import sys

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch
from mpl_toolkits.mplot3d.art3d import Poly3DCollection
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
FIG = HERE / 'figures'
DATA = HERE / 'data'
FIG.mkdir(parents=True, exist_ok=True)
DATA.mkdir(exist_ok=True)
SOURCE = ROOT / 'web/guides/experiment-1'
study = json.loads((SOURCE / 'snapshot.json').read_text())
validation = json.loads((ROOT / 'results/validation_20261016/validation.json').read_text())
rows = study['rows']
palette = {'gyroid':'#176b75', 'diamond':'#b77b18', 'primitive':'#6b58a0'}
plt.rcParams.update({'font.family':'DejaVu Sans','font.size':9,'axes.labelsize':9,
                    'axes.spines.top':False,'axes.spines.right':False,'legend.fontsize':8,
                    'pdf.fonttype':42,'savefig.bbox':'tight','axes.titleweight':'bold'})

def save(fig, name):
    fig.savefig(FIG / (name+'.pdf'))
    fig.savefig(FIG / (name+'.png'), dpi=220)
    plt.close(fig)

def clean(ax):
    ax.grid(alpha=.18)
    ax.set_axisbelow(True)

def history(n):
    with (SOURCE/f'run-{n:02d}-history.csv').open(newline='') as f:
        records=list(csv.DictReader(f))
    return {k:np.array([float(r[k]) if r[k] else np.nan for r in records]) for k in records[0]}

# These two histories are measured exports. No smoothing, fitting or invented rows.
hist = {n:history(n) for n in (1,9)}
fig,axes=plt.subplots(1,2,figsize=(7.0,2.65),layout='constrained')
for n,label,color in [(1,'Run 1: Gyroid',palette['gyroid']),(9,'Run 9: Primitive',palette['primitive'])]:
    h=hist[n]
    axes[0].plot(h['time_s']*1000,h['contact_force_n'],label=label,color=color,lw=1.3)
    mask=h['contact_force_n']>0
    axes[1].plot(h['platen_displacement_mm'][mask],h['contact_force_n'][mask],label=label,color=color,lw=1.1)
for ax in axes: clean(ax);ax.set_ylabel('Moving-impactor contact force (N)')
axes[0].set_xlabel('Physical time (ms)');axes[0].set_title('(a) Force history');axes[0].legend()
axes[1].set_xlabel('Gap-corrected compression (mm)');axes[1].set_title('(b) Contact response')
save(fig,'force_response')

fig,axes=plt.subplots(1,2,figsize=(7.0,2.5),layout='constrained')
best=np.minimum.accumulate([r['metrics']['peak_contact_force_n'] for r in rows])
for r in rows:
    i=r['iteration'];m=r['metrics'];color=palette[r['request']['specimen']['topology']]
    axes[0].scatter(i,m['peak_contact_force_n'],c=color,s=40,zorder=3)
    axes[1].scatter(m['maximum_compression_mm'],m['peak_contact_force_n'],c=color,s=45,zorder=3)
    axes[1].annotate(str(i),(m['maximum_compression_mm'],m['peak_contact_force_n']),xytext=(4,4),textcoords='offset points',fontsize=8)
axes[0].step(range(1,11),best,where='post',color='#333333',lw=1,label='Best tested so far')
axes[0].legend();axes[0].set_xlabel('Submitted simulation');axes[0].set_xticks(range(1,11));axes[0].set_title('(a) Measured search trajectory')
axes[1].axvline(2.5,color='#ad4040',ls='--',lw=1,label='Compression limit')
axes[1].set_xlabel('Maximum compression (mm)');axes[1].set_title('(b) Force–travel trade-off');axes[1].legend()
for ax in axes:ax.set_ylabel('Peak contact force (N)');clean(ax)
save(fig,'search_tradeoff')

fig,axes=plt.subplots(1,2,figsize=(7.0,2.35),layout='constrained')
colors=[palette[r['request']['specimen']['topology']] for r in rows]
axes[0].bar(range(1,11),[r['metrics']['specimen_mass_kg']*1000 for r in rows],color=colors)
axes[0].axhline(50,color='#ad4040',ls='--',lw=1,label='50 g limit');axes[0].set_ylabel('Modelled specimen mass (g)');axes[0].legend()
axes[1].bar(range(1,11),[r['execution']['engine_seconds']/60 for r in rows],color=colors)
axes[1].set_ylabel('Native engine wall time (min)')
for ax in axes:ax.set_xticks(range(1,11));ax.set_xlabel('Submitted simulation');clean(ax)
save(fig,'mass_runtime')

jobs=[j for j in validation['literature_study']['jobs'] if j['role']=='baseline']
if not jobs: jobs=[j for j in validation['literature_study']['jobs'] if j.get('published_sample') in (1,7,10,13)][:4]
fig,axes=plt.subplots(1,2,figsize=(7.0,2.5),layout='constrained')
labels=[];ref=[];pred=[]
for j in jobs:
    c=j['comparison'];labels.append(str(j['published_sample']));ref.append(c['reference_modulus_mpa']/1000);pred.append(c['elastic_modulus_mpa']/1000)
x=np.arange(len(labels))
axes[0].bar(x-.18,ref,.36,label='Published marker (digitised)',color='#aab8bf',yerr=[.1]*len(x),capsize=2)
axes[0].bar(x+.18,pred,.36,label='Recorded shell simulation',color=palette['gyroid'])
axes[0].set_xticks(x,labels);axes[0].set_xlabel('Published sample');axes[0].set_ylabel('Apparent modulus (GPa)');axes[0].legend(fontsize=7)
err=100*(np.array(pred)/np.array(ref)-1)
axes[1].bar(x,err,color=['#ad4040' if abs(e)>20 else '#176b75' for e in err])
axes[1].axhline(-20,color='#555555',ls='--',lw=1,label='−20% comparison screen')
axes[1].set_xticks(x,labels);axes[1].set_xlabel('Published sample');axes[1].set_ylabel('Signed difference (%)');axes[1].legend(fontsize=7)
for ax in axes:clean(ax)
save(fig,'literature_comparison')

# Recreate undeformed midsurfaces with the production generator, checking saved counts.
# This is geometry reconstruction, not a fresh mechanics execution.
from local_sim.geometry import generate_tpms
fig=plt.figure(figsize=(7.0,2.6),layout='constrained')
for col,n in enumerate((1,2,9),1):
    row=rows[n-1];s=row['request']['specimen']
    mesh=generate_tpms(topology=s['topology'],dimensions_mm=s['dimensions_mm'],cells_per_axis=s['cells_per_axis'],
                       samples_per_cell=s['samples_per_cell'],phase_radians=s['phase_radians'])
    vertices=np.array(mesh['vertices_mm']);tri=np.array(mesh['triangles'])-1
    assert len(vertices)==row['mesh']['node_count'] and len(tri)==row['mesh']['triangle_count']
    ax=fig.add_subplot(1,3,col,projection='3d')
    normals=np.cross(vertices[tri[:,1]]-vertices[tri[:,0]],vertices[tri[:,2]]-vertices[tri[:,0]])
    normals/=np.maximum(np.linalg.norm(normals,axis=1)[:,None],1e-20)
    shade=.55+.4*np.abs(normals@np.array([.4,.3,.85]))
    from matplotlib.colors import to_rgb
    fc=np.array(to_rgb(palette[s['topology']]))[None,:]*shade[:,None]
    ax.add_collection3d(Poly3DCollection(vertices[tri],facecolors=fc,edgecolors='none',rasterized=True))
    ax.set(xlim=(0,50),ylim=(0,50),zlim=(0,50));ax.set_box_aspect((1,1,1));ax.view_init(22,-55);ax.set_axis_off()
    ax.set_title(f"Run {n}: {s['topology'].title()}\n{len(vertices):,} nodes; {len(tri):,} triangles",fontsize=9)
save(fig,'designs')

fig,ax=plt.subplots(figsize=(7,3.3));ax.set(xlim=(0,10),ylim=(0,5));ax.axis('off')
def box(x,y,w,h,text,color='#eff4f6'):
    ax.add_patch(FancyBboxPatch((x,y),w,h,boxstyle='round,pad=.08',linewidth=.8,edgecolor='#48616a',facecolor=color))
    ax.text(x+w/2,y+h/2,text,ha='center',va='center',fontsize=7)
def arrow(a,b):ax.add_patch(FancyArrowPatch(a,b,arrowstyle='-|>',mutation_scale=11,color='#48616a',lw=1.1))
box(.15,3.5,2.0,1.0,'User brief + approval\nObjective, fixed inputs\nCount + mesh limits')
box(3.25,3.5,3.3,1,'Local Qwen LLM (Ollama)\nRead evidence → choose request\nPublic rationale + notebook','#e5f0ed')
box(7.65,3.5,2.1,1,'Tool dispatcher\nTyped arguments\nAllowlisted actions')
box(.15,1.3,2.3,1.25,'Persistent study record\nRequests + decisions\nMetrics, logs + run links')
box(3.4,1.3,2.8,1.25,'Native CPU solver\nOpenCourant FEM\nExtraction + checks')
box(7.1,1.3,2.8,1.25,'Admission + full mesh audit\nMaterial, count + resources\nAdmit approved requests','#fbf0da')
arrow((2.25,4),(3.15,4));arrow((6.65,4),(7.55,4));arrow((8.7,3.4),(8.7,2.65))
arrow((7.0,1.925),(6.3,1.925));arrow((3.3,1.925),(2.55,1.925));arrow((1.3,2.65),(3.15,3.5))
save(fig,'architecture')

from build_agent_diagrams import build_agent_diagrams
build_agent_diagrams(HERE,study)

table=[r'\begin{tabular}{rllrrrrrr}',r'\toprule',r'Run & Topology & Cells & $t$ (mm) & Nodes & Triangles & $F_{\rm pk}$ (N) & $\delta_{\max}$ (mm) & Mass (g) \\',r'\midrule']
for r in rows:
    s=r['request']['specimen'];m=r['metrics'];cells=''.join(map(str,s['cells_per_axis']))
    table.append(f"{r['iteration']} & {s['topology'].title()} & ${cells[0]}\\!\\times\\!{cells[1]}\\!\\times\\!{cells[2]}$ & {s['shell_wall_thickness_mm']:.3f} & {r['mesh']['node_count']:,} & {r['mesh']['triangle_count']:,} & {m['peak_contact_force_n']:.2f} & {m['maximum_compression_mm']:.4f} & {m['specimen_mass_kg']*1000:.3f}" + r" \\")
table.extend([r'\bottomrule',r'\end{tabular}'])
(HERE/'results_table.tex').write_text('\n'.join(table),encoding='utf-8')
manifest={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in [SOURCE/'snapshot.json',SOURCE/'campaign-record.json',ROOT/'results/validation_20261016/validation.json',ROOT/'results/server_comparison_20261018/comparison.json']}
(DATA/'source_hashes.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
(DATA/'experiment_1_snapshot.json').write_bytes((SOURCE/'snapshot.json').read_bytes())
(DATA/'validation_snapshot.json').write_bytes((ROOT/'results/validation_20261016/validation.json').read_bytes())
print('Built eight figures, including three agent diagrams, the ten-run table and source manifest. No simulations submitted.')
