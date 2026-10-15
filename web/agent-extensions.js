import {escapeText as esc, comparisonHTML, diagnosisHTML, warningsHTML, drawEvidencePlot, downloadArtifact, plotCSV} from './agent-evidence.js';
import {llmLabel} from './agent-models.js';
const $=id=>document.getElementById(id);
const numeric=value=>typeof value==='number'&&Number.isFinite(value)?new Intl.NumberFormat('en',{maximumSignificantDigits:6}).format(value):'Unavailable';
const human=value=>String(value||'').replaceAll('_',' ');
let context,currentResearch=null,analysis=null,optStep=1;
const json=value=>JSON.stringify(value,null,2);

export function showEvidence(artifact){
  $('agent-evidence-title').textContent=artifact.kind==='diagnosis'?'Run diagnosis':'Recorded comparison';
  const box=$('agent-evidence-content');box.innerHTML=artifact.kind==='diagnosis'?diagnosisHTML(artifact):comparisonHTML(artifact);
  const button=document.createElement('button');button.className='agent-button';button.textContent='Download evidence JSON';button.onclick=()=>downloadArtifact('recorded-evidence.json',json(artifact));box.append(button);
  $('agent-evidence-dialog').showModal();
}

export function renderSearchDetails(box,campaign,openChart){
  if(campaign.mode!=='optimisation')return;
  const spec=campaign.optimisation,search=campaign.search||{},host=document.createElement('section');host.className='agent-search-details';
  const objective=spec.objectives.map(item=>`${item.goal==='min'?'Minimise':'Maximise'} ${item.metric} · weight ${item.weight??1} / scale ${item.scale??1}`).join('<br>');
  const constraints=spec.constraints.map(item=>`${item.metric} ${item.op} ${item.value}`).join('; ')||'No mechanical constraints selected';
  host.innerHTML=`<p class="eyebrow">ADAPTIVE DESIGN SEARCH</p><h4>${search.best_index==null?'No eligible candidate yet':'Best feasible tested design: candidate '+(search.best_index+1)}</h4><p>${esc(search.scope||'Only measured results that satisfy the selected quality policy and constraints can be ranked.')}</p><div class="agent-budget-strip"><div><dt>Allowed combinations</dt><dd>${spec.pool_size}</dd></div><div><dt>Maximum evaluations</dt><dd>${campaign.budgets.max_cases}</dd></div><div><dt>Eligible evaluated cases</dt><dd>${search.feasible_count||0}</dd></div><div><dt>Best weighted score (lower is better)</dt><dd>${numeric(search.best_score)}</dd></div></div><p>${objective}</p><p>${esc(constraints)}</p><p class="agent-source-note">Quality policy: ${spec.quality_policy==='allow_incomplete'?'Exploratory ranking allows incomplete evidence; failed checks still exclude a case.':'Require recorded numerical checks to pass.'} Baseline counts are a preview. Each new design is checked against the approved compute limits before solving.</p><details data-keep="search-domain"><summary>Approved design values and stopping rules</summary><pre class="agent-json-view">${esc(json({variables:spec.variables,objectives:spec.objectives,constraints:spec.constraints,patience:spec.patience,min_improvement:spec.min_improvement,target_score:spec.target_score,algorithm:spec.algorithm}))}</pre></details><p class="agent-source-note">Pareto candidate numbers: ${(search.pareto_indices||[]).map(index=>index+1).join(', ')||'None yet'}. Literature research does not alter this approved search.</p>`;
  if(search.best_run_id){const link=document.createElement('a');link.className='agent-button';link.href='/results?run='+encodeURIComponent(search.best_run_id);link.target='_blank';link.rel='noopener';link.textContent='Open best measured run';host.append(link)}
  if(spec.objectives.length>1&&search.feasible_count){const button=document.createElement('button');button.className='agent-button';button.textContent='View objective trade-offs';button.onclick=()=>{const [first,second]=spec.objectives,eligible=campaign.cases.filter(item=>item.evaluation?.eligible),pareto=eligible.filter(item=>search.pareto_indices.includes(item.index)),series=[['Eligible measured designs',eligible],['Pareto measured designs',pareto]].map(([label,cases])=>({label,x:cases.map(item=>item.evaluation.metrics[first.metric]),y:cases.map(item=>item.evaluation.metrics[second.metric])}));openChart({kind:'comparison_plot',chart_type:'scatter',title:'Measured objective trade-offs',x_field:first.metric,x_unit:context.state.bootstrap.optimisation_capabilities.metrics[first.metric].unit,y_unit:context.state.bootstrap.optimisation_capabilities.metrics[second.metric].unit,series,warnings:[],scope:'Measured eligible designs only. Pareto labels use all approved objectives; this scatter projects the first two, without interpolating between designs.'})};host.append(button)}
  if(search.trajectory?.some(row=>Number.isFinite(row.score))){const button=document.createElement('button');button.className='agent-button';button.textContent='View objective progression';button.onclick=()=>openChart({kind:'comparison_plot',title:'Measured optimisation scores',x_field:'evaluation',x_unit:'index',y_unit:'weighted score',warnings:[],scope:'Scores come from eligible recorded measurements. Missing/rejected evaluations remain gaps; best-so-far is measured, not a prediction.',series:[{label:'Candidate score',x:search.trajectory.map(row=>row.iteration),y:search.trajectory.map(row=>row.score)},{label:'Best feasible score so far',x:search.trajectory.map(row=>row.iteration),y:search.trajectory.map(row=>row.best_score)}]});host.append(button)}
  box.querySelector('.agent-budget-strip').after(host);
  for(const [index,row] of [...box.querySelectorAll('.agent-case-table tbody tr')].entries()){
    const candidate=campaign.cases[index],evaluation=candidate.evaluation;
    const note=document.createElement('small');note.className='agent-evaluation-note';
    note.textContent=evaluation?(evaluation.eligible?`Eligible${evaluation.provisional?' · provisional':''} · score ${numeric(evaluation.score)}`:'Excluded: '+evaluation.reasons.join('; ')):(candidate.proposal_reason||'Baseline; evaluation awaits completed evidence');row.cells[3].append(note);
  }
}

function runChoices(){
  const operation=$('analysis-operation').value,maximum=operation==='diagnose'?1:operation==='plot'?4:8;
  const selected=new Set([...$('analysis-runs').querySelectorAll('input:checked')].slice(0,maximum).map(input=>input.value));
  const runs=context.state.workspace.runs.filter(run=>operation==='diagnose'||run.status==='completed');
  $('analysis-runs').innerHTML=runs.map(run=>`<label class="agent-file-choice"><input type="checkbox" value="${esc(run.id)}" ${selected.has(run.id)?'checked':''}><span>${esc(run.name)}<small>${esc(human(run.status))}</small></span></label>`).join('')||'<p class="agent-source-note">No eligible saved runs.</p>';
  $('analysis-plot-options').hidden=operation!=='plot';
  for(const input of $('analysis-runs').querySelectorAll('input'))input.onchange=()=>{const checked=[...$('analysis-runs').querySelectorAll('input:checked')];if(checked.length>(operation==='diagnose'?1:operation==='plot'?4:8)){input.checked=false;context.feedback('Select '+(operation==='diagnose'?'one run':operation==='plot'?'up to four runs':'up to eight runs')+'.',true);return}updateFields().catch(error=>context.feedback(error.message,true))};
}

async function updateFields(){
  if($('analysis-operation').value!=='plot')return;
  const ids=[...$('analysis-runs').querySelectorAll('input:checked')].map(input=>input.value);
  if(!ids.length)return;
  const data=await Promise.all(ids.map(id=>context.api('/api/agent/historyfields/'+id)));
  const common=data[0].fields.filter(field=>data.every(item=>item.fields.includes(field)));
  const x=$('analysis-x').value,y=[...$('analysis-y').selectedOptions].map(option=>option.value);
  $('analysis-x').innerHTML=common.map(field=>`<option value="${esc(field)}">${esc(field)}</option>`).join('');$('analysis-x').value=common.includes(x)?x:common[0];
  $('analysis-y').innerHTML=common.map(field=>`<option value="${esc(field)}" ${y.includes(field)||!y.length&&field==='contact_force_n'?'selected':''}>${esc(field)}</option>`).join('');
}

async function analyse(event){
  event.preventDefault();$('analysis-error').hidden=true;$('analyse-evidence').disabled=true;
  try{const ids=[...$('analysis-runs').querySelectorAll('input:checked')].map(input=>input.value),operation=$('analysis-operation').value;if(!ids.length)throw Error('Select at least one saved run.');
    analysis=await context.post('/api/agent/analysis',{operation,run_ids:ids,run_id:ids[0],x_field:$('analysis-x').value,y_fields:[...$('analysis-y').selectedOptions].map(option=>option.value)});
    const box=$('analysis-output');box.innerHTML=analysis.kind==='comparison_plot'?`<h3>${esc(analysis.title)}</h3>${warningsHTML(analysis.warnings)}<div class="chart agent-chart" id="analysis-chart"></div><p class="agent-source-note">${esc(analysis.scope)}</p>`:analysis.kind==='comparison'?comparisonHTML(analysis):diagnosisHTML(analysis);
    if(analysis.kind==='comparison_plot'){drawEvidencePlot($('analysis-chart'),analysis);const stats=document.createElement('details');stats.innerHTML='<summary>Full-history statistics and curve sources</summary><pre class="agent-json-view">'+esc(json(analysis.series.map(({run_id,label,statistics,recorded_rows,provenance})=>({run_id,label,statistics,recorded_rows,provenance}))))+'</pre>';box.append(stats)}
    const exportButton=document.createElement('button');exportButton.className='agent-button';exportButton.textContent='Download evidence JSON';exportButton.onclick=()=>downloadArtifact('analysis-evidence.json',json(analysis));box.append(exportButton);
    if(analysis.kind==='comparison_plot'){const csv=document.createElement('button');csv.className='agent-button';csv.textContent='Download displayed CSV';csv.onclick=()=>downloadArtifact('recorded-plot.csv',plotCSV(analysis),'text/csv');box.append(csv)}
  }catch(error){$('analysis-error').textContent=error.message;$('analysis-error').hidden=false}finally{$('analyse-evidence').disabled=false}
}

function researchList(){
  $('research-list').innerHTML=(context.state.bootstrap.research||[]).map(item=>`<button type="button" class="agent-campaign-row ${item.id===currentResearch?.id?'active':''}" data-research="${esc(item.id)}">${esc(item.query)}<small>${esc(item.status)} · ${item.source_count} sources</small></button>`).join('')||'<p class="agent-source-note">Your saved literature reports will appear here.</p>';
  for(const button of $('research-list').querySelectorAll('button'))button.onclick=()=>loadResearch(button.dataset.research).catch(error=>context.feedback(error.message,true));
}

async function loadResearch(id){
  currentResearch=await context.api('/api/agent/research/'+id);researchList();if(!$('agent-sources-dialog').open)$('agent-sources-dialog').showModal();
  const box=$('research-output'),report=currentResearch;box.replaceChildren();
  const title=document.createElement('h3');title.textContent=report.query;const state=document.createElement('p');state.className='agent-source-note';state.textContent=report.status==='ungrounded'?'No source metadata returned. Treat this response as ungrounded.':report.sources.length+' provider sources · '+report.search_queries.length+' search queries · grounding status: '+report.status+' (review original evidence)';
  if(report.llm)state.textContent=llmLabel(report.llm)+' | '+state.textContent;const body=document.createElement('div');body.className='agent-message-body';body.innerHTML=context.markdown(report.text);box.append(title,state,body);
  const sourceTitle=document.createElement('h4');sourceTitle.textContent='Grounding sources';box.append(sourceTitle);
  const sources=document.createElement('ol');for(const source of report.sources){const item=document.createElement('li'),link=document.createElement('a');if(!source.url.startsWith('https://'))continue;link.href=source.url;link.textContent='['+(source.index+1)+'] '+source.title;link.target='_blank';link.rel='noopener noreferrer';item.append(link);sources.append(item)}box.append(sources);
  if(report.search_suggestions_html){const frame=document.createElement('iframe');frame.title='Google Search suggestions';frame.setAttribute('sandbox','allow-popups allow-popups-to-escape-sandbox');frame.referrerPolicy='no-referrer';frame.srcdoc=report.search_suggestions_html;frame.className='agent-search-suggestions';box.append(frame)}
  const details=document.createElement('details');details.innerHTML='<summary>Queries and claim-support provenance</summary><pre class="agent-json-view">'+esc(json({query:report.query,search_queries:report.search_queries,supports:report.supports,scope:report.scope}))+'</pre>';box.append(details);
  const button=document.createElement('button');button.className='agent-button';button.textContent='Download research JSON';button.onclick=()=>downloadArtifact('research-sources.json',json(report));box.append(button);
}

function optPage(step){optStep=step;for(const section of document.querySelectorAll('[data-opt-step]'))section.hidden=Number(section.dataset.optStep)!==step;$('opt-step-label').textContent=step===1?'1 of 2 · Design scope and objective':'2 of 2 · Numerical policy, stopping and compute limits';$('opt-next').hidden=step===2;$('opt-save').hidden=step===1;$('opt-back').textContent=step===1?'Close':'← Design scope';$('optimisation-builder').scrollTop=0}

function objectiveOptions(){let kind='impact';try{kind=JSON.parse($('opt-baseline').value).test_type||'impact'}catch{}const selected=$('opt-metric').value;const metrics=context.state.bootstrap.optimisation_capabilities.metrics;
  $('opt-metric').innerHTML='<option value="">Choose an objective for this study</option>'+Object.entries(metrics).filter(([key,value])=>value.tests.includes(kind)).map(([key,value])=>`<option value="${esc(key)}">${esc(value.label)} (${esc(value.unit)})</option>`).join('');if(metrics[selected]?.tests.includes(kind))$('opt-metric').value=selected;
}

async function loadBaseline(value){
  let request;if(value.startsWith('run:'))request=(await context.api('/api/runs/'+value.slice(4))).request;else if(value.startsWith('import:'))request=(await context.api('/api/agent/imports/'+value.slice(7))).cases[0];else request=context.state.workspace.examples.find(item=>item.id===value.slice(8))?.request;
  if(!request)throw Error('No starting request available. Paste a complete baseline JSON.');$('opt-baseline').value=json(request);const specimen=request.specimen||{},path=specimen.relative_density!==undefined?'specimen.relative_density':'specimen.shell_wall_thickness_mm',seed=specimen.relative_density??specimen.shell_wall_thickness_mm??1.5535520045;
  const values=[Number((seed*.9).toPrecision(9)),seed,Number((seed*1.1).toPrecision(9))].map(value=>path.endsWith('relative_density')?Math.min(.99,value):value);
  $('opt-variables').value=json([{path,values:[...new Set(values)].sort((a,b)=>a-b)}]);objectiveOptions();
}

async function openOptimisation(clone=null){
  $('opt-error').hidden=true;const workspace=context.state.workspace,imports=context.state.imports.filter(item=>item.valid_count===item.case_count&&item.case_count&&!item.notes.length);
  $('opt-baseline-source').innerHTML=workspace.examples.map(item=>`<option value="example:${esc(item.id)}">Example · ${esc(item.name)}</option>`).join('')+workspace.runs.map(item=>`<option value="run:${esc(item.id)}">Saved run · ${esc(item.name)}</option>`).join('')+imports.map(item=>`<option value="import:${esc(item.id)}">First imported case · ${esc(item.filename)}</option>`).join('');
  $('opt-baseline-source').value='example:gyroid_quick_impact';await loadBaseline($('opt-baseline-source').value);
  $('opt-title').value=clone?clone.title+' copy':'My bounded design study';$('opt-metric').value='';$('opt-goal').value='min';$('opt-weight').value=1;$('opt-scale').value=1;$('opt-constraints').value='[]';$('opt-extra-objectives').value='[]';$('opt-quality').value='require_passed';$('opt-patience').value=4;$('opt-improvement').value=.001;$('opt-target').value='';
  const b=clone?.budgets||{...context.state.bootstrap.default_budgets,max_cases:3,per_case_seconds:300,total_seconds:900};
  for(const [id,key] of Object.entries({'opt-max-cases':'max_cases','opt-nodes':'max_nodes','opt-triangles':'max_triangles','opt-frames':'max_animation_frames'}))$(id).value=b[key];$('opt-per-case').value=b.per_case_seconds/60;$('opt-total').value=b.total_seconds/60;
  if(clone){const spec=clone.optimisation,first=spec.objectives[0];$('opt-baseline').value=json(spec.baseline);$('opt-variables').value=json(spec.variables);objectiveOptions();$('opt-metric').value=first.metric;$('opt-goal').value=first.goal;$('opt-weight').value=first.weight??1;$('opt-scale').value=first.scale??1;$('opt-extra-objectives').value=json(spec.objectives.slice(1));$('opt-constraints').value=json(spec.constraints);$('opt-quality').value=spec.quality_policy;$('opt-patience').value=spec.patience;$('opt-improvement').value=spec.min_improvement;$('opt-target').value=spec.target_score??''}
  context.tab('campaigns');optPage(1);$('optimisation-builder').showModal();
}

async function saveOptimisation(event){event.preventDefault();$('opt-save').disabled=true;$('opt-error').hidden=true;try{
  if(!$('opt-metric').value)throw Error('Choose the objective for this campaign.');
  const specification={baseline:JSON.parse($('opt-baseline').value),variables:JSON.parse($('opt-variables').value),objectives:[{metric:$('opt-metric').value,goal:$('opt-goal').value,weight:Number($('opt-weight').value),scale:Number($('opt-scale').value)},...JSON.parse($('opt-extra-objectives').value)],constraints:JSON.parse($('opt-constraints').value),quality_policy:$('opt-quality').value,patience:Number($('opt-patience').value),min_improvement:Number($('opt-improvement').value),target_score:$('opt-target').value===''?null:Number($('opt-target').value)};
  const budgets={max_cases:Number($('opt-max-cases').value),per_case_seconds:Math.round(Number($('opt-per-case').value)*60),total_seconds:Math.round(Number($('opt-total').value)*60),max_nodes:Number($('opt-nodes').value),max_triangles:Number($('opt-triangles').value),max_animation_frames:Number($('opt-frames').value)};
  const record=await context.post('/api/agent/optimisations',{title:$('opt-title').value,specification,budgets});$('optimisation-builder').close();await context.refreshMetadata();await context.selectCampaign(record.id);context.feedback('Optimisation draft saved. Review the permitted values, quality policy and limits, check the baseline workload, then approve. No simulation has started.');
  }catch(error){$('opt-error').textContent=error.message;$('opt-error').hidden=false}finally{$('opt-save').disabled=false}}

export function initExtensions(helpers){
  context=helpers;runChoices();researchList();
  $('analysis-form').onsubmit=analyse;$('analysis-operation').onchange=()=>{runChoices();updateFields().catch(error=>context.feedback(error.message,true))};
  $('new-optimisation').onclick=()=>openOptimisation().catch(error=>context.feedback(error.message,true));$('opt-baseline-source').onchange=()=>loadBaseline($('opt-baseline-source').value).catch(error=>context.feedback(error.message,true));$('opt-baseline').onchange=objectiveOptions;
  $('opt-next').onclick=()=>{for(const input of document.querySelector('[data-opt-step="1"]').querySelectorAll('[required]'))if(!input.reportValidity())return;optPage(2)};
  $('opt-back').onclick=()=>optStep===1?$('optimisation-builder').close():optPage(1);$('optimisation-form').onsubmit=saveOptimisation;
  $('opt-metric').onchange=()=>{$('opt-metric-note').textContent=$('opt-metric').value==='peak_contact_force_n'?'Minimising force alone can favour a weak specimen. Set deformation/work constraints appropriate to your application.':$('opt-metric').value.includes('work')?'Loading work includes recoverable contributions; it is not automatically irreversible absorption. Compare under fixed loading and calibrated properties.':'Specify scales and constraints in the displayed units. Rankings use measured quantities and your quality policy.'};
  window.addEventListener('resize',()=>{if(analysis?.kind==='comparison_plot'&&$('analysis-chart'))drawEvidencePlot($('analysis-chart'),analysis)});
  return {refresh(){runChoices();researchList()},openOptimisation,loadResearch};
}
