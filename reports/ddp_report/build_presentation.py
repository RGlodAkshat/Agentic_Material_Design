"""Build an editable 30-slide research presentation from preserved evidence.

No simulation, inference or external network requests are made by this builder.
"""
from pathlib import Path
import csv
import json
import math
import re

import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from mpl_toolkits.mplot3d.art3d import Poly3DCollection
from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE, MSO_CONNECTOR
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.oxml.xmlchemy import OxmlElement

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OUT = HERE / 'presentation'
ASSETS = OUT / 'assets'
ASSETS.mkdir(parents=True, exist_ok=True)
study = json.loads((ROOT/'web/guides/experiment-1/snapshot.json').read_text())
rows = study['rows']
assert len(rows) == 10 and study['completed_solver_runs'] == 10
outline = re.split(r'^---\s*$', (HERE/'DDP_Project_Presentation_30_Slides.md').read_text(encoding='utf-8'), flags=re.M)
assert len(outline) == 30

NAVY='102A3A'; INK='183847'; TEAL='007F83'; MINT='65D6BD'; GOLD='BD8132'
PAPER='F6F5F0'; WHITE='FFFFFF'; MUTED='58707B'; PALE='E5EFEB'; GRID='D6E1DE'
PURPLE='75549B'; RED='A74B46'; DARKCARD='193C4C'
TOPO={'gyroid':TEAL,'diamond':GOLD,'primitive':PURPLE}

plt.rcParams.update({'font.family':'DejaVu Sans','font.size':13,'axes.spines.top':False,
    'axes.spines.right':False,'axes.labelcolor':'#'+INK,'xtick.color':'#'+MUTED,
    'ytick.color':'#'+MUTED,'text.color':'#'+INK,'axes.edgecolor':'#'+GRID,
    'savefig.facecolor':'none','figure.facecolor':'none'})

def chart_save(fig,name):
    fig.savefig(ASSETS/(name+'.png'),dpi=220,bbox_inches='tight',transparent=True)
    fig.savefig(ASSETS/(name+'.svg'),bbox_inches='tight',transparent=True)
    plt.close(fig)

forces=np.array([r['metrics']['peak_contact_force_n'] for r in rows])
travel=np.array([r['metrics']['maximum_compression_mm'] for r in rows])
mass=np.array([r['metrics']['specimen_mass_kg']*1000 for r in rows])
colors=['#'+TOPO[r['request']['specimen']['topology']] for r in rows]

# Fresh chart pass: zero-based scales, recorded values, topology colour + run labels.
fig,ax=plt.subplots(figsize=(10.1,3.2))
ax.bar(range(1,11),forces,color=colors,width=.62)
ax.step(range(1,11),np.minimum.accumulate(forces),where='mid',color='#'+INK,lw=1.7,ls='--',label='Best measured so far')
for n in [1,3,5,9]:ax.text(n,forces[n-1]+125,f'{forces[n-1]:,.0f}',ha='center',fontsize=12,fontweight='bold')
ax.set(xlabel='Submitted simulation',ylabel='Peak contact force (N)',xticks=range(1,11),ylim=(0,6100))
ax.grid(axis='y',color='#'+GRID,alpha=.55);ax.set_axisbelow(True)
ax.legend(frameon=False,loc='upper right',fontsize=11)
chart_save(fig,'search_force')

fig,ax=plt.subplots(figsize=(5.6,3.7))
ax.scatter(travel,forces,s=110,c=colors,edgecolor='white',linewidth=1.4,zorder=3)
label_offsets={1:(8,6),2:(-13,17),3:(10,-14),4:(8,7),5:(-24,-14),6:(-17,10),7:(9,-14),8:(-17,13),9:(10,8),10:(10,-12)}
for i,(x,y) in enumerate(zip(travel,forces),1):
    ax.annotate(str(i),(x,y),xytext=label_offsets[i],textcoords='offset points',fontsize=11,
                arrowprops={'arrowstyle':'-','color':'#'+MUTED,'lw':.5})
ax.axvline(2.5,color='#'+RED,ls='--',lw=1.3)
ax.text(2.47,5900,'2.5 mm limit',ha='right',fontsize=10,color='#'+RED)
ax.set(xlabel='Maximum compression (mm)',ylabel='Peak contact force (N)',xlim=(0,2.7),ylim=(0,6300))
ax.grid(color='#'+GRID,alpha=.45)
chart_save(fig,'tradeoff')

histories=[]
for n in [1,9]:
    with (ROOT/f'web/guides/experiment-1/run-{n:02d}-history.csv').open(newline='') as f:
        histories.append(list(csv.DictReader(f)))
fig,ax=plt.subplots(figsize=(8.4,3.35))
for n,h,c in zip([1,9],histories,['#'+TEAL,'#'+PURPLE]):
    x=np.array([float(r['time_s'])*1000 for r in h]); y=np.array([float(r['contact_force_n']) for r in h])
    assert math.isclose(y.max(),forces[n-1])
    ax.plot(x,y,lw=2,color=c,label=f'Run {n} · '+('Gyroid baseline' if n==1 else 'Primitive candidate'))
ax.set(xlabel='Physical time (ms)',ylabel='Contact force (N)',xlim=(0,6),ylim=(0,5800))
ax.grid(color='#'+GRID,alpha=.55);ax.legend(frameon=False,fontsize=10,loc='upper right')
chart_save(fig,'force_history')

fig,ax=plt.subplots(figsize=(8.3,3.4))
times=[r['timing']['engine_seconds']/60 if 'timing' in r and 'engine_seconds' in r['timing'] else 0 for r in rows]
# Recorded engine durations from the audited run table, in seconds.
times=np.array([1097.91967,207.14968,424.23925,475.77912,290.65391,1124.32463,669.64562,79.15379,116.5102955,107.560626])/60
ax.bar(range(1,11),times,color=colors,width=.6)
ax.set(xlabel='Submitted simulation',ylabel='Native engine time (min)',xticks=range(1,11),ylim=(0,21))
ax.grid(axis='y',color='#'+GRID,alpha=.5);ax.set_axisbelow(True)
chart_save(fig,'runtime')

# Reconstruct only undeformed geometry for illustration, using saved physical inputs.
import sys
sys.path.insert(0,str(ROOT))
from local_sim.geometry import generate_tpms
for n in [1,2,9]:
    s=rows[n-1]['request']['specimen']
    m=generate_tpms(topology=s['topology'],dimensions_mm=s['dimensions_mm'],cells_per_axis=s['cells_per_axis'],samples_per_cell=s['samples_per_cell'],relative_density=.3,phase_radians=s['phase_radians'])
    vertices=np.array(m['vertices_mm']);tri=np.array(m['triangles'])-1
    assert len(vertices)==rows[n-1]['mesh']['node_count']
    fig=plt.figure(figsize=(5.5,5.5));ax=fig.add_subplot(111,projection='3d')
    v=vertices[tri];normal=np.cross(v[:,1]-v[:,0],v[:,2]-v[:,0]);normal/=np.maximum(np.linalg.norm(normal,axis=1)[:,None],1e-12)
    shade=.5+.5*np.abs(normal@np.array([.4,.25,.87]))
    from matplotlib.colors import to_rgb
    base=np.array(to_rgb('#65D6BD' if n==1 else '#'+TOPO[s['topology']]))
    facecolors=np.minimum(base[None,:]*shade[:,None]+.07,1)
    ax.add_collection3d(Poly3DCollection(v,facecolors=facecolors,edgecolors='none',rasterized=True))
    ax.set(xlim=(0,50),ylim=(0,50),zlim=(0,50));ax.set_box_aspect((1,1,1));ax.view_init(23,-55);ax.axis('off')
    ax.set_position([-.08,-.05,1.16,1.1])
    fig.savefig(ASSETS/f'specimen_{n}.png',dpi=240,transparent=True)
    plt.close(fig)

prs=Presentation();prs.slide_width=Inches(13.333333);prs.slide_height=Inches(7.5)
prs.core_properties.title='An Agentic AI Framework for Autonomous Computational Experimentation'
prs.core_properties.author='Akshat Kumar · IIT Bombay'
prs.core_properties.subject='DDP Project 1 · Academic presentation'
layout=[]

def col(h):return RGBColor.from_string(h)
def rect(s,x,y,w,h,fill=WHITE,line=None,radius=False):
    shape=s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE if radius else MSO_SHAPE.RECTANGLE,Inches(x),Inches(y),Inches(w),Inches(h))
    shape.fill.solid();shape.fill.fore_color.rgb=col(fill);shape.line.fill.background() if line is None else None
    shape._element.spPr.append(OxmlElement('a:effectLst'))
    if line:shape.line.color.rgb=col(line)
    if radius:
        try:shape.adjustments[0]=.12
        except Exception:pass
    return shape
def text(s,x,y,w,h,value,size=18,color=INK,bold=False,font='Aptos',align=None):
    shape=s.shapes.add_textbox(Inches(x),Inches(y),Inches(w),Inches(h))
    tf=shape.text_frame;tf.clear();tf.word_wrap=True
    tf.margin_left=tf.margin_right=Inches(.015);tf.margin_top=tf.margin_bottom=Inches(.015)
    for i,line in enumerate(str(value).split('\n')):
        p=tf.paragraphs[0] if i==0 else tf.add_paragraph()
        p.text=line;p.font.name=font;p.font.size=Pt(size);p.font.bold=bold;p.font.color.rgb=col(color)
        p.space_after=Pt(4);p.space_before=Pt(0)
        if align is not None:p.alignment=align
    return shape
def line(s,x1,y1,x2,y2,color=GRID,width=1,arrow=False):
    sh=s.shapes.add_connector(MSO_CONNECTOR.STRAIGHT,Inches(x1),Inches(y1),Inches(x2),Inches(y2))
    sh.line.color.rgb=col(color);sh.line.width=Pt(width)
    if arrow:
        end=OxmlElement('a:tailEnd');end.set('type','triangle');sh._element.spPr.find('{http://schemas.openxmlformats.org/drawingml/2006/main}ln').append(end)
    return sh
def arrow(s,x1,y1,x2,y2,color=TEAL):return line(s,x1,y1,x2,y2,color,1.5,True)
def image(s,path,x,y,w,h):
    from PIL import Image
    with Image.open(path) as im:iw,ih=im.size
    ratio=min(w/iw,h/ih);ww=iw*ratio;hh=ih*ratio
    return s.shapes.add_picture(str(path),Inches(x+(w-ww)/2),Inches(y+(h-hh)/2),width=Inches(ww),height=Inches(hh))
def tag(s,x,y,w,label,dark=False):
    rect(s,x,y,w,.34,DARKCARD if dark else PALE,radius=True)
    text(s,x+.09,y+.04,w-.18,.27,label,10,MINT if dark else TEAL,True)
def note(s,label,dark=False):text(s,.6,6.72,12,.31,label,11,'9EB4BE' if dark else MUTED)
def panel(s,x,y,w,h,title,body,accent=TEAL,dark=False):
    rect(s,x,y,w,h,DARKCARD if dark else WHITE,radius=True)
    rect(s,x,y,.045,h,accent)
    text(s,x+.22,y+.17,w-.44,.7,title,20,MINT if dark else accent,True)
    text(s,x+.22,y+.8,w-.44,h-.93,body,16,'DCE7E9' if dark else INK)
def bullets(s,x,y,w,items,size=20,color=INK,gap=.8):
    for j,item in enumerate(items):
        rect(s,x,y+j*gap+.1,.055,.18,TEAL)
        text(s,x+.22,y+j*gap,w-.22,gap-.05,item,size,color)
def metric(s,x,y,w,value,label,dark=False):
    text(s,x,y,w,.69,value,38,MINT if dark else TEAL,True,font='Aptos Display')
    text(s,x,y+.78,w,.52,label,14,'CFDDE1' if dark else MUTED)
def node(s,x,y,w,h,title,body='',dark=False,accent=False):
    rect(s,x,y,w,h,TEAL if accent else (DARKCARD if dark else WHITE),GRID if not dark and not accent else None,True)
    text(s,x+.16,y+.12,w-.32,.43 if body else h-.2,title,18,WHITE if accent else (MINT if dark else INK),True)
    if body:text(s,x+.16,y+.64,w-.32,h-.67,body,14,'E5F2F0' if accent else ('D0DFE4' if dark else MUTED))
def slide(title,kicker,number,dark=False,source=''):
    s=prs.slides.add_slide(prs.slide_layouts[6]);s.background.fill.solid();s.background.fill.fore_color.rgb=col(NAVY if dark else PAPER)
    text(s,.6,.31,11,.3,kicker.upper(),10,MINT if dark else TEAL,True)
    text(s,.6,.87,12.1,.78,title,31,WHITE if dark else INK,True,font='Georgia')
    line(s,.6,7.04,12.73,7.04,'31505E' if dark else GRID,.7)
    text(s,.6,7.13,8,.22,'IIT BOMBAY  /  DDP – 1  /  AKSHAT KUMAR',9,'90AAB5' if dark else MUTED)
    text(s,11.8,7.11,.92,.25,f'{number:02d} / 30',10,'90AAB5' if dark else MUTED,align=PP_ALIGN.RIGHT)
    # Detailed original outline serves as presenter notes; on-slide copy is paced.
    s.notes_slide.notes_text_frame.text=outline[number-1].strip()+('\n\nEvidence: '+source if source else '')
    layout.append({'slide':number,'title':title,'dark':dark,'source':source})
    return s
def table(s,x,y,width,headers,data,widths=None,row_h=.38,font=14,highlight=None):
    sh=s.shapes.add_table(len(data)+1,len(headers),Inches(x),Inches(y),Inches(width),Inches(row_h*(len(data)+1)))
    tb=sh.table
    if widths:
        for c,v in zip(tb.columns,widths):c.width=Inches(v)
    for i,row in enumerate([headers]+data):
        tb.rows[i].height=Inches(row_h)
        for j,value in enumerate(row):
            cell=tb.cell(i,j);cell.text=str(value);cell.margin_left=Inches(.1);cell.margin_right=Inches(.06);cell.margin_top=Inches(.035);cell.margin_bottom=Inches(.02)
            cell.fill.solid();cell.fill.fore_color.rgb=col(NAVY if i==0 else (PALE if i==highlight else (WHITE if i%2 else 'EFF1ED')))
            cell.vertical_anchor=MSO_ANCHOR.MIDDLE
            for p in cell.text_frame.paragraphs:
                p.font.name='Aptos';p.font.size=Pt(font);p.font.bold=i==0 or i==highlight;p.font.color.rgb=col(WHITE if i==0 else INK)
    return sh

# 01 — opening research identity.
s=slide('An Agentic AI Framework for','DDP project 1 · Research presentation',1,True)
text(s,.62,1.7,7.15,2.02,'Autonomous Computational\nExperimentation',37,WHITE,True,font='Georgia')
text(s,.65,3.62,6.3,.9,'From a research goal to experiments,\nmeasured results and the next decision.',23,'BBD1D8')
text(s,.65,5.18,6.7,.85,'Akshat Kumar · 22B4513\nDepartment of Mechanical Engineering, IIT Bombay',17,WHITE)
text(s,.65,6.2,6.6,.35,'Under the supervision of Prof. Alankar Alankar',14,'BBD1D8')
image(s,ASSETS/'specimen_1.png',7.5,1.3,5.6,5.5)
tag(s,9.08,6.25,2.6,'AI + COMPUTATIONAL MECHANICS',True)

s=slide('Let the agent conduct the investigation','01 / Motivation',2)
text(s,.65,1.9,6.8,1.03,'What should we test next — and why?',28,TEAL,True,font='Georgia')
bullets(s,.65,3,6.3,['Engineering experiments require many connected steps.','Manual coordination is slow and difficult to trace.','The user defines a goal; the agent plans and adapts.'],21,gap=.95)
for j,(t,b) in enumerate([('GOAL','Lower force. Limit travel.'),('EXPERIMENT','Choose a design. Run the tools.'),('EVIDENCE','Read results. Decide what follows.')]):
    node(s,8.0,1.95+j*1.4,4.6,1.08,t,b,accent=j==1)
    if j<2:arrow(s,10.3,3.04+j*1.4,10.3,3.32+j*1.4)
note(s,'Application: a lightweight protective insert that balances stiffness, mass and compression travel.')

s=slide('Three fields meet in one research loop','02 / Literature & industrial context',3)
panel(s,.65,1.95,3.9,3.85,'TPMS mechanics','Polymer lattices\nMaskery et al. · 2018\n\nPLA energy absorption\nSychov et al. · 2018\n\nMetallic sheet compression\nZhang et al. · 2018')
panel(s,4.72,1.95,3.9,3.85,'Tool-using agents','ReAct · action / observation\n\nLLMatDesign · materials discovery\n\nAtomAgents · alloy design\n\nCoscientist / A-Lab · science',PURPLE)
panel(s,8.79,1.95,3.9,3.85,'Industrial practice','nTop · lattice ranking\n\nSIMULIA Isight · design studies\n\nCarbon adidas 4DFWD\nManufactured lattice cushioning',GOLD)
text(s,.75,6.1,11.8,.55,'Our focus: connect model decisions to real FEM execution and a reviewable study record.',21,TEAL,True)
note(s,'Sources: report references [Maskery, Sychov, Zhang, ReAct, LLMatDesign, AtomAgents, Coscientist, A-Lab].')

s=slide('A goal-driven research system','03 / Objectives',4)
items=[('01','Plan','Translate a brief into experiments.'),('02','Act','Choose several supported inputs.'),('03','Measure','Run real finite-element calculations.'),('04','Interpret','Read results, diagnose and compare.'),('05','Remember','Keep notes and exact experiment records.'),('06','Supervise','Respect material and compute boundaries.')]
for i,(n,t,b) in enumerate(items):
    x=.65+(i%3)*4.1;y=1.95+(i//3)*2.13
    text(s,x,y,.6,.45,n,23,TEAL,True)
    text(s,x+.72,y,3.15,.5,t,23,INK,True)
    text(s,x+.72,y+.68,3.08,.88,b,19)
    line(s,x,y+1.79,x+3.86,y+1.79)
note(s,'Initial domain: Gyroid, Diamond and Primitive shell lattices under impact and compression.')

s=slide('What went into the project','04 / Implementation',5)
data=[['Browser workspace','Chat, input wizard, saved runs, graphs and progress'],['Agent & model integration','Checked tool calls, local inference and streamed answers'],['Investigation worker','Sequential studies, pause / cancel and persisted state'],['Simulation pipeline','Geometry, audited mesh, solver decks and extraction'],['Evidence & guidance','Histories, metrics, reference guides, notebook and memory']]
table(s,.65,1.94,12.02,['Layer','Custom implementation'],data,[3.5,8.52],.7,18)
tag(s,.7,6.34,3.35,'EXTERNAL: QWEN + OLLAMA')
tag(s,4.25,6.34,3.75,'EXTERNAL: OPENCOURANT FEM')
tag(s,8.2,6.34,4.2,'PYTHON + SCIENTIFIC LIBRARIES')

s=slide('The architecture: decisions meet measurements','05 / System connections',6,True)
nodes=[(.7,2.05,'User + browser','Goal, files and run permission'),(4.68,2.05,'Qwen via Ollama','Read context; choose a tool'),(8.66,2.05,'Tool dispatcher','Check typed arguments'),(8.66,4.4,'Admission + worker','Material, resources and mesh audit'),(4.68,4.4,'OpenCourant','CPU FEM + result extraction'),(.7,4.4,'Persistent evidence','Requests, metrics, logs and notes')]
for x,y,t,b in nodes:node(s,x,y,3.66,1.55,t,b,True,accent=t=='Qwen via Ollama')
for x1,y1,x2,y2 in [(4.37,2.82,4.6,2.82),(8.35,2.82,8.6,2.82),(10.49,3.64,10.49,4.31),(8.59,5.17,8.34,5.17),(4.6,5.17,4.36,5.17),(2.52,4.31,2.52,3.65)]:arrow(s,x1,y1,x2,y2,MINT)
text(s,.7,6.32,11.9,.36,'The model chooses the experiment. The tools calculate and return the measured response.',20,MINT,True)

s=slide('A workstation for AI and mechanics','06 / Server infrastructure',7)
metric(s,.7,1.95,4,'64','Physical CPU cores')
metric(s,4.9,1.95,4,'128','Logical CPUs')
metric(s,9.1,1.95,3.6,'16','Threads per simulation')
panel(s,.7,3.6,5.75,2.45,'CPU → finite-element solver','2 × AMD EPYC 9335\n32 cores per socket · Ubuntu 24.04\nApproximately 251 GiB usable RAM')
panel(s,6.68,3.6,5.95,2.45,'GPU → language model','2 × RTX PRO 5000, about 48 GiB each\nOllama uses a selected server GPU\nRecorded model: Qwen 35B, Q4_K_M',PURPLE)
note(s,'Hardware describes the recorded inspection. CPU topology is preserved in hardware.json; RAM/GPU values are historical.')

s=slide('Run remotely. Inspect from the laptop.','07 / Deployment',8)
node(s,.7,2.2,3.1,2.0,'Laptop browser','Chat / plots / animations\nlocalhost:8876')
node(s,4.45,2.2,3.1,2.0,'SSH tunnel','Private forwarding\n8876 → 8765',accent=True)
node(s,8.2,2.2,4.4,2,'Linux workstation','Website: 127.0.0.1:8765\nOllama: 127.0.0.1:11434')
arrow(s,3.85,3.2,4.4,3.2);arrow(s,7.6,3.2,8.15,3.2)
text(s,.8,4.88,11.8,.6,'tmux keeps the website, model service and background study running after SSH logout.',22,INK)
rect(s,.75,5.8,11.82,.56,NAVY,radius=True)
text(s,.95,5.91,11.4,.35,'bash ~/Agentic_Material_Design/scripts/start_server.sh',18,WHITE,font='Consolas')
note(s,'The browser displays results; meshing, native solver execution and study records stay on the server.')

s=slide('The model behind the research agent','08 / Local LLM',9,True)
text(s,.7,1.93,7,.76,'Qwen3.5–35B–A3B',40,WHITE,True,font='Georgia')
metric(s,.72,3.02,3.3,'35B','Total parameters',True)
metric(s,4.25,3.02,3.2,'3B','Active per token',True)
metric(s,8.22,3.02,4,'32,768','Configured context tokens',True)
panel(s,.75,4.85,5.65,1.53,'Mixture of Experts','Selected expert networks handle each token.',MINT,True)
panel(s,6.7,4.85,5.65,1.53,'Q4_K_M · Ollama','Quantised weights; GPU inference on the server.',MINT,True)
note(s,'Model architecture: official Qwen card. Quantisation and context: recorded deployment.',True)

s=slide('What the agent sees at each decision','09 / Context construction',10)
parts=[('Task + objective','Original request and study instructions'),('Budgets + counters','Approved limits and simulations launched'),('Configurations','Baseline and current full request'),('Measured evidence','Run result, histories and numerical checks'),('Study history','Trial table and validation ledger'),('Research state','Notebook, attachments and recent errors')]
for i,(t,b) in enumerate(parts):
    x=.7+(i%2)*6.15;y=1.92+(i//2)*1.48
    node(s,x,y,5.93,1.22,t,b,accent=i==3)
note(s,'Python constructs this record before the next model action: AgentResearcher.context().')

s=slide('Four sources of research context','10 / Knowledge & memory',11)
for x,t,b,a in [(.7,'Reference guides','Mechanics · geometry · impact\nInvestigation · failure recovery',TEAL),(3.77,'Project memory','Persistent preferences\nUser instructions across chats',PURPLE),(6.84,'Study notebook','Findings and hypotheses\nProposed next steps',GOLD),(9.91,'Experiment ledger','Exact inputs and run IDs\nMeasured results and timing',TEAL)]:
    panel(s,x,2.02,2.73,3.55,t,b,a)
text(s,.8,6.0,11.7,.5,'Guidance connects the goal to measured force, travel and energy.',21,TEAL,True)
note(s,'Guide files: agent_mechanics.md · agent_geometry.md · agent_impact.md · agent_investigation.md · agent_failures.md')

s=slide('Retrieval is connected to exact saved evidence','11 / Data pipeline',12)
for j,(t,b) in enumerate([('Guides','read_reference(topic)'),('Files','list_imports / read_import'),('Saved runs','read_run / read_history'),('Research notes','notebook + memory')]):
    node(s,.7,1.92+j*1.1,3.45,.92,t,b)
    arrow(s,4.2,2.38+j*1.1,5.15,3.95)
node(s,5.22,3.07,3.1,1.75,'Context builder','Bounded tool data\nTrial table + notebook',accent=True)
node(s,9.1,3.07,3.5,1.75,'Qwen decision','Select next tool\nReturn structured arguments')
arrow(s,8.38,3.95,9.02,3.95)
note(s,'Current retrieval: explicit tools over local files and records. Searchable mechanical-knowledge RAG is future work.')

s=slide('Tools to inspect, explain and compare','12 / Evidence tools',13)
groups=[('DISCOVER','get_capabilities · get_example\nlist_runs · list_experiments'),('READ EVIDENCE','read_run · read_experiment\nread_history · read_logs'),('DIAGNOSE + PLOT','diagnose_run · compare_runs\nplot_history · plot_histories'),('READ KNOWLEDGE','read_reference · read_memory\nlist_imports · read_import')]
for i,(t,b) in enumerate(groups):
    x=.7+(i%2)*6.13;y=1.94+(i//2)*2.03
    panel(s,x,y,5.9,1.82,t,b,TEAL if i<2 else PURPLE)
note(s,'Example: “Read Run 9, plot contact force against time, and explain its compression and numerical checks.”')

s=slide('Tools to design the next experiment','13 / Experiment tools',14)
data=[['compare_configurations','Exact changes, duplicates and prior failures'],['preview_configuration','Node/triangle counts and resource estimates'],['validate_mesh','Full preparation audit and diagnostic feedback'],['propose_experiment','Complete request, reason and expected outcome'],['write_notebook','Save compact findings and next steps'],['study_report / finish_study','Factual study table and recorded completion']]
table(s,.7,1.97,11.93,['Tool','What it returns or saves'],data,[4.15,7.78],.59,17)
text(s,.8,6.08,11.6,.52,'23 tools connect knowledge, experiments and measured results.',23,TEAL,True)

s=slide('A decision loop with real consequences','14 / Agent workflow',15,True)
for j,(t,b) in enumerate([('Read','Task + latest result'),('Investigate','Guides / plots / logs'),('Propose','Full design + hypothesis')]):node(s,.7+j*4.1,2.1,3.75,1.3,t,b,True)
arrow(s,4.5,2.75,4.75,2.75,MINT);arrow(s,8.6,2.75,8.85,2.75,MINT)
for j,(t,b) in enumerate([('Record + decide','Keep / revise / finish'),('Compute','Native CPU FEM + extraction'),('Audit','Material / resources / mesh')]):node(s,.7+j*4.1,4.55,3.75,1.3,t,b,True,accent=j==2)
arrow(s,10.78,3.48,10.78,4.47,MINT);arrow(s,8.85,5.2,8.6,5.2,MINT);arrow(s,4.75,5.2,4.5,5.2,MINT)
arrow(s,2.55,4.47,2.55,3.48,MINT)
text(s,.75,6.3,11.8,.4,'Response contract: tool + arguments_json + public message',20,MINT,True)
note(s,'Rejected requests return diagnostics to the model. The LLM selects the candidate; the supervisor checks admission.',True)

s=slide('Every study leaves a research journal','15 / User experience',16)
timeline=[('01','Proposal','Input changes, purpose and expected outcome'),('02','Live execution','Stage, native solver progress, ETA and terminal logs'),('03','Measured response','Metrics, inline charts and saved run link'),('04','Next decision','Notebook update and the next proposed experiment')]
for i,(n,t,b) in enumerate(timeline):
    y=1.95+i*1.12
    rect(s,.75,y,.48,.48,TEAL,radius=True);text(s,.8,y+.08,.38,.3,n,13,WHITE,True)
    if i<3:line(s,.99,y+.51,.99,y+1.08,TEAL,1.4)
    text(s,1.55,y,3.1,.4,t,22,INK,True);text(s,4.8,y,7.65,.7,b,19)
note(s,'A saved chain: user task → model action → request → native job → measured evidence → next decision.')

s=slide('The design space is a repeating architecture','16 / TPMS geometry',17)
for j,(n,title,c) in enumerate([(1,'GYROID',TEAL),(2,'DIAMOND',GOLD),(9,'PRIMITIVE',PURPLE)]):
    x=.7+j*4.13
    image(s,ASSETS/f'specimen_{n}.png',x,1.78,3.85,3.8)
    text(s,x,5.65,3.85,.4,title,18,c,True,align=PP_ALIGN.CENTER)
text(s,.8,6.25,11.6,.45,'Cell pitch = overall length / repeats.   50 mm ÷ 3 ≈ 16.67 mm;   50 mm ÷ 2 = 25 mm.',20,INK)
note(s,'Geometric controls: topology, dimensions, cell counts, wall thickness / relative density, and phase offsets.')

s=slide('From a continuous surface to shell elements','17 / Mesh preparation',18)
for i,t in enumerate(['Implicit\nsurface','Sampling\ngrid','Marching\ncubes','Quality\naudit','Solver\nmesh']):
    node(s,.72+i*2.48,1.98,2.15,1.1,t,accent=i==3)
    if i<4:arrow(s,2.91+i*2.48,2.53,3.14+i*2.48,2.53)
panel(s,.75,3.65,5.4,2.42,'DKT18 triangular thin shells','3 nodes per element\n5 through-thickness integration positions\nAssigned physical wall thickness')
table(s,6.55,3.65,5.95,['Quantity','Baseline','Run 9'],[['Samples / cell','11','11'],['Nodes','16,554','3,936'],['Triangles','31,644','7,264']],[2.75,1.6,1.6],.58,16)
note(s,'Audits: connectivity, loading-face paths, triangle quality, small features, orientation and implicit-surface residual.')

s=slide('Material behaviour and the role of thickness','18 / Material formulation',19)
table(s,.75,1.95,5.15,['PLA input','Study value'],[['Density','1,240 kg/m³'],['Young’s modulus','3,000 MPa'],['Poisson’s ratio','0.36'],['Material law','LAW36 elastic–plastic']],[2.6,2.55],.63,17)
panel(s,6.4,1.95,6.15,1.75,'Mass estimate','m ≈ ρ Aₛ t       Relative density ≈ Aₛ t / V')
panel(s,6.4,4.0,6.15,1.82,'Bending rigidity','D = E t³ / [12 (1 − ν²)]\nThickness strongly affects wall bending.',PURPLE)
text(s,.85,5.59,5.05,.64,'Plastic strain / stress (MPa):\n(0, 52) · (0.02, 55) · (1, 55)',17)
note(s,'Assumed isotropic PLA material inputs; LAW36 documentation and the report describe the constitutive law.')

s=slide('Explicit dynamics follows the impact event','19 / FEM solution',20)
rect(s,.95,2.15,3.0,.45,NAVY);text(s,1.04,2.22,2.8,.3,'Guided upper impactor',14,WHITE,True)
arrow(s,2.45,2.7,2.45,3.15)
image(s,ASSETS/'specimen_1.png',1.0,3.0,2.9,2.6)
rect(s,.95,5.64,3.0,.17,NAVY)
text(s,.95,5.96,3.5,.35,'Fixed lower platen',16,INK)
text(s,5.0,1.98,7.6,.6,'v₀ = √(2gh)        K₀ = mgh',28,TEAL,True)
table(s,5.0,2.93,7.55,['Impact condition','Recorded value'],[['Mass / equivalent height','1 kg / 100 mm'],['Initial speed / energy','1.4007 m/s / 0.981 J'],['Gap / event duration','0.5 mm / 6 ms'],['Time-step scale','0.3'],['Gravity during solve','Disabled']],[4.2,3.35],.49,16)
text(s,5.05,6.02,7.35,.53,'Acceleration → velocity → displacement',23,TEAL,True)
note(s,'Mass × acceleration = external + contact − internal − damping forces. OpenCourant uses explicit time integration.')

s=slide('Measurements turn a simulation into evidence','20 / Solver outputs',21)
for i,(t,b,c) in enumerate([('Peak force','Largest contact force\nFpk = max Fc(t)',TEAL),('Compression','Gap-corrected travel\nδmax = max δ(t)',PURPLE),('Mass','Material mass estimate\nm ≈ ρ Aₛ t',GOLD)]):panel(s,.75+i*4.08,1.96,3.85,2.16,t,b,c)
text(s,.85,4.55,11.5,.45,'Histories, energy, rebound and numerical checks explain the event.',24,INK,True)
text(s,.85,5.34,11.3,.75,'Impulse: J = ∫ Fc dt       Contact work: W = ∫ Fc dδ\nOutputs are saved as CSV histories, JSON summaries, logs and animation frames.',20)
note(s,'Source quantities include force in N, displacement in mm, time in s, mass in kg and energy in J.')

s=slide('Experiment 1 · Reduce impact force','21 / Agent-led case study',22,True)
text(s,.75,1.97,11.8,.85,'Minimise peak contact force',37,WHITE,True,font='Georgia')
metric(s,.78,3.28,3.7,'≤ 2.5 mm','Maximum compression',True)
metric(s,4.9,3.28,3.5,'≤ 50 g','Specimen mass',True)
metric(s,8.85,3.28,3.75,'50 mm','Each outer dimension',True)
text(s,.8,5.12,11.6,.6,'Vary topology, cell counts, wall thickness and phase offsets.',24,MINT,True)
text(s,.8,5.98,11.6,.56,'Fixed: PLA · 1 kg impactor · 100 mm equivalent drop · 6 ms · 11 samples/cell · 16 threads',16,'D2E0E4')
note(s,'Recorded study: 10 completed simulations out of 13 allowed; subsequent preparation failures and a decision-budget pause.',True)

s=slide('All ten completed simulations','22 / Measured results',23)
data=[]
for r in rows:
    q=r['request']['specimen'];m=r['metrics']
    data.append([r['iteration'],q['topology'].title(),' × '.join(map(str,q['cells_per_axis'])),f"{q['shell_wall_thickness_mm']:.3f}",f"{m['peak_contact_force_n']:,.2f}",f"{m['maximum_compression_mm']:.4f}",f"{m['specimen_mass_kg']*1000:.3f}"])
table(s,.68,1.89,12.0,['Run','Topology','Cells','Wall mm','Force N','Travel mm','Mass g'],data,[.6,1.9,2.0,1.3,2.05,2.05,2.1],.382,14,highlight=9)
text(s,.8,6.3,11.6,.38,'All ten meet the design limits. Run 9 has the lowest measured force.',20,TEAL,True)
note(s,'Runs 8 / 9 / 10 use phase [0,0,0] / [1,1,1] / [0.5,0.5,0.5] rad; Runs 1–7 use [0.2,0.4,1.0].')

s=slide('One hypothesis, one changed wall thickness','23 / Recorded decision: Run 4 → Run 5',24)
panel(s,.75,1.95,3.95,2.15,'RUN 4 · measured','1.2 mm walls\n1,802.78 N peak force\n1.0501 mm compression')
panel(s,8.63,1.95,3.95,2.15,'RUN 5 · measured','0.6 mm walls\n862.34 N peak force\n1.8296 mm compression',PURPLE)
text(s,4.95,2.4,3.4,1.0,'Thinner wall\nMore compliance',25,TEAL,True,align=PP_ALIGN.CENTER)
arrow(s,4.74,3.6,8.5,3.6)
for j,t in enumerate(['Write notebook','Preview counts','Validate mesh','Propose experiment']):
    tag(s,.8+j*3.08,4.7,2.85,t.upper())
text(s,.85,5.55,11.6,.65,'Force fell by 52.2%; compression increased within the 2.5 mm limit.',25,TEAL,True)
note(s,'The model estimated about 14 g; the measured model mass was 8.81 g. That measurement becomes next-step evidence.')

s=slide('Run 9 · The best tested feasible candidate','24 / Main result',25,True)
image(s,ASSETS/'specimen_9.png',.55,1.7,4.9,4.9)
text(s,5.85,1.98,6.65,.7,'Primitive · 2 × 2 × 2 cells',28,WHITE,True,font='Georgia')
text(s,5.85,2.81,6.65,.5,'0.6 mm walls · phase [1, 1, 1] rad',21,'BFD5DC')
metric(s,5.85,3.65,3.4,'83.99%','Lower peak contact force',True)
metric(s,9.45,3.65,3.1,'80.52%','Lower estimated mass',True)
text(s,5.88,5.35,6.55,.89,'850.02 N   ·   1.8610 mm   ·   8.810 g\n3,936 nodes   /   7,264 shell triangles',20,WHITE)
note(s,'Comparison with the starting design includes changes in topology, wall thickness, cell count and mass.',True)

s=slide('The search improves, explores and revisits','25 / Search trajectory & response',26)
image(s,ASSETS/'search_force.png',.72,1.87,7.45,3.5)
image(s,ASSETS/'tradeoff.png',8.24,1.87,4.4,3.5)
text(s,.85,5.74,11.7,.64,'Thin two-cell Primitive designs lower force by using more compression travel.',24,TEAL,True)
note(s,'The topology colours are Gyroid / teal, Diamond / gold and Primitive / purple. Run numbers identify every tested design.')

s=slide('Measured histories and computational cost','26 / Checks & runtime',27)
image(s,ASSETS/'force_history.png',.7,1.89,7.1,3.47)
metric(s,8.45,1.99,4.0,'84.64 min','Full recorded study')
text(s,8.48,3.52,4.05,1.35,'Baseline peak: 0.726 ms\nRun 9 peak: 1.985 ms\nEngine total: 76.55 min',18)
text(s,.85,5.62,11.5,.5,'All ten completed runs pass the available internal consistency checks.',23,TEAL,True)
text(s,.85,6.18,11.5,.37,'Largest errors: energy balance 0.0525% · artificial/internal energy 0.00350% · force–acceleration 0.1699%',15)
note(s,'16 configured threads per run. Baseline engine: 18.30 min; Run 9: 1.94 min. Final study state: paused after ten cases.')

s=slide('Two limits: physical prediction and AI judgement','27 / Limitations',28)
panel(s,.75,1.97,5.9,3.97,'Physical model','Real PLA can crack, delaminate and fail.\n\nCurrent material law has no calibrated fracture model.\n\nPrinted properties, impact mesh convergence and matched experiments need validation.',RED)
panel(s,6.9,1.97,5.7,3.97,'General-purpose LLM','Can hallucinate values or misread mechanics.\n\nSpecialist mechanical fine-tuning was not performed.\n\nObserved errors: mass prediction, run counting and exhausted decision actions.',PURPLE)
note(s,'The agent can interpret only the physical behaviour and measurements represented by its connected tools.')

s=slide('Close the loop with knowledge and real specimens','28 / Future work',29)
for j,(t,b,c) in enumerate([('Better decisions','Evaluate a larger LLM\nCompare under equal budgets',TEAL),('Mechanical RAG','Sourced material data\nEquations, printing and failure guidance',PURPLE),('Physical evidence','Print baseline + selected designs\nCompression and impact tests',GOLD)]):panel(s,.75+j*4.07,1.95,3.82,2.82,t,b,c)
text(s,.85,5.14,11.5,.64,'Knowledge → agent → simulation → print → test → calibrated evidence',25,TEAL,True)
text(s,.85,6.0,11.5,.5,'Prepare H2S specimens after checking nozzle, filament, slicing paths, supports and measured wall thickness.',17)

s=slide('An agent, a toolset, a record of evidence','29 / Conclusions & discussion',30,True)
text(s,.8,1.97,11.7,1.47,'AI decisions connected to\nreal computational experiments.',38,WHITE,True,font='Georgia')
for x,v,l in [(.82,'10','Completed simulations'),(4.94,'83.99%','Lower peak force'),(9.0,'23','Investigation tools')]:metric(s,x,3.84,3.55,v,l,True)
text(s,.85,5.7,11.5,.57,'Next: stronger knowledge support and matched laboratory validation.',22,MINT,True)
text(s,.85,6.34,11.5,.4,'Thank you · Questions and discussion',18,'D3E2E6')

assert len(prs.slides)==30
for i,s in enumerate(prs.slides,1):
    for sh in s.shapes:
        assert sh.left>=0 and sh.top>=0,(i,sh.name,'negative position')
        assert sh.left+sh.width<=prs.slide_width+Inches(.03),(i,sh.name,'right overflow')
        assert sh.top+sh.height<=prs.slide_height+Inches(.03),(i,sh.name,'bottom overflow')
        if sh.has_text_frame:
            for p in sh.text_frame.paragraphs:
                for r in p.runs:
                    if r.font.size and r.font.size<Pt(8):raise AssertionError((i,'too small'))
dest=OUT/'DDP_Project_Presentation_Akshat_Kumar.pptx';prs.save(dest)
(OUT/'slide_manifest.json').write_text(json.dumps({'slides':layout,'data_source':'web/guides/experiment-1/snapshot.json','completed_runs':10,'slide_count':30,'palette':{'navy':NAVY,'teal':TEAL,'mint':MINT,'paper':PAPER,'primitive':PURPLE,'diamond':GOLD}},indent=2),encoding='utf-8')
print(json.dumps({'powerpoint':str(dest),'slides':30,'bytes':dest.stat().st_size,'assets':len(list(ASSETS.glob('*')))},indent=2))
