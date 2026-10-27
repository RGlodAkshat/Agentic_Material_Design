import {mountStudyEvidence,disposeInlineCharts} from './agent-research-ui.js';
import {studyJournal, exportStudyJournal} from './agent-study-journal.js?v=experiment-tools-v3';
/* Real campaign cards remain live after a model response ends and after reload. */
export function initStudies({api,post,state,feedback,esc,num,elapsed}) {
  const $=id=>document.getElementById(id),cache=new Map(),busy=new Set();
  let caps={...state.bootstrap.chat_execution_defaults.budgets},polling=false;
  // Permissions deliberately start in review mode on every page load.
  const permission=()=>({policy:$('chat-mode').value==='chat'?$('execution-policy').value:'review',budgets:{...caps}});
  function settings(){
    const readOnly=$('chat-mode').value!=='chat';$('execution-policy').disabled=readOnly;
    $('execution-limits').textContent=`Limits: ${caps.max_cases} runs · ${num(caps.max_nodes)} nodes`;
    $('composer-note').textContent=readOnly?'This mode reads evidence; it does not launch simulations.':permission().policy==='run'?`Run commands can start one study: up to ${caps.max_cases} cases, ${num(caps.max_nodes)} nodes and ${num(caps.max_triangles)} triangles per case. Ctrl+Enter to send.`:'Review and start studies directly in chat. Ctrl+Enter to send.';
  }
  $('chat-mode').addEventListener('change',settings);document.addEventListener('agent-mode-updated',settings);$('execution-policy').onchange=settings;
  $('execution-limits').onclick=()=>{for(const [key,value] of Object.entries(caps)){const input=$('exec-'+key);if(input)input.value=value};$('execution-dialog').showModal()};
  $('execution-form').onsubmit=event=>{event.preventDefault();const next={...caps};for(const key of Object.keys(caps)){const input=$('exec-'+key);if(input)next[key]=Number(input.value)};caps=next;$('execution-dialog').close();settings()};settings();
  const nodes=()=>[...document.querySelectorAll('[data-study-id]')];
  const active=c=>['running','waiting','pausing','cancelling'].includes(c.status);
  const terminal=c=>!active(c)&&!['draft','paused','interrupted'].includes(c.status);
  const human=value=>String(value||'').replaceAll('_',' ');
  const metricLabel=value=>state.bootstrap.optimisation_capabilities.metrics[value]?.label||human(value);
  const metricUnit=value=>state.bootstrap.optimisation_capabilities.metrics[value]?.unit||'';
  const designLabel=path=>state.bootstrap.optimisation_capabilities.design_labels?.[path]||({'specimen.shell_wall_thickness_mm':'Wall thickness (mm)','specimen.relative_density':'Relative density','specimen.topology':'Topology','specimen.cells_per_axis':'Cells X/Y/Z','material.id':'Material'})[path]||path;
  function actions(c){
    if(c.status==='draft')return '<button type="button" class="agent-button" data-study-action="preview">Check workload</button><button type="button" class="agent-primary" data-study-action="approve" '+(!c.preview_ready||c.cases.some(k=>k.preflight?.limit_violations?.length)?'disabled':'')+'>Approve & start</button>';
    if(['running','waiting'].includes(c.status))return '<button type="button" class="agent-button" data-study-action="pause">Pause after case</button>';
    if(['paused','interrupted'].includes(c.status))return '<button type="button" class="agent-button" data-study-action="resume">Resume queue</button>';
    return '';
  }
  function paint(node,c,snapshot=null){
    const box=$('chat-messages'),bottom=box.scrollHeight-box.clientHeight-box.scrollTop<100;
    const focus=document.activeElement;let restoreFocus=null;
    if(node.contains(focus)){if(focus.dataset.studyAction)restoreFocus='[data-study-action="'+focus.dataset.studyAction+'"]';else if(focus.hasAttribute('data-study-logs'))restoreFocus='[data-study-logs]';else if(focus.matches('.study-log-run'))restoreFocus='.study-log-run';else if(focus.matches('summary'))restoreFocus='[data-section="'+focus.parentElement.dataset.section+'"] summary'}
    const open=new Set([...node.querySelectorAll('details[open]')].map(d=>d.dataset.section));
    const logsPosition=node.querySelector('.study-terminal')?.scrollTop||0,logBottom=node.querySelector('.study-terminal');
    const follow=!logBottom||logBottom.scrollHeight-logBottom.scrollTop-logBottom.clientHeight<45;
    const spec=c.optimisation,search=c.search,b=c.budgets,finished=c.cases.filter(k=>['completed','prepared','failed','cancelled','timed_out','rejected_limits','skipped_budget'].includes(k.status)).length;
    const maximum=spec||c.mode==='agent'?b.max_cases:c.cases.length;
    if(finished>(node._finishedCount||0))open.add('results');node._finishedCount=finished;
    const metric=spec?.objectives[0]?.metric||'peak_contact_force_n';
    const limits=[`${b.max_cases} simulations maximum`,`${num(b.max_nodes)} nodes`,`${num(b.max_triangles)} triangles`,...(b.per_case_seconds?[`${elapsed(b.per_case_seconds)} per case`]:[]),...(b.total_seconds?[`${elapsed(b.total_seconds)} total active time`]:[]),...(b.max_animation_frames?[`${num(b.max_animation_frames)} frames per case`]:[]),...(b.max_disk_mb?[`${num(b.max_disk_mb)} MiB study disk cap`]:[]),...(b.min_free_disk_mb?[`${num(b.min_free_disk_mb)} MiB free reserve`]:[])].join(' / ');
    let searchText=c.mode==='agent'?`<div class="study-search"><strong>Agent-led investigation</strong><p>${esc(c.objective)}</p><p>The agent chooses every experiment. Hard checks: resource budgets and fixed material. Numerical/loading departures are shown as warnings.</p>${c.search?.best_run_id?`<p>Agent-selected result: <a href="/results?run=${encodeURIComponent(c.search.best_run_id)}" target="_blank" rel="noopener">${esc(c.search.best_run_id)}</a></p>`:''}${c.notebook?`<details data-section="notebook"><summary>Research notebook</summary><pre>${esc(c.notebook)}</pre></details>`:''}</div>`:'';const bestCase=c.cases.find(k=>k.index===search?.best_index);
    const bestValue=bestCase?.result?.metrics?.[metric];
    if(spec){const objective=spec.objectives.map(o=>`${o.goal==='min'?'Minimise':'Maximise'} ${metricLabel(o.metric)}`).join('; '),single=spec.objectives.length===1&&spec.objectives[0].weight===1&&spec.objectives[0].scale===1;
      const target=spec.target_score==null?'No target set; stop at limits, patience or exhausted grid.':single?`Target: ${metricLabel(spec.objectives[0].metric)} ${spec.objectives[0].goal==='min'?'≤':'≥'} ${num(spec.target_score*(spec.objectives[0].goal==='min'?1:-1))} ${metricUnit(spec.objectives[0].metric)}`:`Target weighted score ≤ ${num(spec.target_score)}`;
      searchText=`<div class="study-search"><strong>${esc(objective)}</strong><p>${esc(target)}</p><p>${spec.variables.map(v=>esc(designLabel(v.path))+': '+esc(JSON.stringify(v.values))).join('<br>')}</p><p>${spec.constraints.length?spec.constraints.map(k=>esc(`${metricLabel(k.metric)} ${k.op} ${k.value} ${metricUnit(k.metric)}`)).join('; '):'No numerical response constraint specified.'} · Quality: ${spec.quality_policy==='allow_incomplete'?'Exploratory, incomplete checks allowed':'Passed numerical checks required'}</p><p>${search?.best_run_id?`Best feasible tested result: <a href="/results?run=${encodeURIComponent(search.best_run_id)}" target="_blank" rel="noopener">${esc(search.best_run_id)} ↗</a> · ${num(search.feasible_count)} eligible${typeof bestValue==='number'?`<br>${esc(metricLabel(metric))}: <strong>${num(bestValue)} ${esc(metricUnit(metric))}</strong>${bestCase?.evaluation?.provisional?' (provisional)':''}`:''}`:'No eligible measured candidate yet.'}</p></div>`;
    }
    const percentage=snapshot?.percent,progress=typeof percentage==='number'?Math.min(100,Math.max(0,percentage)):null;
    const native=snapshot?`<div class="study-native"><strong>${esc(snapshot.message)}</strong><span>${progress==null?'Working':num(progress)+'%'}</span>${progress==null?'<progress aria-label="Native stage activity"></progress>':`<progress value="${progress}" max="100" aria-label="Native stage progress"></progress>`}<p>Stage: ${esc(human(snapshot.phase))} · elapsed ${elapsed(snapshot.stage_elapsed_s)}${snapshot.eta_s==null?' · ETA not available':` · engine ETA ≈ ${elapsed(snapshot.eta_s)}`}</p><p class="study-note">Solver percent is physical time advanced, not total wall-clock completion. ETA excludes conversion and reporting.</p><div class="study-steps">${['Inputs & mesh','Native solver','Convert outputs','Report & checks'].map((label,i)=>`<span class="${snapshot.status==='completed'||i===0&&['solving','converting','reporting'].includes(snapshot.status)?'done':''}">${i+1}. ${label}</span>`).join('')}</div></div>`:active(c)?`<div class="study-native"><progress aria-label="Waiting for simulation worker"></progress><p>${c.phase==='reviewing'?'Agent reviewing simulation '+(c.review_case_index+1)+' before choosing the next approved input.':'Waiting for the shared worker or checking the next mesh...'}</p></div>`:'';
    const sourceRun=(node.dataset.logManual==='true'?node.dataset.logRun:null)||c.active_run_id||[...c.cases].reverse().find(k=>k.run_id)?.run_id||'';
    node.dataset.logRun=sourceRun;
    const warnings=c.cases.flatMap(k=>(k.preflight?.limit_violations||[]).map(w=>k.name+': '+w));
    disposeInlineCharts(node);
    node.innerHTML=`<header><div><p class="study-eyebrow">${c.mode==='agent'?'AGENT-LED STUDY':spec?'ITERATIVE STUDY':'SIMULATION STUDY'} · ${esc(c.id)}</p><h3>${esc(c.title)}</h3></div><span class="study-status ${active(c)?'is-active':''}">${esc(human(c.status))}</span></header><div class="study-body"><div class="study-count"><strong>${finished} / ${maximum} ${spec?'evaluations':'cases'} finished</strong><span>${elapsed(c.elapsed_seconds)} active</span></div><progress value="${finished}" max="${maximum}" aria-label="Finished simulation cases"></progress><p class="study-reason">${esc(c.reason)}</p>${searchText}${native}${warnings.length?`<p class="study-error">${warnings.map(esc).join('<br>')}</p>`:''}<p class="study-note">${esc(limits)}</p><div class="study-controls">${actions(c)}${!terminal(c)?'<button type="button" class="agent-button agent-danger" data-study-action="cancel">Cancel study</button>':''}<button type="button" class="agent-button" data-study-logs>${open.has('logs')?'Hide terminal':'Show terminal'}</button></div><div class="study-exports"><button type="button" class="agent-button" data-journal-export="markdown">Download journal (Markdown)</button><button type="button" class="agent-button" data-journal-export="json">Download full evidence (JSON)</button></div><p class="study-local-error" role="status" hidden></p><details data-section="logs" class="study-log-details"><summary>Native logs & activity</summary><label>Recorded run<select class="study-log-run" aria-label="Terminal run"><option value="">No run submitted yet</option>${c.cases.filter(k=>k.run_id).map(k=>`<option value="${esc(k.run_id)}" ${k.run_id===sourceRun?'selected':''}>${k.index+1}. ${esc(k.name)} · ${esc(k.run_id)}</option>`).join('')}</select></label><pre class="study-terminal" tabindex="0" aria-label="Live native terminal"></pre><p class="study-note">Actual recorded log tails; refresh automatically while running. Existing output stays available after cancellation.</p></details>${studyJournal(c,{esc,num,elapsed})}<details data-section="inputs"><summary>Inputs, target & execution limits</summary><p>${esc(limits)}</p><p>${esc(c.preview_scope||'All submitted cases are checked against mesh and output limits before admission.')}</p><pre>${esc(JSON.stringify({budgets:b,agent_study:c.agent_study,optimisation:spec,cases:c.cases.map(k=>({name:k.name,resolved:k.resolved,request:k.request}))},null,2))}</pre></details><details data-section="activity"><summary>Study activity</summary><ol>${(c.events||[]).map(e=>`<li>${esc(new Date(e.time).toLocaleTimeString())} · ${esc(e.message)}</li>`).join('')||'<li>Draft created; no worker has started.</li>'}</ol></details>${terminal(c)?'<p class="study-note">Execution finished. Review numerical checks before interpreting the material response.</p>':''}</div>`;
    mountStudyEvidence(node,c);
    for(const d of node.querySelectorAll('details'))d.open=open.has(d.dataset.section);
    node.querySelector('[data-study-logs]').onclick=()=>{const d=node.querySelector('[data-section="logs"]');d.open=!d.open;node.querySelector('[data-study-logs]').textContent=d.open?'Hide terminal':'Show terminal';if(d.open)loadLogs(node,c)};
    node.querySelector('[data-section="logs"]').ontoggle=()=>{if(node.querySelector('[data-section="logs"]').open)loadLogs(node,c)};
    node.querySelector('.study-log-run').onchange=event=>{node.dataset.logRun=event.target.value;node.dataset.logManual=String(Boolean(event.target.value));loadLogs(node,c)};
    for(const button of node.querySelectorAll('[data-study-action]')){button.disabled=button.disabled||busy.has(c.id);button.onclick=()=>control(node,c,button.dataset.studyAction)}
    for(const button of node.querySelectorAll('[data-journal-export]'))button.onclick=()=>exportStudyJournal(c.id,button.dataset.journalExport,api).catch(error=>feedback(error.message,true));
    for(const button of node.querySelectorAll('[data-trial-logs]'))button.onclick=()=>{node.dataset.logRun=button.dataset.trialLogs;node.dataset.logManual='true';node.querySelector('.study-log-run').value=button.dataset.trialLogs;const details=node.querySelector('[data-section="logs"]');details.open=true;node.querySelector('[data-study-logs]').textContent='Hide terminal';loadLogs(node,c);details.scrollIntoView({block:'nearest',behavior:matchMedia('(prefers-reduced-motion: reduce)').matches?'auto':'smooth'})};
    const terminalNode=node.querySelector('.study-terminal');terminalNode.textContent=node._logText||'No native log output yet. Study events appear under Study activity.';
    terminalNode.scrollTop=follow?terminalNode.scrollHeight:logsPosition;
    if(restoreFocus)node.querySelector(restoreFocus)?.focus({preventScroll:true});
    if(bottom)box.scrollTop=box.scrollHeight;
  }
  async function loadLogs(node,c){
    const key=node.dataset.logRun;if(!key||!node.isConnected)return;
    try{const s=await api('/api/runs/'+encodeURIComponent(key)+'/progress');if(node.dataset.logRun!==key)return;
      node._logText=(s.logs||[]).map(log=>`===== ${log.name} =====\n${log.text}`).join('\n\n')||'No native output yet.';
      const output=node.querySelector('.study-terminal');if(output){const follow=output.scrollHeight-output.scrollTop-output.clientHeight<45;output.textContent=node._logText;if(follow)output.scrollTop=output.scrollHeight}
    }catch(error){const output=node.querySelector('.study-terminal');if(output)output.textContent='Log connection: '+error.message}
  }
  async function refresh(id){
    const c=await api('/api/agent/campaigns/'+encodeURIComponent(id));let snapshot=null;
    if(c.active_run_id)try{snapshot=await api('/api/runs/'+encodeURIComponent(c.active_run_id)+'/progress')}catch{/* next refresh retries */}
    const prior=cache.get(id)?.c;
    if(c.cases.some(k=>k.run_id&&['completed','failed','cancelled','timed_out','prepared'].includes(k.status)&&!prior?.cases.some(old=>old.run_id===k.run_id&&old.status===k.status)))document.dispatchEvent(new Event('agent-study-run-saved'));
    cache.set(id,{c,snapshot});
    for(const node of nodes().filter(n=>n.dataset.studyId===id)){paint(node,c,snapshot);if(node.querySelector('[data-section="logs"]').open)await loadLogs(node,c)}
  }
  async function control(node,c,action){
    if(busy.has(c.id))return;busy.add(c.id);for(const b of node.querySelectorAll('[data-study-action]'))b.disabled=true;
    try{await post('/api/agent/campaigns/'+c.id+'/'+action,action==='approve'?{revision:c.revision}:{});await refresh(c.id);feedback(action==='approve'?'Study started. Follow its solver progress here.':action==='cancel'?'Stopping this study and its native worker…':action==='preview'?'Workload checked. Review the inputs and mesh counts before starting.':'Study queue updated.')}
    catch(error){node.querySelector('.study-local-error').hidden=false;node.querySelector('.study-local-error').textContent=error.message;feedback(error.message,true)}
    finally{busy.delete(c.id);const saved=cache.get(c.id);if(saved){const message=node.querySelector('.study-local-error')?.textContent;paint(node,saved.c,saved.snapshot);if(message){node.querySelector('.study-local-error').hidden=false;node.querySelector('.study-local-error').textContent=message}}}
  }
  function mount(container,id){const node=document.createElement('section');node.className='chat-study';node.dataset.studyId=id;node.setAttribute('aria-label','Simulation study');container.append(node);const saved=cache.get(id);if(saved)paint(node,saved.c,saved.snapshot);else node.textContent='Loading simulation study…';refresh(id).catch(error=>{node.textContent='Could not load study: '+error.message});return node}
  async function poll(){if(polling||document.hidden)return;polling=true;try{const ids=[...new Set(nodes().map(n=>n.dataset.studyId))];await Promise.all(ids.map(async id=>{const saved=cache.get(id);if(!saved||active(saved.c)||['draft','paused','interrupted'].includes(saved.c.status))try{await refresh(id)}catch(error){for(const node of nodes().filter(n=>n.dataset.studyId===id)){let p=node.querySelector('.study-local-error');if(p){p.hidden=false;p.textContent='Connection interrupted. Retrying: '+error.message}}}}))}finally{polling=false}}
  setInterval(poll,1600);document.addEventListener('visibilitychange',()=>{if(!document.hidden)poll()});
  return {mount,permission,settings};
}
