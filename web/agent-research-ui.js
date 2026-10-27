import {mountInlineChart,disposeInlineCharts} from './agent-inline-charts.js';
import {diagnosisHTML,comparisonHTML} from './agent-evidence.js';

export {disposeInlineCharts};

export function researchSteps(c,index,esc){
  if(c.mode!=='agent')return '';
  const all=(c.agent_steps||[]).filter(s=>s.iteration===index+1&&s.tool!=='context');
  const steps=all.filter((s,i)=>s.status!=='running'||i===all.length-1);
  if(!steps.length)return '';
  return `<section class="journal-agent-actions"><h5>Agent investigation</h5>${steps.map(s=>`<div class="journal-agent-action"><p><strong>${esc(s.tool.replaceAll('_',' '))}</strong> <small>${esc(s.status||'error')}</small></p>${s.message?`<p>${esc(s.message)}</p>`:''}${s.error?`<p class="study-error">${esc(s.error)}${s.retry?' · Retrying the model; no substitute design selected.':''}</p>`:''}${s.result?.error?`<p class="study-error">${esc(s.result.error)}</p>`:''}${s.result?.artifact?`<div data-agent-evidence="${esc(s.result.artifact.id)}"></div>`:''}<details data-section="agent-action-${index}-${all.indexOf(s)}"><summary>Tool inputs and recorded output</summary><pre>${esc(JSON.stringify({arguments:s.arguments,result:s.result,model:s.model,performance:s.performance,time:s.time},null,2))}</pre></details></div>`).join('')}</section>`;
}

export function mountStudyEvidence(root,c){
  for(const step of c.agent_steps||[]){
    const artifact=step.status==='completed'&&step.result?.artifact;
    if(!artifact)continue;
    const parent=[...root.querySelectorAll('[data-agent-evidence]')].find(n=>n.dataset.agentEvidence===artifact.id);
    if(!parent)continue;
    if(['history_plot','comparison_plot'].includes(artifact.kind))mountInlineChart(parent,artifact,()=>window.open('/results?run='+encodeURIComponent(artifact.run_id||artifact.series?.[0]?.run_id),'_blank','noopener'));
    else if(artifact.kind==='comparison')parent.innerHTML=comparisonHTML(artifact);
    else if(artifact.kind==='diagnosis')parent.innerHTML=diagnosisHTML(artifact);
  }
}
