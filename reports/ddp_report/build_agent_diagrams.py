"""Publication diagrams of the implemented agent and a recorded tool sequence."""
import json
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch, Polygon
from matplotlib.font_manager import FontProperties
from matplotlib.textpath import TextPath


def build_agent_diagrams(here, study):
    here=Path(here)
    figdir=here/'figures'
    ink='#31515d';blue='#edf3f6';green='#e4f0eb';amber='#fbefd8';red='#f7e7e4'

    def canvas(width,height,xmax,ymax):
        fig,ax=plt.subplots(figsize=(width,height))
        fig.subplots_adjust(left=.015,right=.985,bottom=.025,top=.975)
        ax.set(xlim=(0,xmax),ylim=(0,ymax));ax.axis('off')
        return fig,ax

    def box(ax,x,y,w,h,text,color=blue,size=7.5):
        patch=FancyBboxPatch((x,y),w,h,boxstyle='round,pad=.08',linewidth=.8,edgecolor=ink,facecolor=color)
        ax.add_patch(patch)
        # Wrap by measured font width so diagram text stays inside its box.
        width_pt=(w-.22)/(ax.get_xlim()[1]-ax.get_xlim()[0])*ax.get_position().width*ax.figure.get_figwidth()*72
        font=FontProperties(size=size)
        wrapped=[]
        for line in text.splitlines():
            current=''
            for word in line.split():
                candidate=(current+' '+word).strip()
                if current and TextPath((0,0),candidate,prop=font).get_extents().width>width_pt:
                    wrapped.append(current);current=word
                else:current=candidate
            wrapped.append(current)
        height_pt=(h-.10)/(ax.get_ylim()[1]-ax.get_ylim()[0])*ax.get_position().height*ax.figure.get_figheight()*72
        fitted=min(size,height_pt/(len(wrapped)*1.3))
        assert fitted>=6.7,(text,fitted)
        ax.text(x+w/2,y+h/2,'\n'.join(wrapped),ha='center',va='center',fontsize=fitted,linespacing=1.3)

    def arrow(ax,a,b,label=None,offset=(0,0)):
        ax.add_patch(FancyArrowPatch(a,b,arrowstyle='-|>',mutation_scale=10,color=ink,lw=1))
        if label:
            ax.text((a[0]+b[0])/2+offset[0],(a[1]+b[1])/2+offset[1],label,
                    fontsize=6.8,ha='center',va='center',bbox={'facecolor':'white','edgecolor':'none','pad':1})

    def route(ax,points):
        for a,b in zip(points[:-2],points[1:-1]):
            ax.plot([a[0],b[0]],[a[1],b[1]],color=ink,lw=1)
        arrow(ax,points[-2],points[-1])

    def save(fig,name):
        fig.savefig(figdir/(name+'.pdf'),bbox_inches='tight')
        fig.savefig(figdir/(name+'.png'),dpi=240,bbox_inches='tight')
        plt.close(fig)

    fig,ax=canvas(7.2,5.5,12.7,10.7)
    box(ax,4.2,9.35,4.2,1.0,'Build decision context\nGoal + fixed inputs + run ledger\nCurrent result + notebook',green)
    box(ax,4.2,7.65,4.2,.95,'Qwen selects an action\nTool name + arguments + public note',green)
    arrow(ax,(6.3,9.25),(6.3,8.7))
    box(ax,.35,6.0,3.05,1.1,'Read / compare / plot\nSaved results, histories or guides\nReturn data to Qwen',size=7.1)
    box(ax,4.2,6.0,4.2,1.1,'propose_experiment\nComplete request + declared changes\nReason + expected outcome',amber)
    box(ax,9.25,6.0,3.0,1.1,'finish_study\nMeasured run ID + conclusion\nSave the final decision',size=7.1)
    route(ax,[(4.1,8.1),(1.9,8.1),(1.9,7.2)])
    arrow(ax,(6.3,7.55),(6.3,7.2))
    route(ax,[(8.5,8.1),(10.75,8.1),(10.75,7.2)])
    route(ax,[(.25,6.55),(.08,6.55),(.08,8.95),(4.1,8.95),(4.1,8.35)])
    ax.text(1.4,9.1,'tool result',fontsize=7,color=ink)
    # The launch gate validates the model's chosen candidate; it does not select one.
    diamond=Polygon([(6.3,5.4),(8.35,4.55),(6.3,3.7),(4.25,4.55)],closed=True,
                    facecolor=amber,edgecolor=ink,linewidth=.8)
    ax.add_patch(diamond)
    ax.text(6.3,4.55,'Request and mesh valid?\nMaterial, count and resource checks',ha='center',va='center',fontsize=7.2)
    arrow(ax,(6.3,5.9),(6.3,5.5))
    box(ax,.35,3.95,3.0,1.15,'Return an error\nSave failed validation\nQwen revises or stops',red,size=7.1)
    arrow(ax,(4.15,4.55),(3.45,4.55),'No',offset=(0,.25))
    route(ax,[(1.85,5.2),(1.85,5.65),(3.75,5.65),(3.75,7.8),(4.1,7.8)])
    box(ax,4.2,2.05,4.2,1.0,'Native solver + extraction\nOpenCourant on CPU\nSave histories, metrics and checks')
    arrow(ax,(6.3,3.6),(6.3,3.15),'Yes',offset=(.3,0))
    box(ax,4.2,.45,4.2,.95,'Qwen reviews the recorded result\nKeep / change / investigate / finish',green)
    arrow(ax,(6.3,1.95),(6.3,1.5))
    route(ax,[(8.5,.9),(12.55,.9),(12.55,9.0),(8.5,9.0),(8.5,8.35)])
    ax.text(10.7,1.15,'next decision',fontsize=7,color=ink)
    save(fig,'agent_decision_flow')

    # Only use transitions and action names present in the frozen campaign record.
    root=here.parents[1]
    campaign=json.loads((root/'web/guides/experiment-1/campaign-record.json').read_text())
    tools=[s['tool'] for s in campaign['agent_steps'] if s.get('iteration')==4 and s.get('status')=='completed' and s.get('tool')!='context']
    assert tools==['write_notebook','preview_configuration','validate_mesh','propose_experiment'],tools
    before,after=study['rows'][3],study['rows'][4]
    assert before['request']['specimen']['shell_wall_thickness_mm']==1.2
    assert after['request']['specimen']['shell_wall_thickness_mm']==.6
    b=before['metrics'];a=after['metrics']
    fig,ax=canvas(7.2,4.3,12.7,6.7)
    box(ax,.25,4.95,3.35,1.4,
        f"1  Measured Run 4\nPrimitive; 2 × 2 × 2 cells\nThickness 1.2 mm\nForce {b['peak_contact_force_n']:,.2f} N\nCompression {b['maximum_compression_mm']:.4f} mm",size=7.2)
    box(ax,4.65,4.95,3.35,1.4,'2  Qwen proposes a test\nReduce thickness to 0.6 mm\nExpect lower force, more travel\nKeep loading, material\nand sampling fixed',green,size=7.2)
    box(ax,9.05,4.95,3.35,1.4,'3  Recorded tool calls\nwrite_notebook\npreview_configuration\nvalidate_mesh\npropose_experiment',amber,size=7.0)
    arrow(ax,(3.7,5.65),(4.55,5.65));arrow(ax,(8.1,5.65),(8.95,5.65))
    box(ax,9.05,1.75,3.35,1.7,'4  Saved request for Run 5\nPrimitive; 2 × 2 × 2 cells\nThickness 0.6 mm\nSamples/cell 11\n3,944 nodes; 7,360 triangles',amber,size=7.1)
    box(ax,4.65,1.75,3.35,1.7,
        f"5  Actual solver result\nPeak force {a['peak_contact_force_n']:.2f} N\nCompression {a['maximum_compression_mm']:.4f} mm\nMass {a['specimen_mass_kg']*1000:.2f} g\nMass and travel limits satisfied",size=7.2)
    box(ax,.25,1.75,3.35,1.7,'6  Record and decide\nLower force was confirmed\nPredicted mass: about 14 g\nMeasured mass: 8.81 g\nUse measured data next',green,size=7.2)
    arrow(ax,(10.72,4.85),(10.72,3.55));arrow(ax,(8.95,2.6),(8.1,2.6));arrow(ax,(4.55,2.6),(3.7,2.6))
    # This is a specific executed sequence, not an invented call transcript.
    evidence={'transition':'Run 4 to Run 5','after_iteration':4,'recorded_completed_actions':tools,
              'before_run_id':before['run_id'],'after_run_id':after['run_id'],
              'actual_changes':after['decision']['changes'],'rationale':after['decision']['rationale'],
              'expected_outcome':after['decision']['expected_outcome'],'measured_before':b,'measured_after':a}
    (here/'data/agent_worked_example.json').write_text(json.dumps(evidence,indent=2),encoding='utf-8')
    save(fig,'agent_worked_example')


if __name__=='__main__':
    here=Path(__file__).resolve().parent
    study=json.loads((here.parents[1]/'web/guides/experiment-1/snapshot.json').read_text())
    build_agent_diagrams(here,study)
