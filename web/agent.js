import {mountPrintingCard} from './printing.js';
import {initExtensions, renderSearchDetails, showEvidence} from './agent-extensions.js';
import {drawEvidencePlot, downloadArtifact, exportPlotSVG} from './agent-evidence.js';
import {initModelSettings, getModelSelection, llmLabel, selectedModelAvailable} from './agent-models.js';
import {initChatUI} from './agent-chat-ui.js';
import {initStudies} from './agent-studies.js?v=flexible-iterations-v1';
import {icon} from './agent-icons.js';
import {chartData, mountInlineChart, disposeInlineCharts} from './agent-inline-charts.js';
import {initFocusUI} from './agent-focus-ui.js';
import {initPromptQueue} from './agent-prompt-queue.js';
document.documentElement.dataset.agentUi='compact-chat-v1';
let extensionUI=null,chatUI=null,studiesUI=null,responseStream=null,promptQueueUI=null;
const $ = id => document.getElementById(id);
const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const num = value => typeof value === 'number' && Number.isFinite(value) ? new Intl.NumberFormat('en-IN',{maximumFractionDigits:3}).format(value) : 'Pending';
const human = value => String(value || '').replaceAll('_',' ');
const elapsed = value => value == null ? 'Not reported' : value < 60 ? `${Math.floor(value)} s` : `${Math.floor(value/60)} min ${Math.floor(value%60)} s`;
const state = {bootstrap:null, workspace:null, session:null, turn:null, chatEpoch:0, tab:'chat', campaigns:[], campaign:null, campaignEpoch:0, imports:[], attached:new Set(), busy:false, memory:null, memoryDirty:false, chart:null, draftSourceIds:[], refreshing:false};
async function api(path, options={}) {
  const response=await fetch(path,{...options,headers:{'Content-Type':'application/json',...options.headers},cache:'no-store'});
  const body=await response.json();
  if(!response.ok)throw Error(body.error?.message || `Local request failed (${response.status})`);
  return body;
}
const post=(path,body={})=>api(path,{method:'POST',body:JSON.stringify(body)});
function feedback(message,error=false){
  clearTimeout(feedback.timer);$('feedback-text').textContent=message;$('agent-feedback').hidden=!message;$('agent-feedback').classList.toggle('error',error);$('undo-chat').hidden=true;
  if(message&&!error)feedback.timer=setTimeout(()=>{if($('undo-chat').hidden)$('agent-feedback').hidden=true},6500);
}
function download(name,text,type='application/json'){const url=URL.createObjectURL(new Blob([text],{type})),a=document.createElement('a');a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)}
function inlineText(text){return esc(text).replace(/\[([^\]\n]+)\]\((https?:\/\/[^)\s]+)\)/g,'<a href="$2" target="_blank" rel="noopener noreferrer">$1</a>').replace(/`([^`\n]+)`/g,'<code>$1</code>').replace(/\*\*([^*\n]+)\*\*/g,'<strong>$1</strong>')}
function markdown(text){
  return String(text||'').split(/(```[\s\S]*?```)/g).map(part=>{
    if(part.startsWith('```'))return `<pre><code>${esc(part.replace(/^```[^\n]*\n?/,'').replace(/```$/,''))}</code></pre>`;
    const lines=part.split('\n'),html=[];let paragraph=[],list=null;
    const flush=()=>{if(paragraph.length){html.push('<p>'+paragraph.map(inlineText).join('<br>')+'</p>');paragraph=[]}if(list){html.push('</'+list+'>');list=null}};
    for(let index=0;index<lines.length;index++){
      const line=lines[index],heading=line.match(/^#{1,6}\s+(.+)$/),bullet=line.match(/^\s*(?:[-*]|\d+[.)])\s+(.+)$/);
      if(!line.trim()){flush();continue}
      if(line.includes('|')&&/^\s*\|?\s*:?-{3,}/.test(lines[index+1]||'')){
        flush();const cells=row=>row.trim().replace(/^\|/,'').replace(/\|$/,'').split('|').map(value=>inlineText(value.trim()));
        html.push('<div class="agent-table-scroll"><table><thead><tr>'+cells(line).map(value=>'<th>'+value+'</th>').join('')+'</tr></thead><tbody>');index++;
        while((lines[index+1]||'').includes('|'))html.push('<tr>'+cells(lines[++index]).map(value=>'<td>'+value+'</td>').join('')+'</tr>');
        html.push('</tbody></table></div>');continue;
      }
      if(heading){flush();html.push('<h3>'+inlineText(heading[1])+'</h3>')}
      else if(/^\s*(?:---+|\*\*\*+)\s*$/.test(line)){flush();html.push('<hr>')}
      else if(/^\s*>\s?/.test(line)){flush();html.push('<blockquote>'+inlineText(line.replace(/^\s*>\s?/,''))+'</blockquote>')}
      else if(bullet){if(paragraph.length){html.push('<p>'+paragraph.map(inlineText).join('<br>')+'</p>');paragraph=[]}const type=/^\s*\d/.test(line)?'ol':'ul';if(list!==type){if(list)html.push('</'+list+'>');html.push('<'+type+'>');list=type}html.push('<li>'+inlineText(bullet[1])+'</li>')}
      else{if(list){html.push('</'+list+'>');list=null}paragraph.push(line)}
    }
    flush();return html.join('');
  }).join('');
}
function tab(name){
  if(name==='research'){chatUI?.setMode('research');return}
  if(name==='chat'){if($('agent-tools-dialog').open)$('agent-tools-dialog').close();state.tab='chat';return}
  state.tab=name;for(const section of ['analysis','campaigns','knowledge'])$('agent-panel-'+section).hidden=section!==name;
  for(const button of document.querySelectorAll('[data-tool-section]'))button.setAttribute('aria-current',String(button.dataset.toolSection===name));
  if(!$('agent-tools-dialog').open)$('agent-tools-dialog').showModal();
  if(name==='knowledge'&&!state.memoryDirty)loadMemory().catch(error=>feedback(error.message,true));
  if(name==='campaigns')refreshCampaigns().catch(error=>feedback(error.message,true));
}
function setChatBusy(){
  const active=Boolean(state.turn)&&!state.turn.worker_stopped;
  const queued=active||Boolean(state.session?.queued_turns?.length),send=$('send-message');
  send.disabled=state.busy||state.importing||!state.bootstrap?.provider?.configured||!selectedModelAvailable()||!$('chat-message').value.trim();
  send.hidden=false;send.dataset.queued=String(queued);send.title=queued?'Add to prompt queue (Ctrl+Enter)':'Send message (Ctrl+Enter)';send.setAttribute('aria-label',queued?'Queue message':'Send message');
  if(send.queueIcon!==queued){send.innerHTML=icon(queued?'plus':'send');send.queueIcon=queued}
  $('new-session').disabled=state.busy||!state.bootstrap;promptQueueUI?.render();
  $('stop-response').hidden=!active;$('stop-response').disabled=state.turn?.status==='cancelling';$('stop-response').textContent=state.turn?.status==='cancelling'?'Stopping...':'Stop response';
}
function renderSessions(){chatUI?.renderSessions()}
document.addEventListener('agent-study-run-saved',()=>refreshMetadata().catch(error=>feedback('Saved-run list refresh: '+error.message,true)));
document.addEventListener('agent-model-updated',()=>{chatUI?.setMode($('chat-mode').value,{focus:false});setChatBusy()});
$('download-mechanics-guide').onclick=async()=>{try{const guide=await api('/api/agent/mechanics-guide');if(!guide.available)throw Error('Mechanical guide is missing from this checkout.');download('agent_mechanics.md',guide.text,'text/markdown')}catch(error){feedback(error.message,true)}};
function renderArtifacts(container,artifacts){if(!artifacts?.length)return;const holder=document.createElement('div');holder.className='agent-message-artifacts';for(const artifact of artifacts){if(artifact.kind==='history_plot'||artifact.kind==='comparison_plot')continue;if(artifact.kind==='campaign'){studiesUI?.mount(holder,artifact.campaign_id);continue}if(artifact.kind==='printing_export'){mountPrintingCard(holder,{runId:artifact.run_id,exportId:artifact.export_id});continue}const button=document.createElement('button');button.type='button';button.className='agent-button';if(artifact.kind==='comparison'||artifact.kind==='diagnosis'){button.textContent=artifact.kind==='comparison'?'View metrics comparison':'View diagnosis';button.onclick=()=>showEvidence(artifact)}else if(artifact.kind==='research'){button.textContent='View research sources';button.onclick=()=>{extensionUI?.loadResearch(artifact.research_id).catch(error=>feedback(error.message,true))}}else continue;holder.append(button)}if(holder.childElementCount)container.append(holder)}
function renderInlineCharts(container,artifacts){
  for(const artifact of artifacts||[]){
    if(!['history_plot','comparison_plot'].includes(artifact.kind))continue;
    if([...container.children].some(card=>card.dataset.chartId===artifact.id))continue;
    mountInlineChart(container,artifact,showChart);
  }
}
function renderMessages(){
  const box=$('chat-messages'),position=box.scrollTop,stick=box.scrollHeight-box.scrollTop-box.clientHeight<120;
  disposeInlineCharts(box);box.replaceChildren();const messages=state.session?.messages||[];$('conversation-title').textContent=state.session?.title||'New chat';
  if(!messages.length){
    box.innerHTML='<div class="agent-empty"><h3>What would you like to explore?</h3><p>Ask a question, study a saved run, or research materials.</p><div class="agent-prompt-options"><button type="button" class="agent-button" data-example="run">'+icon('file')+'Analyse a saved run</button><button type="button" class="agent-button" data-example="research">'+icon('book')+'Research materials</button><button type="button" class="agent-button" data-example="study">'+icon('flask')+'Plan a study</button></div></div>';
    for(const button of box.querySelectorAll('[data-example]'))button.onclick=()=>{
      const action=button.dataset.example;
      $('chat-message').value=action==='run'?'Read the selected run. Explain its measured response, numerical checks and any limitations.':action==='research'?'Find experimental studies of printed PLA gyroid compression. Cite the sources and explain which properties need calibration.':'Help me plan a study using my saved runs and attached configuration files. Ask me for the objective and constraints. Do not start simulations.';
      chatUI.setMode(action==='run'?'analysis':action==='research'?'research':'chat');chatUI.saveDraft();setChatBusy();
    };return;
  }
  for(const message of messages){
    const article=document.createElement('article');article.className='agent-message '+(message.role==='user'?'user':'assistant')+(message.status==='failed'?' failed':'');
    const heading=document.createElement('div');heading.className='message-heading';
    const label=document.createElement('p');label.className='agent-message-label';label.textContent=message.role==='user'?'You':message.status==='failed'?'Agent needs attention':message.llm?llmLabel(message.llm):'Gemini';heading.append(label);
    if(message.role!=='user'){const copy=document.createElement('button');copy.type='button';copy.className='agent-icon-button';copy.setAttribute('aria-label','Copy response');copy.innerHTML=icon('copy');copy.onclick=async()=>{try{await navigator.clipboard.writeText(message.text);feedback('Response copied.')}catch{feedback('Copy is unavailable. You can select and copy the response text.',true)}};heading.append(copy)}
    const body=document.createElement('div');body.className='agent-message-body';body.innerHTML=markdown(message.text);article.append(heading);
    const charts=document.createElement('div');charts.className='agent-inline-charts';renderInlineCharts(charts,message.artifacts);
    if(charts.childElementCount){
      const plotHeading=[...body.querySelectorAll('h3')].find(node=>/plot|chart|graph/i.test(node.textContent));
      const anchor=plotHeading||body.querySelector('p');
      if(anchor)anchor.after(charts);else body.prepend(charts);
    }
    article.append(body);renderUpdates(article,message.events);renderArtifacts(article,message.artifacts);box.append(article);
  }
  box.scrollTop=stick?box.scrollHeight:position;
}
function renderUpdates(container,events){
  const relevant=(events||[]).filter(e=>['update','action','observation','tool','tool_error'].includes(e.kind));
  if(!relevant.length)return;
  const detail=document.createElement('details');detail.className='agent-work-updates';
  const summary=document.createElement('summary');summary.textContent='Actions & observations ('+relevant.length+')';detail.append(summary);
  const list=document.createElement('ol');for(const event of relevant){const item=document.createElement('li');item.textContent=event.message;list.append(item)}detail.append(list);container.append(detail);
}
function renderLiveWork(){
  const turn=state.turn,box=$('chat-messages'),stick=box.scrollHeight-box.scrollTop-box.clientHeight<120;
  let live=box.querySelector('.agent-live-work');
  if(!turn||turn.worker_stopped){if(live){disposeInlineCharts(live);live.remove()}return}
  if(!live){live=document.createElement('article');live.className='agent-message assistant agent-live-work';live.setAttribute('aria-busy','true');live.innerHTML='<div class="live-work-header"><span class="live-work-dot" aria-hidden="true"></span><p class="live-work-state" role="status">Preparing response</p></div><div class="agent-loading-bar"><span></span></div><div class="live-chart-list"></div><div class="live-response agent-message-body" hidden></div><div class="live-action-list"></div><div class="live-study-list"></div>';box.append(live)}
  renderInlineCharts(live.querySelector('.live-chart-list'),turn.artifacts);
  const stream=turn.stream,writing=Boolean(stream?.text)&&stream.phase==='writing';
  live.querySelector('.live-work-state').textContent=turn.status==='cancelling'?'Stopping response...':writing?'Writing response':turn.events?.at(-1)?.message||'Preparing the response...';
  live.classList.toggle('is-writing',writing);live.querySelector('.agent-loading-bar').hidden=Boolean(stream?.text);
  const response=live.querySelector('.live-response'),text=stream?.text||turn.text||'';
  response.hidden=!text;if(response.streamText!==text){response.innerHTML=markdown(text);response.streamText=text}
  const list=live.querySelector('.live-action-list'),eventKey=JSON.stringify(turn.events||[]);
  if(list.eventKey!==eventKey){const wasOpen=list.querySelector('details')?.open??true;list.replaceChildren();renderUpdates(list,turn.events);const details=list.querySelector('details');if(details)details.open=wasOpen;list.eventKey=eventKey}
  const holder=live.querySelector('.live-study-list');
  for(const a of turn.artifacts||[]){if(a.kind==='campaign'&&!holder.querySelector('[data-study-id="'+a.campaign_id+'"]'))studiesUI?.mount(holder,a.campaign_id)}
  if(stick)box.scrollTop=box.scrollHeight;
}
async function loadSession(id){
  if(state.session?.id===id){chatUI.closeChats();return}
  chatUI?.saveDraft();const epoch=++state.chatEpoch;closeResponseStream();state.busy=true;state.turn=null;setChatBusy();
  try{const record=await api('/api/agent/sessions/'+id);if(epoch!==state.chatEpoch)return;
    state.session=record;chatUI.restoreDraft(record);renderSessions();renderMessages();$('chat-messages').scrollTop=$('chat-messages').scrollHeight;$('turn-progress').hidden=true;
    if(record.active_turn_id){state.turn=await api('/api/agent/turns/'+record.active_turn_id);if(epoch!==state.chatEpoch)return;renderTurn();watchTurn(record.active_turn_id,epoch)}
    else{const last=record.messages.at(-1);if(last?.turn_id){const turn=await api('/api/agent/turns/'+last.turn_id);if(epoch===state.chatEpoch){state.turn=turn;renderTurn();if(!turn.worker_stopped)watchTurn(turn.id,epoch)}}}
  }finally{if(epoch===state.chatEpoch){state.busy=false;setChatBusy()}}
}
function renderTurn(){renderLiveWork();const turn=state.turn;if(!turn)return;const active=!turn.worker_stopped;$('turn-progress').hidden=active;$('turn-progress').querySelector('.agent-loading-bar').hidden=!active;$('turn-stage').textContent=!active?`Response ${human(turn.status)} · ${num(turn.model_calls)} model requests · ${num(turn.tool_calls)} tool calls · ${num(turn.tokens)} reported tokens`:turn.status==='cancelling'?'Waiting for the current request or tool to stop.':turn.events?.at(-1)?.message||'Preparing response...';if(turn.llm)$('turn-stage').textContent=llmLabel(turn.llm)+' | '+$('turn-stage').textContent;$('turn-events').replaceChildren();for(const event of turn.events||[]){const li=document.createElement('li');li.textContent=new Date(event.time).toLocaleTimeString('en-IN',{hour12:false})+' · '+event.message;$('turn-events').append(li)}setChatBusy();if(turn.status==='interrupted')feedback(turn.error||'The previous response was interrupted. Send a new message to continue.',true)}
function closeResponseStream(){responseStream?.close();responseStream=null;clearTimeout(loadSession.timer)}
function applyChatSession(record){
  const previous=state.session,changed=!previous||previous.messages.length!==record.messages.length||previous.messages.at(-1)?.id!==record.messages.at(-1)?.id;
  state.session=record;
  const summary=state.bootstrap?.sessions?.find(item=>item.id===record.id);
  if(summary){summary.active_turn_id=record.active_turn_id;summary.queued_count=record.queued_turns?.length||0;summary.message_count=record.messages.length;summary.title=record.title;renderSessions()}
  if(changed)renderMessages();
  if(record.active_turn_id&&record.active_turn_id!==state.turn?.id){
    state.turn={id:record.active_turn_id,session_id:record.id,status:'queued',worker_stopped:false,events:[],artifacts:[]};
    renderTurn();watchTurn(record.active_turn_id,state.chatEpoch);
  }
  else if(changed)renderLiveWork();
  setChatBusy();
}
function watchTurn(id,epoch=state.chatEpoch){
  closeResponseStream();let finished=false,polling=false;
  const apply=async turn=>{
    if(epoch!==state.chatEpoch||finished)return;
    state.turn=turn;renderTurn();
    if(turn.worker_stopped){
      finished=true;closeResponseStream();
      const session=await api('/api/agent/sessions/'+turn.session_id);if(epoch!==state.chatEpoch)return;
      applyChatSession(session);renderMessages();await refreshMetadata();if(turn.status==='failed')feedback(turn.artifacts?.some(a=>a.kind==='campaign')?'Chat reply failed. Check the linked study card for its actual status; full error details remain in the response.':turn.text,true);
    }
  };
  const poll=async()=>{
    if(epoch!==state.chatEpoch||finished)return;
    try{await apply(await api('/api/agent/turns/'+id))}catch(error){finished=false;feedback('Response connection interrupted: '+error.message+'. Reconnecting.',true)}
    if(epoch===state.chatEpoch&&!finished)loadSession.timer=setTimeout(poll,350);
  };
  const fallback=()=>{if(epoch!==state.chatEpoch||polling)return;polling=true;closeResponseStream();finished=false;poll()};
  if(!window.EventSource){fallback();return}
  const source=new EventSource('/api/agent/turns/'+id+'/stream');responseStream=source;
  source.addEventListener('turn',event=>{
    if(epoch!==state.chatEpoch){source.close();return}
    try{apply(JSON.parse(event.data)).catch(fallback)}catch{fallback()}
  });
  source.onerror=fallback;
}
async function sendMessage(event){
  event.preventDefault();if($('send-message').disabled)return;const message=$('chat-message').value.trim();if(!message)return;
  const mode=$('chat-mode').value;if(mode==='analysis'&&!$('chat-run').value){feedback('Choose a saved run before asking for Run analysis.',true);$('attach-run').click();return}
  state.busy=true;setChatBusy();feedback('');
  try{const turn=await post('/api/agent/chat',{message,mode,session_id:state.session?.id,run_id:$('chat-run').value||null,import_ids:[...state.attached],allow_web:mode==='research',llm:getModelSelection(),execution:studiesUI.permission()});
    if($('chat-message').value.trim()===message)chatUI.didSend();
    const record=await api('/api/agent/sessions/'+turn.session_id);chatUI.rememberSession(turn.session_id);applyChatSession(record);
    await refreshMetadata();renderSessions();renderMessages();renderTurn();
    if(['waiting','queue_paused'].includes(turn.status))feedback(turn.status==='queue_paused'?'Prompt saved. Resume the queue when ready.':'Prompt queued. It will run after the earlier replies.');
  }catch(error){feedback(error.message,true)}finally{state.busy=false;setChatBusy()}
}
function renderImports(){const box=$('import-list');box.innerHTML=state.imports.map(item=>`<article class="agent-import-row"><h3>${esc(item.filename)}</h3><p>${esc(item.format)}${item.case_count?` · ${item.valid_count} / ${item.case_count} valid configurations`:''}</p>${item.notes?.length?`<p class="agent-inline-error">${item.notes.map(esc).join('<br>')}</p>`:''}<p>${esc(item.source_status)}</p><div class="agent-import-actions"><button type="button" class="agent-button" data-import-chat="${esc(item.id)}">Ask agent</button>${item.case_count?`<button type="button" class="agent-button" data-import-campaign="${esc(item.id)}" ${item.valid_count!==item.case_count?'disabled':''}>Create draft</button>`:''}<button type="button" class="agent-button" data-import-view="${esc(item.id)}">Inspect file</button></div></article>`).join('')||'<p class="agent-source-note">No source files imported yet.</p>';for(const button of box.querySelectorAll('[data-import-chat]'))button.onclick=()=>{if(!state.attached.has(button.dataset.importChat)&&state.attached.size>=5){feedback('Attach up to five files. Deselect one in Chat before adding another.',true);return}state.attached.add(button.dataset.importChat);renderAttachments();tab('chat');$('chat-message').value='Read the attached file '+state.imports.find(item=>item.id===button.dataset.importChat).filename+'. Explain its contents, units and any missing or invalid configuration values.';$('chat-message').focus();chatUI?.saveDraft();setChatBusy()};for(const button of box.querySelectorAll('[data-import-campaign]'))button.onclick=()=>openBuilder(button.dataset.importCampaign);for(const button of box.querySelectorAll('[data-import-view]'))button.onclick=async()=>{try{const record=await api('/api/agent/imports/'+button.dataset.importView);$('agent-inputs-title').textContent=record.filename;$('agent-inputs-json').textContent=record.content+ (record.validations.some(item=>!item.valid)?'\n\nValidation errors:\n'+JSON.stringify(record.validations.filter(item=>!item.valid),null,2):'');$('agent-inputs-dialog').showModal()}catch(error){feedback(error.message,true)}};renderAttachments()}
function renderAttachments(){
  const box=$('chat-attachments');box.replaceChildren();
  for(const item of state.imports){const label=document.createElement('label');label.className='agent-file-choice';const input=document.createElement('input');input.type='checkbox';input.checked=state.attached.has(item.id);
    input.onchange=()=>{if(input.checked){if(state.attached.size>=5){input.checked=false;feedback('Attach up to five files per message.',true);return}state.attached.add(item.id)}else state.attached.delete(item.id);chatUI?.updateContext();chatUI?.saveDraft()};
    const name=document.createElement('span');name.textContent=item.filename;label.append(input,name);box.append(label);
  }
  if(!state.imports.length)box.innerHTML='<p class="agent-source-note">Upload a file to attach notes, measurements or configurations.</p>';
  chatUI?.updateContext();
}
async function importFiles(event){
  state.importing=true;setChatBusy();feedback('Importing and validating source files...');$('files-feedback').textContent='Importing files...';$('files-feedback').hidden=false;
  try{
    for(const file of event.target.files){
      if(file.size>262144)throw Error(file.name+': import files up to 256 KiB.');
      const record=await post('/api/agent/imports',{filename:file.name,text:await file.text()});
      if(state.attached.size<5)state.attached.add(record.id);
    }
    await refreshMetadata();chatUI?.saveDraft();$('files-feedback').textContent='Files attached. Close this panel when you are ready.';feedback('Files attached. They are ready to use in your message.');
  }catch(error){$('files-feedback').textContent=error.message;feedback(error.message,true);await refreshMetadata().catch(()=>{})}
  finally{event.target.value='';state.importing=false;setChatBusy()}
}
async function loadMemory(){const memory=await api('/api/agent/memory');state.memory=memory;state.memoryDirty=false;$('memory-editor').value=memory.text;$('memory-path').textContent=memory.path}
async function saveMemory(){const button=$('save-memory');button.disabled=true;try{const memory=await post('/api/agent/memory',{text:$('memory-editor').value,revision:state.memory.revision});state.memory=memory;state.memoryDirty=false;feedback('Project memory saved. Its previous version is retained.')}catch(error){feedback(error.message,true)}finally{button.disabled=false}}
function renderCampaignList(){const box=$('campaign-list');box.innerHTML=state.campaigns.map(item=>`<button type="button" class="agent-campaign-row ${item.id===state.campaign?.id?'active':''}" data-campaign="${esc(item.id)}">${esc(item.title)}<small>${esc(human(item.status))} · ${item.finished_count}/${item.case_count} cases</small></button>`).join('')||'<p class="agent-source-note">No campaigns yet.</p>';for(const button of box.querySelectorAll('[data-campaign]'))button.onclick=()=>selectCampaign(button.dataset.campaign).catch(error=>feedback(error.message,true))}
async function selectCampaign(id){const epoch=++state.campaignEpoch;const record=await api('/api/agent/campaigns/'+id);if(epoch!==state.campaignEpoch)return;state.campaign=record;renderCampaignList();renderCampaign();if(record.active_run_id)updateNativeProgress(record.active_run_id).catch(()=>{})}
function renderCampaign(){const c=state.campaign;if(!c)return;const box=$('campaign-detail'),opened=[...box.querySelectorAll('details[open]')].map(item=>item.dataset.keep),checked=box.querySelector('#approve-check')?.checked;const oldRevision=box.dataset.revision,oldId=box.dataset.campaign;box.dataset.revision=c.revision;box.dataset.campaign=c.id;const limit=c.budgets,blocked=c.cases.some(item=>item.preflight?.limit_violations?.length),ready=c.preview_ready&&!blocked;const notes=[];for(const candidate of c.cases){const p=candidate.preflight;if(p){notes.push(...p.limit_violations.map(note=>candidate.name+': '+note));const earlier=p.previous_engine_measurement?.engine_elapsed_s||p.previous_engine_progress?.projected_engine_total_s;if(earlier>limit.per_case_seconds)notes.push(candidate.name+': matching earlier engine timing/pace is about '+Math.round(earlier/60)+' min, above the '+num(limit.per_case_seconds/60)+' min case limit. Preparation/conversion add time; this case may time out.')}}
 box.innerHTML=`<div class="agent-campaign-title"><div><h3>${esc(c.title)}</h3><p>${esc(c.objective||'Exact-case batch; comparison priorities have not been specified.')}</p></div><span class="agent-state ${esc(c.status)}">${esc(human(c.status))}</span></div><dl class="agent-budget-strip"><div><dt>Execution</dt><dd>${c.action==='prepare'?'Prepare meshes only':'Full simulations'}</dd></div><div><dt>Case limit</dt><dd>${elapsed(limit.per_case_seconds)}</dd></div><div><dt>Campaign active-time limit</dt><dd>${elapsed(limit.total_seconds)}</dd></div><div><dt>Active time used</dt><dd>${elapsed(c.elapsed_seconds)}</dd></div></dl><details class="agent-event-log" data-keep="limits"><summary>All approved workload limits</summary><p>${num(limit.max_cases)} cases maximum · ${num(limit.max_nodes)} nodes · ${num(limit.max_triangles)} triangles · ${num(limit.max_animation_frames)} requested animation frames per case.</p><p>${c.mode==='optimisation'?'Search domain, objectives, constraints and budgets are fixed by this draft.':'Inputs and budgets are fixed by this draft.'} Copy it to change them. Prepared meshes have no mechanical response.</p></details><div class="agent-campaign-progress"><p>${esc(c.reason||'')}</p>${c.status==='draft'?'':`<progress max="${c.mode==='optimisation'?c.budgets.max_cases:c.cases.length}" value="${c.cases.filter(item=>['completed','prepared','failed','cancelled','timed_out','rejected_limits','skipped_budget'].includes(item.status)).length}" aria-label="Campaign cases finished"></progress>`}<div id="campaign-native-progress"></div></div>${notes.length?`<div class="agent-campaign-notes">${notes.map(esc).join('<br>')}</div>`:''}<div class="agent-table-scroll"><table class="agent-case-table"><thead><tr><th>Candidate / procedure</th><th>Sampled mesh</th><th>State</th><th>Recorded response</th><th></th></tr></thead><tbody>${c.cases.map(item=>{const p=item.preflight,metrics=item.result?.metrics,m=item.status==='completed'&&metrics&&Object.keys(metrics).length?metrics:null;return `<tr><td>${esc(item.name)}<small>${esc(human(item.resolved.test_type))} · ${esc(human(item.resolved.specimen.topology))}</small>${item.error?`<small>${esc(item.error)}</small>`:''}</td><td>${p?`${num(p.mesh.node_count)} nodes<small>${num(p.mesh.triangle_count)} triangles · ${num(p.outputs.requested_frames)} frames</small>`:'Check workload'}<small>${p?esc(p.risk.level)+' workload screen':''}</small></td><td><span class="agent-state ${esc(item.status)}">${esc(human(item.status))}</span>${item.run_id?`<small><a href="/results?run=${encodeURIComponent(item.run_id)}" target="_blank" rel="noopener">Open run ↗</a></small>`:''}</td><td>${m?`${num(m.peak_contact_force_n)} N peak<small>${num(m.maximum_compression_mm)} mm max compression</small><small>${esc(human(item.result.numerical_status||'Checks unavailable'))}</small>`:item.status==='prepared'?'Geometry only':'No completed response'}</td><td><button type="button" class="agent-button" data-case-inputs="${item.index}">Inputs</button></td></tr>`}).join('')}</tbody></table></div>${c.status==='draft'?`<label class="agent-approval-check"><input id="approve-check" type="checkbox" ${ready?'':'disabled'}>${c.mode==='optimisation'?'I approve this finite design grid, objective, constraints, quality policy and execution limits.':'I approve these exact configurations and execution limits for this campaign.'}</label>`:''}<div class="agent-campaign-controls">${c.status==='draft'?`<button id="preview-campaign" type="button" class="agent-button">${c.mode==='optimisation'?'Check baseline workload':c.preview_ready?'Recheck workloads':'Check all workloads'}</button><button id="approve-campaign" type="button" class="agent-primary" disabled>${c.mode==='optimisation'?'Approve & start search (max '+c.budgets.max_cases+' cases)':'Approve & '+(c.action==='prepare'?'prepare':'run')+' '+c.cases.length+' case'+(c.cases.length===1?'':'s')} →</button>`:''}${['running','waiting'].includes(c.status)?'<button type="button" class="agent-button" data-control="pause">Pause queue</button>':''}${['paused','interrupted'].includes(c.status)?'<button type="button" class="agent-primary" data-control="resume">Resume remaining queue</button>':''}${['draft','running','waiting','pausing','paused','interrupted'].includes(c.status)?'<button type="button" class="agent-button agent-danger" data-control="cancel">Cancel campaign</button>':''}<button type="button" class="agent-button" id="clone-campaign">Copy with new limits</button><button type="button" class="agent-button" id="discuss-campaign">Discuss in chat</button><button type="button" class="agent-button" id="export-campaign">Export evidence</button></div><details class="agent-event-log" data-keep="events"><summary>Campaign activity</summary><ol>${(c.events||[]).map(item=>`<li>${esc(new Date(item.time).toLocaleString())} · ${esc(item.message)}</li>`).join('')||'<li>No execution activity; this is a draft.</li>'}</ol></details>`;
 for(const detail of box.querySelectorAll('[data-keep]'))if(opened.includes(detail.dataset.keep))detail.open=true;for(const button of box.querySelectorAll('[data-case-inputs]'))button.onclick=()=>{const candidate=c.cases[Number(button.dataset.caseInputs)];$('agent-inputs-title').textContent=candidate.name;$('agent-inputs-json').textContent=JSON.stringify({resolved:candidate.resolved,original_request:candidate.request},null,2);$('agent-inputs-dialog').showModal()};if(c.status==='draft'){const checkbox=$('approve-check'),approve=$('approve-campaign');checkbox.checked=Boolean(checked&&oldId===c.id&&oldRevision===c.revision&&ready);const change=()=>approve.disabled=!checkbox.checked||!ready;checkbox.onchange=change;change();$('preview-campaign').onclick=()=>campaignAction('preview');approve.onclick=()=>campaignAction('approve',{revision:c.revision})}for(const button of box.querySelectorAll('[data-control]'))button.onclick=()=>campaignAction(button.dataset.control);$('clone-campaign').onclick=()=>c.mode==='optimisation'?extensionUI?.openOptimisation(c).catch(error=>feedback(error.message,true)):openBuilder(null,c);$('discuss-campaign').onclick=()=>{tab('chat');$('chat-message').value='Read campaign '+c.id+'. Analyse its recorded candidate outcomes, numerical limitations and input differences. Do not start another campaign.';$('chat-message').focus()};$('export-campaign').onclick=()=>download(c.id+'-campaign.json',JSON.stringify(c,null,2));renderSearchDetails(box,c,showChart);}
async function campaignAction(action,body={}){const id=state.campaign.id;for(const button of $('campaign-detail').querySelectorAll('button'))button.disabled=true;if(action==='preview')feedback('Sampling all candidates and checking their workload limits. No simulations are starting.');try{const result=await post('/api/agent/campaigns/'+id+'/'+action,body);if(state.campaign?.id===id){state.campaign=result;renderCampaign()}await refreshCampaigns();feedback(action==='approve'?'Campaign approved. Follow the queue and linked native runs.':action==='cancel'?'Campaign cancellation requested; active work must confirm it stopped.':action==='pause'?'The queue will pause after its current case.':action==='preview'?'Workloads checked. Review all flags before approving.':'Campaign queue resumed.')}catch(error){feedback(error.message,true);if(state.campaign?.id===id)renderCampaign()}}
async function updateNativeProgress(id){const snapshot=await api('/api/runs/'+id+'/progress');if(state.campaign?.active_run_id!==id)return;const node=$('campaign-native-progress');if(!node)return;const percentage=typeof snapshot.percent==='number'?Math.max(0,Math.min(100,snapshot.percent)):null;node.innerHTML=`<p>${esc(snapshot.message)}${percentage==null?'':' · '+num(percentage)+'%'}${snapshot.eta_s==null?'':' · Engine ETA '+elapsed(snapshot.eta_s)}</p>${percentage==null?'<progress aria-label="Current native stage activity"></progress>':`<progress value="${percentage}" max="100" aria-label="Reported native stage progress"></progress>`}<p class="agent-source-note">Native percent describes its current stage. Engine ETA excludes later conversion and reporting.</p>`}
async function refreshCampaigns(){const result=await api('/api/agent/campaigns');state.campaigns=result.campaigns;renderCampaignList();if(state.campaign){const record=await api('/api/agent/campaigns/'+state.campaign.id);if(record.id===state.campaign.id){if(record.updated_at!==state.campaign.updated_at){state.campaign=record;renderCampaign()}if(record.active_run_id)await updateNativeProgress(record.active_run_id)}}}
async function refreshMetadata(){const [data,workspace]=await Promise.all([api('/api/agent/bootstrap'),api('/api/bootstrap')]);state.bootstrap=data;state.workspace=workspace;state.imports=data.imports;state.campaigns=data.campaigns;renderRunOptions();renderSessions();renderImports();renderCampaignList();setChatBusy();extensionUI?.refresh()}
function renderRunOptions(){
  const selected=$('chat-run').value;$('chat-run').innerHTML='<option value="">No run selected</option>'+state.workspace.runs.map(item=>`<option value="${esc(item.id)}">${esc(item.name)}</option>`).join('');
  if(state.workspace.runs.some(item=>item.id===selected))$('chat-run').value=selected;chatUI?.updateContext();
}
async function openBuilder(importId=null,clone=null){try{state.draftSourceIds=[];const b=clone?.budgets||state.bootstrap.default_budgets;$('campaign-title').value=clone?clone.title+' copy':'My experiment campaign';$('campaign-objective').value=clone?.objective||'';$('campaign-action').value=clone?.action||'run';$('budget-max-cases').value=b.max_cases;$('budget-per-case').value=b.per_case_seconds/60;$('budget-total').value=b.total_seconds/60;$('budget-nodes').value=b.max_nodes;$('budget-triangles').value=b.max_triangles;$('budget-frames').value=b.max_animation_frames;$('campaign-source').innerHTML='<option value="">Paste configuration JSON below</option>'+state.imports.filter(item=>item.case_count&&item.valid_count===item.case_count&&!item.notes.length).map(item=>`<option value="${esc(item.id)}">${esc(item.filename)} · ${item.case_count} cases</option>`).join('');$('campaign-requests').value=clone?JSON.stringify(clone.cases.map(item=>item.request),null,2):'';$('builder-error').hidden=true;tab('campaigns');if(importId){$('campaign-source').value=importId;await loadCampaignSource(importId)}$('campaign-builder').showModal()}catch(error){feedback(error.message,true)}}
async function loadCampaignSource(id){if(!id){state.draftSourceIds=[];return}const record=await api('/api/agent/imports/'+id);if(record.validations.some(item=>!item.valid)||record.notes.length)throw Error('Resolve the import errors before creating a campaign.');$('campaign-requests').value=JSON.stringify(record.cases,null,2);state.draftSourceIds=[id]}
async function saveCampaign(event){event.preventDefault();const button=$('save-campaign');button.disabled=true;$('builder-error').hidden=true;try{let requests=JSON.parse($('campaign-requests').value);if(!Array.isArray(requests))requests=requests.configurations||requests.cases||[requests];const budgets={max_cases:Number($('budget-max-cases').value),per_case_seconds:Math.round(Number($('budget-per-case').value)*60),total_seconds:Math.round(Number($('budget-total').value)*60),max_nodes:Number($('budget-nodes').value),max_triangles:Number($('budget-triangles').value),max_animation_frames:Number($('budget-frames').value)};const record=await post('/api/agent/campaigns',{title:$('campaign-title').value,objective:$('campaign-objective').value,action:$('campaign-action').value,requests,budgets,source_ids:state.draftSourceIds});$('campaign-builder').close();state.campaign=record;await refreshCampaigns();renderCampaign();feedback('Draft saved. Check all workloads and review inputs before approving.')}catch(error){$('builder-error').textContent=error.message;$('builder-error').hidden=false}finally{button.disabled=false}}
function showChart(artifact){state.chart=artifact;$('agent-chart-dialog').querySelector('.agent-chart-warnings')?.remove();if(artifact.warnings?.length){const note=document.createElement('p');note.className='agent-campaign-notes agent-chart-warnings';note.textContent=artifact.warnings.join(' ? ');$('agent-chart').before(note)}$('agent-chart-title').textContent=artifact.title||human(artifact.y_field)+' vs '+human(artifact.x_field);$('agent-chart-source').textContent=artifact.scope||artifact.data.scope+' · '+artifact.data.displayed_rows+' / '+artifact.data.recorded_rows+' recorded rows displayed.';$('agent-chart-run').hidden=!artifact.run_id;if(artifact.run_id)$('agent-chart-run').href='/results?run='+encodeURIComponent(artifact.run_id);$('agent-chart-dialog').querySelector('#plot-export-actions')?.remove();const buttons=document.createElement('div');buttons.id='plot-export-actions';buttons.className='agent-heading-actions';for(const [label,action] of [['Download chart JSON',()=>downloadArtifact('chart-evidence.json',JSON.stringify(artifact,null,2))],['Download SVG',()=>{const data=chartData(artifact);const svg=exportPlotSVG($('agent-chart'),data);if(svg)downloadArtifact('recorded-chart.svg',svg,'image/svg+xml')}]]){const button=document.createElement('button');button.className='agent-button';button.textContent=label;button.onclick=action;buttons.append(button)}$('agent-chart-source').after(buttons);$('agent-chart-dialog').showModal();requestAnimationFrame(renderChart)}
function renderChart(){if(state.chart&&$('agent-chart-dialog').open)drawEvidencePlot($('agent-chart'),chartData(state.chart))}
function newChat(){
  chatUI?.saveDraft();++state.chatEpoch;closeResponseStream();state.session=null;state.turn=null;state.busy=false;
  chatUI?.restoreDraft();renderSessions();renderMessages();$('turn-progress').hidden=true;setChatBusy();$('chat-message').focus();
}
async function init(){promptQueueUI=initPromptQueue({state,api,post,feedback,applySession:applyChatSession});for(const button of document.querySelectorAll('[data-tool-section]'))button.onclick=()=>tab(button.dataset.toolSection);for(const button of document.querySelectorAll('[data-close]'))button.onclick=()=>$(button.dataset.close).close();$('new-session').onclick=newChat;$('chat-message').addEventListener('input',setChatBusy);$('chat-form').onsubmit=sendMessage;$('chat-message').onkeydown=event=>{if(event.key==='Enter'&&(event.ctrlKey||event.metaKey)){event.preventDefault();$('chat-form').requestSubmit()}};$('stop-response').onclick=async()=>{if(!state.turn)return;try{state.turn=await post('/api/agent/turns/'+state.turn.id+'/cancel');renderTurn()}catch(error){feedback(error.message,true)}};$('source-files').onchange=importFiles;$('chat-source-files').onchange=importFiles;$('memory-editor').oninput=()=>state.memoryDirty=true;$('save-memory').onclick=saveMemory;$('reload-memory').onclick=()=>loadMemory().catch(error=>feedback(error.message,true));$('download-memory').onclick=()=>download('memory.md',$('memory-editor').value,'text/markdown');$('new-campaign').onclick=()=>openBuilder();$('campaign-source').onchange=()=>loadCampaignSource($('campaign-source').value).catch(error=>feedback(error.message,true));$('campaign-form').onsubmit=saveCampaign;$('download-example').onclick=()=>{const examples=state.workspace.examples.filter(item=>item.id==='gyroid_quick_impact'||item.id==='gyroid_quick_compression');download('quick_operational_batch.json',JSON.stringify({configurations:examples.map(item=>item.request)},null,2))};window.addEventListener('resize',()=>requestAnimationFrame(renderChart));try{const [data,workspace]=await Promise.all([api('/api/agent/bootstrap'),api('/api/bootstrap')]);state.bootstrap=data;state.workspace=workspace;state.imports=data.imports;state.campaigns=data.campaigns;state.memory=data.memory;chatUI=initChatUI({state,api,post,feedback,refreshMetadata,loadSession,newChat,openTool:tab,renderAttachments,importFiles});extensionUI=initExtensions({api,post,state,tab,refreshMetadata,selectCampaign,feedback,markdown,llmSelection:getModelSelection});$('memory-editor').value=data.memory.text;$('memory-path').textContent=data.memory.path;$('agent-provider').textContent=data.provider.configured?data.provider.model+' · Vertex ADC':data.provider.message;$('agent-provider-dot').classList.toggle('available',data.provider.configured);renderRunOptions();const run=new URLSearchParams(location.search).get('run');renderSessions();renderImports();renderCampaignList();renderMessages();studiesUI=initStudies({api,post,state,feedback,esc,num,elapsed,markdown});initModelSettings(data.provider);setChatBusy();const requestedChat=new URLSearchParams(location.search).get('chat');const lastChat=data.sessions.some(item=>item.id===requestedChat)?requestedChat:chatUI.lastSession();if(lastChat&&data.sessions.some(item=>item.id===lastChat))await loadSession(lastChat);else if(lastChat===null&&data.sessions.length)await loadSession(data.sessions[0].id);else{chatUI.restoreDraft();setChatBusy()}if(workspace.runs.some(item=>item.id===run)){$('chat-run').value=run;chatUI.setMode('analysis');chatUI.updateContext();chatUI.saveDraft()}if(data.campaigns.length)await selectCampaign(data.campaigns[0].id);setInterval(async()=>{if(state.refreshing)return;state.refreshing=true;try{if(state.tab==='campaigns'||state.campaigns.some(item=>['running','waiting','pausing','cancelling'].includes(item.status))){await refreshCampaigns();renderSessions()}if(state.bootstrap.sessions.some(item=>item.active_turn_id)&&!state.busy)await refreshMetadata()}catch(error){feedback('Campaign connection interrupted: '+error.message,true)}finally{state.refreshing=false}},1800)}catch(error){feedback(error.message+' If the website was already running, restart its server to load the new Agent endpoints.',true);$('send-message').disabled=true}}
init().then(()=>{
  initFocusUI();
  const linkedChart=new URLSearchParams(location.search).get('chart');
  const card=[...document.querySelectorAll('.agent-inline-chart')].find(node=>node.dataset.chartId===linkedChart);
  if(card)requestAnimationFrame(()=>requestAnimationFrame(()=>card.scrollIntoView({block:'start',behavior:'instant'})));
});
