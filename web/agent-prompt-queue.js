const $=id=>document.getElementById(id);

export function initPromptQueue({state,api,post,feedback,applySession}){
  let refreshing=false,timer;
  const panel=$('prompt-queue'),list=$('prompt-queue-list');
  function render(){
    const items=state.session?.queued_turns||[],paused=items.some(item=>item.status==='queue_paused');
    panel.hidden=!items.length;
    $('prompt-queue-count').textContent=items.length+' queued'+(paused?' · Paused':'');
    $('resume-prompt-queue').hidden=!paused;
    $('prompt-queue-note').textContent=paused?'Resume when ready. Queued prompts keep their original settings.':'Sent in order after each reply. Studies already started continue independently.';
    const signature=JSON.stringify(items);
    if(list.queueSignature===signature)return;
    list.queueSignature=signature;list.replaceChildren();
    for(const [index,item] of items.entries()){
      const row=document.createElement('li'),body=document.createElement('div'),text=document.createElement('p'),meta=document.createElement('small'),remove=document.createElement('button');
      text.textContent=(index+1)+'. '+item.prompt;text.title=item.prompt;
      const model=item.llm?.model||'Selected model';
      meta.textContent=[model,item.llm?.effort,item.mode,item.run_id?'Saved run attached':'',item.import_ids?.length?item.import_ids.length+' file(s)':'',item.execution?.policy==='run'?'Run within captured limits':'Review before running'].filter(Boolean).join(' · ');
      body.append(text,meta);remove.type='button';remove.className='agent-icon-button';remove.textContent='×';remove.setAttribute('aria-label','Remove queued prompt '+(index+1));
      remove.onclick=async()=>{remove.disabled=true;try{await post('/api/agent/turns/'+item.id+'/cancel');await refresh()}catch(error){feedback(error.message,true);remove.disabled=false}};
      row.append(body,remove);list.append(row);
    }
  }
  async function refresh(){
    if(refreshing||state.busy||!state.session)return;
    refreshing=true;const id=state.session.id,epoch=state.chatEpoch;
    try{const record=await api('/api/agent/sessions/'+id);if(state.session?.id===id&&state.chatEpoch===epoch){applySession(record);render()}}
    finally{refreshing=false}
  }
  async function action(name){
    const id=state.session?.id;if(!id)return;
    try{const record=await post('/api/agent/sessions/'+id+'/queue/'+name);if(state.session?.id===id)applySession(record);render()}
    catch(error){feedback(error.message,true)}
  }
  $('clear-prompt-queue').onclick=()=>action('clear');
  $('resume-prompt-queue').onclick=()=>action('resume');
  async function poll(){
    try{await refresh()}catch{/* Retain the queue during temporary network loss. */}
    timer=setTimeout(poll,state.turn&&!state.turn.worker_stopped||state.session?.queued_turns?.length?900:3500);
  }
  timer=setTimeout(poll,900);window.addEventListener('pagehide',()=>clearTimeout(timer));
  return {render,refresh};
}
