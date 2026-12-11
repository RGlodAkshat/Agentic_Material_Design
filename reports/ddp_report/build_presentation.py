"""Build an editable research presentation from preserved evidence.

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
outline_text = (HERE/'DDP_Project_Presentation_EDITABLE.md').read_text(encoding='utf-8')
outline_text = outline_text[outline_text.index('# Slide 01'): ]
outline = re.split(r'^---\s*$', outline_text, flags=re.M)
assert len(outline) == 34
SLIDE_COUNT=len(outline)
from build_opening_illustration import ASSETS as _opening_assets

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
    number=len(prs.slides)
    text(s,.6,.31,11,.3,kicker.upper(),10,MINT if dark else TEAL,True)
    text(s,.6,.87,12.1,.78,title,29 if len(title)>58 else 31,WHITE if dark else INK,True,font='Georgia')
    line(s,.6,7.04,12.73,7.04,'31505E' if dark else GRID,.7)
    text(s,.6,7.13,8,.22,'IIT BOMBAY  /  DDP – 1  /  AKSHAT KUMAR',9,'90AAB5' if dark else MUTED)
    text(s,11.8,7.11,.92,.25,f'{number:02d} / {SLIDE_COUNT}',10,'90AAB5' if dark else MUTED,align=PP_ALIGN.RIGHT)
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

# Compact cards and orthogonal paths keep the detailed diagrams editable.
def card(s,x,y,w,h,title,body,accent=TEAL,dark=False,size=17):
    rect(s,x,y,w,h,DARKCARD if dark else WHITE,radius=True)
    rect(s,x,y,.045,h,accent)
    text(s,x+.19,y+.17,w-.38,.59,title,19,MINT if dark else accent,True)
    text(s,x+.19,y+.85,w-.38,h-.98,body,size,'DCE7E9' if dark else INK)

def box(s,x,y,w,h,title,body='',accent=False,dark=False):
    rect(s,x,y,w,h,TEAL if accent else (DARKCARD if dark else WHITE),None if dark or accent else GRID,True)
    title_color=WHITE if accent else (MINT if dark else INK)
    body_color='D5E8E8' if accent or dark else MUTED
    if body and h<.8:
        text(s,x+.12,y+.055,w-.24,.27,title,14,title_color,True,align=PP_ALIGN.CENTER)
        text(s,x+.12,y+.36,w-.24,.25,body,11,body_color,align=PP_ALIGN.CENTER)
    elif body and h<=1.1:
        text(s,x+.12,y+.055,w-.24,.29,title,14,title_color,True,align=PP_ALIGN.CENTER)
        text(s,x+.12,y+.4,w-.24,h-.43,body,12,body_color,align=PP_ALIGN.CENTER)
    elif body:
        text(s,x+.12,y+.08,w-.24,.54,title,15,title_color,True,align=PP_ALIGN.CENTER)
        text(s,x+.12,y+.68,w-.24,h-.71,body,12,body_color,align=PP_ALIGN.CENTER)
    else:
        text(s,x+.12,y+.08,w-.24,h-.16,title,15,title_color,True,align=PP_ALIGN.CENTER)

def path(s,points,color=TEAL,head=True):
    for j,(a,b) in enumerate(zip(points,points[1:])):
        line(s,*a,*b,color,1.4,head and j==len(points)-2)

s=slide('','',1,True)
rect(s,.65,.43,5.65,1.28,WHITE,radius=True)
image(s,ROOT/'web/iitb-logo.png',.81,.57,5.3,1.0)
tag(s,10.35,.65,2.35,'DUAL DEGREE PROJECT · 1',True)
text(s,.65,2.05,7.55,2.38,'An Agentic AI Framework for\nAutonomous Computational\nExperimentation',33,WHITE,True,font='Georgia')
text(s,.68,4.53,7.25,.72,'An AI agent that independently investigates\nmechanical-engineering problems.',18,'BBD1D8')
text(s,.68,5.48,7.2,.78,'Akshat Kumar · 22B4513\nDepartment of Mechanical Engineering, IIT Bombay',16,WHITE)
text(s,.68,6.45,7.1,.32,'Under the supervision of Prof. Alankar Alankar',14,'BBD1D8')
image(s,ASSETS/'specimen_1.png',7.95,1.8,5.0,4.9)
layout[-1]['title']='An Agentic AI Framework for Autonomous Computational Experimentation'


s=slide('An agent that pursues an engineering problem','01 / Project aim',2)
motivation=text(s,.7,2.04,6.05,1.72,'Give it an engineering problem.\nLet it investigate independently.',25,TEAL,True,font='Georgia')
motivation.name='opening-motivation'
text(s,.7,3.73,6.0,1.9,'Build an AI agent that plans and conducts\ncomputational experiments, studies the\nevidence and decides what to investigate\nnext towards a user-defined goal.',21,INK)
text(s,.7,5.91,6.15,.47,'Autonomous investigation in mechanics.',19,TEAL,True)
panel(s,7.2,2.0,5.4,1.65,'AI agents','Tool use · autonomy · memory',TEAL)
text(s,9.4,3.73,1,.6,'+',27,TEAL,True,align=PP_ALIGN.CENTER)
panel(s,7.2,4.42,5.4,1.65,'Mechanical engineering','Materials · geometry · simulation',PURPLE)
note(s,'Personal motivation: combine my interest in AI agents with mechanical engineering.')


s=slide('From a user question to a real experiment','System overview / The entire workspace',0,True)
stages=[('User + chat','Goal, constraints\nFiles and saved runs'),('Decision context','Task + evidence\nGuides and notebook'),('Qwen agent','Select an action\nExplain its purpose'),('Tool interface','Read / plot / validate\nPropose an experiment'),('Simulation','Audited mesh + CPU FEM\nExtract measurements'),('Saved results','Metrics, histories\nLogs and figures')]
for i,(title,body) in enumerate(stages):
    x=.63+i*2.07
    box(s,x,2.57,1.84,1.66,title,body,accent=i==2,dark=True)
    if i<5:arrow(s,x+1.87,3.38,x+2.04,3.38,MINT)
path(s,[(11.9,4.29),(11.9,5.13),(3.62,5.13),(3.62,4.29)],MINT)
text(s,4.13,4.61,6.8,.35,'Measured evidence informs the next decision',19,MINT,True,align=PP_ALIGN.CENTER)
text(s,.78,1.91,11.65,.38,'The user defines the problem. The agent decides how to investigate it.',23,WHITE)
text(s,.78,5.72,11.6,.9,'One connected workspace for planning, computation and review.',25,WHITE,True,font='Georgia')
note(s,'The browser is the interface; the server runs the model, tools, native solver and saved study.',True)


s=slide('How one decision becomes the next experiment','System overview / Decision and execution flow',0)
box(s,4.3,1.82,4.46,.65,'Build decision context','Goal + limits + current result + notebook')
box(s,4.3,2.77,4.46,.66,'Qwen selects an action','Tool + arguments + public decision note',accent=True)
arrow(s,6.53,2.48,6.53,2.71)
box(s,.78,3.67,2.7,.9,'Read / compare / plot','Saved results, histories and guides')
box(s,4.3,3.79,4.46,.76,'Propose an experiment','Complete request + changes + hypothesis')
box(s,9.55,3.67,2.85,.9,'Finish the study','Measured best run + conclusion')
path(s,[(4.3,3.10),(2.13,3.10),(2.13,3.60)])
path(s,[(8.76,3.10),(10.97,3.10),(10.97,3.60)])
arrow(s,6.53,3.44,6.53,3.72)
path(s,[(.78,4.12),(.42,4.12),(.42,2.14),(4.23,2.14)])
diamond=s.shapes.add_shape(MSO_SHAPE.DIAMOND,Inches(4.85),Inches(4.84),Inches(3.36),Inches(.94))
diamond.fill.solid();diamond.fill.fore_color.rgb=col(PALE);diamond.line.color.rgb=col(TEAL)
text(s,5.18,5.08,2.7,.43,'Request + mesh valid?',14,TEAL,True,align=PP_ALIGN.CENTER)
arrow(s,6.53,4.56,6.53,4.78)
box(s,.78,4.94,2.7,.85,'Return diagnostics','Save the error; revise or stop')
arrow(s,4.79,5.31,3.54,5.31);text(s,4.03,4.98,.5,.27,'No',12,RED,True)
path(s,[(.72,5.36),(.42,5.36),(.42,2.14),(4.23,2.14)])
box(s,4.3,6.09,4.46,.56,'Run FEM → extract → save result')
arrow(s,6.53,5.83,6.53,6.02);text(s,6.67,5.81,.5,.24,'Yes',12,TEAL,True)
path(s,[(8.83,6.37),(12.89,6.37),(12.89,2.14),(8.83,2.14)])
text(s,9.35,5.61,3.0,.39,'Next decision',15,TEAL,True,align=PP_ALIGN.RIGHT)
text(s,9.57,4.93,2.85,.63,'Admission checks\nMaterial · count · resources · mesh',13,MUTED)
note(s,'The agent chooses the candidate. Checked tools return measurements or actionable failure feedback.')


s=slide('Two mechanical tests, one research workspace','Simulation / Supported tests',0)
for j,(title,sub,c) in enumerate([('Compression','Prescribed platen motion',TEAL),('Impact','Incident impactor velocity',PURPLE)]):
    x=.72+j*6.13
    rect(s,x,1.95,5.88,4.6,WHITE,radius=True)
    text(s,x+.23,2.12,5.42,.49,title,25,c,True,font='Georgia')
    image(s,ASSETS/'specimen_1.png',x+.18,2.82,2.65,2.62)
    rect(s,x+.66,2.83,1.68,.12,c);rect(s,x+.66,5.28,1.68,.12,NAVY)
    arrow(s,x+1.49,2.44,x+1.49,2.78,c)
    text(s,x+2.95,3.0,2.57,.75,sub,20,c,True)
    text(s,x+2.95,3.99,2.57,1.28,'Force–displacement\nStiffness and strain\nDeformation' if j==0 else 'Force–time\nMaximum compression\nEnergy and rebound',18)
    text(s,x+.27,5.83,5.32,.4,'Fixed lower support · guided upper platen',15,MUTED)
note(s,'Both tests return a measured mechanical response for analysis by the agent.')


s=slide('What defines one complete simulation?','Simulation / Required inputs',0)
groups=[('01 / Geometry','Topology, dimensions (mm), cell counts, wall thickness and phase.'),('02 / Material','Density (kg/m³), elasticity and plastic stress–strain data.'),('03 / Test conditions','Loading axis; compression motion or impact mass, height, gap and duration.'),('04 / Contact','Platen friction, wall self-friction and self-contact.'),('05 / Numerics','Sampling resolution, time-step scale and damping.'),('06 / Outputs','Recorded history intervals and animation frames.')]
for i,(t,b) in enumerate(groups):card(s,.72+(i%3)*4.12,1.96+(i//3)*2.17,3.86,1.96,t,b,TEAL if i<3 else PURPLE,size=18)
note(s,'The manual website and the agent use the same complete experiment format.')


s=slide('TPMS: connected sheets that repeat in 3D','Simulation / Lattice architecture',17)
for j,(n,title,c) in enumerate([(1,'GYROID',TEAL),(2,'DIAMOND',GOLD),(9,'PRIMITIVE',PURPLE)]):
    x=.7+j*4.13
    image(s,ASSETS/f'specimen_{n}.png',x,1.78,3.85,3.8)
    text(s,x,5.65,3.85,.4,title,18,c,True,align=PP_ALIGN.CENTER)
text(s,.8,6.19,11.6,.53,'Lightweight connected sheets · tunable load paths · compact design space',22,TEAL,True)
note(s,'Common trigonometric midsurface approximations. The three recorded examples have different design settings.')


s=slide('Wall thickness, density and boundary phase','Simulation / Wall and boundary design',0)
for j,(title,body,c) in enumerate([('Wall thickness','Physical sheet thickness t.\nChanges material quantity\nand bending resistance.',TEAL),('Relative density','Material volume / envelope.\nAn alternative wall definition\nthat resolves thickness.',GOLD),('Phase offsets','Shift the periodic pattern.\nChange the boundary cuts\nand contact with platens.',PURPLE)]):
    x=.74+j*4.1
    card(s,x,3.71,3.85,2.57,title,body,c,size=18)
    if j==0:
        rect(s,x+.68,2.3,2.45,.43,c);line(s,x+.68,2.88,x+3.13,2.88,c);text(s,x+.55,2.98,2.75,.4,'Assigned thickness t',16,c,True,align=PP_ALIGN.CENTER)
    elif j==1:
        for k in range(10):rect(s,x+.83+(k%5)*.48,2.15+(k//5)*.48,.35,.35,c if k<4 else GRID)
        text(s,x+.75,3.15,2.6,.3,'Material fraction',16,c,True,align=PP_ALIGN.CENTER)
    else:
        for k in range(4):
            line(s,x+.72+k*.55,2.18,x+1.12+k*.55,2.93,c,2)
        arrow(s,x+.77,3.13,x+2.91,3.13,c)
        text(s,x+.75,3.34,2.6,.25,'Shift inside the envelope',14,c,True,align=PP_ALIGN.CENTER)
note(s,'The study selects thickness or target relative density. Several permitted geometry controls can change together.')


s=slide('Material, loading and contact define the test','Simulation / Physical conditions',0)
card(s,.74,2.05,3.85,3.7,'Material','Density and elasticity\nPlastic stress–strain response\n\nSets mass and internal\nmechanical resistance.',TEAL, size=19)
card(s,4.84,2.05,3.85,3.7,'Loading','Compression: imposed motion\nImpact: mass, speed and gap\n\nChoose loading direction\nand event duration.',PURPLE,size=19)
card(s,8.94,2.05,3.65,3.7,'Contact','Platen friction\nWall self-contact\n\nDefines interactions with\nsupports and other walls.',GOLD,size=19)
text(s,.87,6.05,11.58,.47,'The research brief identifies what stays fixed while geometry is compared.',22,TEAL,True)
note(s,'A study starts with its chosen material law. The approved material fingerprint is protected during that study.')


s=slide('From a surface equation to a validated mesh','Simulation / Geometry preparation',0)
for i,t in enumerate(['Surface\nequation','Sampling\ngrid','Marching\ncubes','Smooth +\nproject','Quality\naudit','Solver\ndeck']):
    x=.7+i*2.07
    box(s,x,1.99,1.8,1.0,t,accent=i==4)
    if i<5:arrow(s,x+1.84,2.49,x+2.02,2.49)
card(s,.75,3.6,5.15,2.57,'Full preparation audit','Connectivity and loading-face paths\nTriangle shape, small edges and areas\nConsistent orientation and surface residual',TEAL,size=18)
rect(s,6.2,3.6,6.35,2.57,WHITE,radius=True)
for a,b in [((6.66,5.49),(7.56,4.02)),((7.56,4.02),(8.53,5.49)),((8.53,5.49),(6.66,5.49))]:line(s,*a,*b,PURPLE,2)
for x,y in [(6.66,5.49),(7.56,4.02),(8.53,5.49)]:
    e=s.shapes.add_shape(MSO_SHAPE.OVAL,Inches(x-.055),Inches(y-.055),Inches(.11),Inches(.11));e.fill.solid();e.fill.fore_color.rgb=col(PURPLE);e.line.fill.background()
text(s,8.95,3.86,3.32,.46,'DKT18 thin shell',22,PURPLE,True)
text(s,8.95,4.58,3.3,1.3,'3 nodes per triangle\nAssigned wall thickness\n5 integration positions\nthrough the thickness',17)
note(s,'Samples per cell defines the extraction grid. The audit returns actual mesh counts and pass/fail feedback.')


s=slide('Material behaviour and the role of thickness','Simulation / Material formulation',19)
table(s,.75,1.95,5.15,['PLA input','Study value'],[['Density','1,240 kg/m³'],['Young’s modulus','3,000 MPa'],['Poisson’s ratio','0.36'],['Material law','LAW36 elastic–plastic']],[2.6,2.55],.63,17)
panel(s,6.4,1.95,6.15,1.75,'Mass estimate','m ≈ ρ Aₛ t       Relative density ≈ Aₛ t / V')
panel(s,6.4,4.0,6.15,1.82,'Bending rigidity','D = E t³ / [12 (1 − ν²)]\nThickness strongly affects wall bending.',PURPLE)
text(s,.85,5.59,5.05,.64,'Plastic strain / stress (MPa):\n(0, 52) · (0.02, 55) · (1, 55)',17)
note(s,'Assumed isotropic PLA material inputs; LAW36 documentation and the report describe the constitutive law.')


s=slide('FEM balances forces on the moving structure','Simulation / Equation of motion',0,True)
rect(s,.9,2.25,3.1,.24,MINT)
image(s,ASSETS/'specimen_1.png',.78,2.65,3.38,2.8)
rect(s,.9,5.55,3.1,.17,'86A5B0')
arrow(s,2.45,1.95,2.45,2.2,MINT)
text(s,.96,5.99,3.1,.4,'Fixed lower support',16,'BBD1D8')
text(s,4.62,2.04,7.87,.57,'Mass × acceleration = net force',25,MINT,True)
text(s,4.62,2.96,7.87,.75,'M a = Fext + Fcontact − Fint − Fdamp',26,WHITE,True,font='Cambria Math')
text(s,4.68,4.12,7.6,1.35,'M: nodal mass matrix; a: acceleration\nInternal force: deformed shells + material law\nContact, loading and damping complete the balance.',20,'DCE7E9')
text(s,4.68,5.88,7.6,.45,'Impact starts with v₀ = √(2gh) and K₀ = mgh.',22,MINT,font='Cambria Math')
note(s,'OpenCourant evaluates shell deformation, material response, contact and the resulting motion.',True)


s=slide('Explicit dynamics: many small time steps','Simulation / Time integration',0)
for j,(n,title,eq,desc) in enumerate([('01','Acceleration','aₙ = M⁻¹ Rₙ','Net force divided by nodal mass.'),('02','Velocity','vₙ₊½ = vₙ₋½ + Δt aₙ','Advance the half-step velocity.'),('03','Displacement','uₙ₊₁ = uₙ + Δt vₙ₊½','Move nodes; recalculate forces.')]):
    x=.75+j*4.08
    rect(s,x,1.99,3.82,2.79,WHITE,radius=True)
    tag(s,x+.21,2.2,.58,n)
    text(s,x+.21,2.83,3.38,.42,title,22,TEAL,True)
    text(s,x+.2,3.49,3.43,.48,eq,24,INK,font='Cambria Math')
    text(s,x+.21,4.19,3.38,.43,desc,15,MUTED)
    if j<2:arrow(s,x+3.86,3.27,x+4.03,3.27)
text(s,.89,5.15,11.6,.55,'Stable step scale: Δtcrit ~ element length / wave speed',27,TEAL,True,font='Cambria Math')
text(s,.89,5.98,11.6,.55,'Element size, wave speed and contact set stability; the time-step scale multiplies the solver’s stable step.',18)
note(s,'R = net nodal force. Half-step velocity is evaluated between displacement steps; milliseconds may need many updates.')


s=slide('Measurements turn a simulation into evidence','Simulation / Solver outputs',0)
for j,(t,b,c) in enumerate([('Peak force','Largest contact force\nFpk = max Fc(t)',TEAL),('Compression','Gap-corrected travel\nδmax = max δ(t)',PURPLE),('Specimen mass','Material mass estimate\nm ≈ ρ Aₛ t',GOLD)]):card(s,.75+j*4.08,1.97,3.83,2.0,t,b,c,size=20)
text(s,.88,4.27,11.6,.5,'Impulse J = ∫ Fc dt     ·     Contact work W = ∫ Fc dδ',24,TEAL,font='Cambria Math')
rect(s,.75,5.03,11.99,1.23,WHITE,radius=True)
text(s,.97,5.17,11.55,.32,'Numerical evidence returned with each result',19,INK,True)
text(s,.97,5.67,11.55,.43,'Solver completion · mesh quality · energy balance · artificial energy · force–acceleration consistency',17,MUTED)
note(s,'CSV histories · JSON summaries · logs · animation frames. Convergence status follows the evidence available.')


s=slide('The model behind the research agent','Local LLM / Model specifications',9,True)
text(s,.7,1.93,7,.76,'Qwen3.5–35B–A3B',40,WHITE,True,font='Georgia')
metric(s,.72,3.02,3.3,'35B','Total parameters',True)
metric(s,4.25,3.02,3.2,'3B','Active per token',True)
metric(s,8.22,3.02,4,'32,768','Configured context tokens',True)
panel(s,.75,4.85,5.65,1.53,'Mixture of Experts','Selected expert networks handle each token.',MINT,True)
panel(s,6.7,4.85,5.65,1.53,'Q4_K_M · Ollama','Quantised weights; GPU inference on the server.',MINT,True)
note(s,'Model architecture: official Qwen card. Quantisation and context: recorded deployment.',True)


s=slide('The website and computation run on the server','Local LLM / Recorded deployment',0)
box(s,.77,2.09,3.52,.92,'Laptop browser','Localhost:8876')
box(s,.77,3.61,3.52,.92,'Private SSH tunnel','Browser traffic to server loopback',accent=True)
box(s,.77,5.13,3.52,.92,'Server workspace','Website + Python worker + Ollama')
arrow(s,2.53,3.06,2.53,3.54);arrow(s,2.53,4.59,2.53,5.07)
data=[['OS','Ubuntu 24.04 workstation'],['CPU','2 × AMD EPYC 9335; 64 cores / 128 logical'],['FEM allocation','16 configured CPU solver threads'],['RAM','Approximately 251 GiB usable'],['GPU','2 × RTX PRO 5000; ~48 GiB each'],['Model service','Ollama; selected GPU; qwen3.5:35b'],['Services','Website :8765; Ollama :11434 (loopback)']]
table(s,4.79,2.03,7.79,['Component','Recorded setup'],data,[1.95,5.84],.51,16)
note(s,'The server performs meshing, inference, simulation and storage; the recorded hardware is shared, not all allocated to one run.')


s=slide('Four sources of research context','Knowledge and memory / Connected information',0)
for x,y,title,body,c in [(.75,1.94,'Reference guides','Mechanics, geometry and impact\nInvestigation and failure recovery',TEAL),(.75,4.15,'Project memory','Persistent preferences\nUser instructions across chats',PURPLE),(8.55,1.94,'Study notebook','Findings and hypotheses\nProposed next steps',GOLD),(8.55,4.15,'Experiment ledger','Exact inputs, results and run IDs\nNumerical checks and timing',TEAL)]:
    card(s,x,y,4.03,1.89,title,body,c,size=16)
box(s,5.19,3.38,2.98,1.18,'Qwen agent','Consult evidence and guidance',accent=True)
for a,b in [((4.83,2.87),(5.13,3.67)),((4.83,5.05),(5.13,4.2)),((8.5,2.87),(8.23,3.67)),((8.5,5.05),(8.23,4.2))]:arrow(s,*a,*b)
note(s,'Also available: uploaded files, saved histories and logs, meshing, plotting, simulation and on-request printing exports.')


s=slide('Knowledge the agent can consult','Local LLM / Connected resources',0)
resources=[('Mechanical knowledge','Force, stiffness, deformation,\nenergy and rebound.'),('Geometry guidance','Topology, cells, walls, boundary\ncuts and manufacturing relevance.'),('Material + test information','Assumptions, units, loading\nand supplied reference values.'),('Simulation quality','Mesh quality, numerical checks,\nsolver errors and failure diagnosis.'),('Research guidance','Objectives, hypotheses, fair\ncomparisons and saved findings.')]
for j,(t,b) in enumerate(resources):
    x=.75+j*4.08 if j<3 else 2.76+(j-3)*4.08
    y=1.98 if j<3 else 4.26
    card(s,x,y,3.83,1.98,t,b,TEAL if j%2==0 else PURPLE,size=17)
note(s,'Measured experiment data is the primary evidence for numerical conclusions; guides, uploads and notes supply context.')


s=slide('What the agent sees before each decision','Local LLM / Decision context',0,True)
parts=[('Task + objective','Original request and study instructions'),('Limits + counters','Approved boundaries and submitted jobs'),('Configurations','Baseline and current full experiment'),('Measured evidence','Result, history preview and quality checks'),('Study history','Experiment table and mesh-validation record'),('Research state','Notebook, attachments and recent errors')]
for j,(t,b) in enumerate(parts):
    card(s,.76+(j%2)*6.13,1.97+(j//2)*1.51,5.88,1.32,t,b,MINT,True,size=16)
note(s,'The next decision is grounded in the task, available budget and measured history.',True)


s=slide('Build a focused context from a persistent record','Local LLM / Context assembly',0)
stages=[('Recover task','Goal, baseline\nFixed inputs + limits'),('Add current result','Request and run ID\nMetrics or diagnostics'),('Summarise history','Experiment table\nValidation + notebook'),('Attach resources','Uploads and relevant\nguidance available'),('Ask the model','Decision context\nThen requested tool data')]
for j,(t,b) in enumerate(stages):
    x=.76+j*2.48
    box(s,x,2.35,2.22,1.68,t,b,accent=j==4)
    if j<4:arrow(s,x+2.26,3.19,x+2.43,3.19)
rect(s,.78,4.85,11.79,1.2,NAVY,radius=True)
text(s,1.0,5.03,11.3,.38,'Persistent evidence stays on disk',23,MINT,True)
text(s,1.0,5.57,11.3,.33,'Exact requests, tool events, histories and notes remain available beyond the working context.',17,WHITE)
note(s,'Compact summaries and bounded recent exchanges preserve the main task and current research state.')


s=slide('Tools turn a decision into an experiment','Agent capabilities / Experiment tools',0)
data=[['compare_configurations','Exact changes, duplicates and earlier failures'],['preview_configuration','Node/triangle counts and resource estimates'],['validate_mesh','Full preparation audit and diagnostic feedback'],['propose_experiment','Complete request, reason and expected outcome'],['write_notebook','Save compact findings and next steps'],['study_report / finish_study','Study table and the final recorded decision']]
table(s,.76,1.94,11.81,['Tool','Returned information or saved action'],data,[4.08,7.73],.5,17)
rect(s,.78,5.67,11.79,.78,PALE,radius=True)
text(s,.97,5.78,11.36,.53,'Printing: generate_print_package + read_print_export → STL / 3MF, previews, parameters and report.',17,TEAL,True)
note(s,'25 current study actions; the recorded impact study used 23. Printing exports are separate from FEM submissions.')


s=slide('Observe, explain, change and test again','Iteration / Result-driven design',15,True)
for j,(t,b) in enumerate([('Read','Task + latest result'),('Investigate','Guides / plots / logs'),('Propose','Full design + hypothesis')]):node(s,.7+j*4.1,2.1,3.75,1.3,t,b,True)
arrow(s,4.5,2.75,4.75,2.75,MINT);arrow(s,8.6,2.75,8.85,2.75,MINT)
for j,(t,b) in enumerate([('Record + decide','Keep / revise / finish'),('Compute','Native CPU FEM + extraction'),('Audit','Material / resources / mesh')]):node(s,.7+j*4.1,4.55,3.75,1.3,t,b,True,accent=j==2)
arrow(s,10.78,3.48,10.78,4.47,MINT);arrow(s,8.85,5.2,8.6,5.2,MINT);arrow(s,4.75,5.2,4.5,5.2,MINT)
arrow(s,2.55,4.47,2.55,3.48,MINT)
text(s,.75,6.3,11.8,.4,'Hypothesis: thinner walls may reduce force while increasing compression.',20,MINT,True)
note(s,'The next simulation can improve, worsen or invalidate the hypothesis. Every measured outcome remains in the history.',True)


s=slide('The user sets scope and resource boundaries','Iteration / User control and supervision',0)
data=[['Objective + constraints','Define the goal and comparison criteria'],['Design scope','Topology, size, cells, wall definition and phase'],['Material','Approved constitutive law is protected'],['Mesh policy','Samples per cell or target grid spacing'],['Nodes + triangles','Actual sampled counts checked against caps'],['Simulation attempts','Stop new submissions at the approved count'],['Optional budgets','Positive time, output or disk budgets where set']]
table(s,.77,1.93,11.78,['User choice','How the system uses it'],data,[3.47,8.31],.47,16)
text(s,.92,5.98,11.5,.42,'Preview counts → full mesh audit → admission checks → submit',23,TEAL,True)
note(s,'Pause / resume / cancel. Submitted failures count; standalone mesh audits are recorded separately. Loading/numerical changes are warnings.')


s=slide('Protect a delicate instrument during transport','User story / The engineering need',0)
quote=text(s,.7,1.93,5.45,1.45,'“I need a lightweight insert\nthat cushions a drop without\ncompressing too far.”',23,TEAL,True,font='Georgia')
quote.name='opening-user-need'
text(s,.7,3.57,5.3,.45,'Why lower the force peak?',21,INK,True)
text(s,.7,4.16,5.45,1.1,'A stiff insert can stop motion abruptly.\nA compliant lattice can spread the impact\nover more time and deformation.',19,INK)
text(s,.7,5.62,5.45,.7,'Design target: lower peak contact force\nin the prescribed PLA impact test.',18,TEAL,True)
pic=image(s,ASSETS/'protective_insert_story.gif',6.42,1.9,6.25,4.32)
pic.name='opening-compression-illustration'
text(s,6.64,6.22,5.8,.3,'Concept illustration · deformation exaggerated',11,MUTED)
brief=text(s,.7,6.73,12,.3,'Chosen design limits: 50 × 50 × 50 mm envelope   ·   compression ≤ 2.5 mm   ·   mass ≤ 50 g',12,MUTED)
brief.name='opening-design-limits'


s=slide('Experiment 1 · Reduce impact force','Experiment 1 / Definition and fixed conditions',22,True)
text(s,.75,1.97,11.8,.85,'Minimise peak contact force',37,WHITE,True,font='Georgia')
metric(s,.78,3.28,3.7,'≤ 2.5 mm','Maximum compression',True)
metric(s,4.9,3.28,3.5,'≤ 50 g','Specimen mass',True)
metric(s,8.85,3.28,3.75,'50 mm','Each outer dimension',True)
text(s,.8,5.12,11.6,.6,'Vary topology, cell counts, wall thickness and phase offsets.',24,MINT,True)
text(s,.8,5.98,11.6,.56,'Fixed: PLA · 1 kg impactor · 100 mm equivalent drop · 6 ms · 11 samples/cell · 16 threads',16,'D2E0E4')
note(s,'Recorded study: 10 completed simulations out of 13 allowed; subsequent preparation failures and a decision-budget pause.',True)


s=slide('All ten completed simulations','Experiment 1 / All measured results',23)
data=[]
for r in rows:
    q=r['request']['specimen'];m=r['metrics']
    data.append([r['iteration'],q['topology'].title(),' × '.join(map(str,q['cells_per_axis'])),f"{q['shell_wall_thickness_mm']:.3f}",f"{m['peak_contact_force_n']:,.2f}",f"{m['maximum_compression_mm']:.4f}",f"{m['specimen_mass_kg']*1000:.3f}"])
table(s,.68,1.89,12.0,['Run','Topology','Cells','Wall mm','Force N','Travel mm','Mass g'],data,[.6,1.9,2.0,1.3,2.05,2.05,2.1],.382,14,highlight=9)
text(s,.8,6.3,11.6,.38,'All ten meet the design limits. Run 9 has the lowest measured force.',20,TEAL,True)
note(s,'Runs 8 / 9 / 10 use phase [0,0,0] / [1,1,1] / [0.5,0.5,0.5] rad; Runs 1–7 use [0.2,0.4,1.0].')


s=slide('One hypothesis, one changed wall thickness','Experiment 1 / Recorded decision: Run 4 → Run 5',24)
panel(s,.75,1.95,3.95,2.15,'RUN 4 · measured','1.2 mm walls\n1,802.78 N peak force\n1.0501 mm compression')
panel(s,8.63,1.95,3.95,2.15,'RUN 5 · measured','0.6 mm walls\n862.34 N peak force\n1.8296 mm compression',PURPLE)
text(s,4.95,2.4,3.4,1.0,'Thinner wall\nMore compliance',25,TEAL,True,align=PP_ALIGN.CENTER)
arrow(s,4.74,3.6,8.5,3.6)
for j,t in enumerate(['Write notebook','Preview counts','Validate mesh','Propose experiment']):
    tag(s,.8+j*3.08,4.7,2.85,t.upper())
text(s,.85,5.55,11.6,.65,'Force fell by 52.2%; compression increased within the 2.5 mm limit.',25,TEAL,True)
note(s,'The model estimated about 14 g; the measured model mass was 8.81 g. That measurement becomes next-step evidence.')


s=slide('Run 9 · The best tested feasible candidate','Experiment 1 / Best tested feasible candidate',25,True)
image(s,ASSETS/'specimen_9.png',.55,1.7,4.9,4.9)
text(s,5.85,1.98,6.65,.7,'Primitive · 2 × 2 × 2 cells',28,WHITE,True,font='Georgia')
text(s,5.85,2.81,6.65,.5,'0.6 mm walls · phase [1, 1, 1] rad',21,'BFD5DC')
metric(s,5.85,3.65,3.4,'83.99%','Lower peak contact force',True)
metric(s,9.45,3.65,3.1,'80.52%','Lower estimated mass',True)
text(s,5.88,5.35,6.55,.89,'850.02 N   ·   1.8610 mm   ·   8.810 g\n3,936 nodes   /   7,264 shell triangles',20,WHITE)
note(s,'Comparison with the starting design includes changes in topology, wall thickness, cell count and mass.',True)


s=slide('The search improves, explores and revisits','Experiment 1 / Search trajectory and trade-off',26)
image(s,ASSETS/'search_force.png',.72,1.87,7.45,3.5)
image(s,ASSETS/'tradeoff.png',8.24,1.87,4.4,3.5)
text(s,.85,5.74,11.7,.64,'Thin two-cell Primitive designs lower force by using more compression travel.',24,TEAL,True)
note(s,'The topology colours are Gyroid / teal, Diamond / gold and Primitive / purple. Run numbers identify every tested design.')


s=slide('Measured histories and computational cost','Experiment 1 / Histories, checks and runtime',27)
image(s,ASSETS/'force_history.png',.7,1.89,7.1,3.47)
metric(s,8.45,1.99,4.0,'84.64 min','Full recorded study')
text(s,8.48,3.52,4.05,1.35,'Baseline peak: 0.726 ms\nRun 9 peak: 1.985 ms\nEngine total: 76.55 min',18)
text(s,.85,5.62,11.5,.5,'All ten completed runs pass the available internal consistency checks.',23,TEAL,True)
text(s,.85,6.18,11.5,.37,'Largest errors: energy balance 0.0525% · artificial/internal energy 0.00350% · force–acceleration 0.1699%',15)
note(s,'16 configured threads per run. Baseline engine: 18.30 min; Run 9: 1.94 min. Final study state: paused after ten cases.')


s=slide('Limits: physical failure and AI judgement','Limitations / What needs further evidence',0)
card(s,.77,1.96,5.83,4.43,'Physical failure is not yet assessed','No calibrated damage, crack-growth\nor fracture model is included.\n\nReal printed PLA can crack, delaminate\nor break while the model continues.\n\nPhysical failure tests, printed-property\ncalibration and mesh convergence\nstill need validation.',RED,size=19)
card(s,6.84,1.96,5.73,4.43,'General-purpose language model','Can hallucinate values, misread\nmechanics or choose weak tests.\n\nSpecialist mechanical fine-tuning\nhas not been performed.\n\nObserved: inaccurate mass estimate,\nrun-count confusion and exhausted\ndecision actions.',PURPLE,size=19)
note(s,'A completed run and favourable force/deformation results do not establish fracture resistance or physical survival.')


s=slide('Stronger reasoning and damage-aware physics','Future work / Models and mechanical knowledge',0)
for j,(t,b,c) in enumerate([('Better LLM decisions','Evaluate larger models\non matched tasks and budgets.\n\nMeasure experiment choice,\nerror recovery and interpretation.',TEAL),('Mechanical knowledge','Retrieve checked material data,\nequations and printing guidance.\n\nConnect failure criteria and\nearlier experimental evidence.',PURPLE),('Damage-aware simulation','Add damage initiation,\nevolution and fracture.\n\nCalibrate with lab data and\nreturn failure evidence to the agent.',GOLD)]):card(s,.76+j*4.08,2.05,3.83,3.88,t,b,c,size=19)
note(s,'Evaluate the model, retrieved knowledge and physics tools together using measured tasks and controlled budgets.')


s=slide('Print the selected designs and test them in the lab','Future work / Physical experiments',0)
for j,(t,b) in enumerate([('Select + print','Baseline and agent designs\nPLA on the laboratory H2S'),('Test specimens','Compression and impact\nMatched supports and loading'),('Compare + calibrate','Curves, travel and rebound\nDamage and permanent change')]):
    x=.76+j*4.08
    box(s,x,2.13,3.82,1.55,t,b,accent=j==2)
    if j<2:arrow(s,x+3.86,2.9,x+4.03,2.9)
card(s,.79,4.17,5.71,1.97,'Record manufacturing conditions','Nozzle, filament, orientation and supports.\nMeasured walls, size and mass; repeated prints.',TEAL,size=18)
card(s,6.74,4.17,5.81,1.97,'Record physical response and failure','Force–time / displacement, compression and rebound.\nCracks, broken walls and permanent deformation.',PURPLE,size=18)
note(s,'Goal: test whether the agent-selected improvements also appear in real printed specimens, then calibrate the model.')


s=slide('An agent, a toolset, a record of evidence','Conclusions / Questions and discussion',30,True)
text(s,.8,1.97,11.7,1.47,'AI decisions connected to\nreal computational experiments.',38,WHITE,True,font='Georgia')
for x,v,l in [(.82,'10','Completed simulations'),(4.94,'83.99%','Lower peak force'),(9.0,'25','Current study actions')]:metric(s,x,3.84,3.55,v,l,True)
text(s,.85,5.7,11.5,.57,'Next: stronger knowledge support and matched laboratory validation.',22,MINT,True)
text(s,.85,6.34,11.5,.4,'Thank you · Questions and discussion',18,'D3E2E6')

assert len(prs.slides)==SLIDE_COUNT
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
(OUT/'slide_manifest.json').write_text(json.dumps({'slides':layout,'data_source':'web/guides/experiment-1/snapshot.json','completed_runs':10,'slide_count':SLIDE_COUNT,'outline_source':'DDP_Project_Presentation_EDITABLE.md','canva_design_pass':'DAHZMfi9FvU','opening_motion':'Illustrative compression GIF on slide 24 plus subtle PowerPoint fades; static PDF fallback','palette':{'navy':NAVY,'teal':TEAL,'mint':MINT,'paper':PAPER,'primitive':PURPLE,'diamond':GOLD}},indent=2),encoding='utf-8')
print(json.dumps({'powerpoint':str(dest),'slides':SLIDE_COUNT,'bytes':dest.stat().st_size,'assets':len(list(ASSETS.glob('*')))},indent=2))
