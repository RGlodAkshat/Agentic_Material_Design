import {icon,paintIcons} from './agent-icons.js';
const $=id=>document.getElementById(id);
const escape=value=>String(value??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));

export function initChatUI(context){
  const {state,api,post,feedback,refreshMetadata,loadSession,newChat,openTool}=context;
  const prefix='tpms-agent-chat:'+state.bootstrap.provider.project+':';
  let menuTarget=null,menuTrigger=null;
  paintIcons();
  const read=key=>{try{return localStorage.getItem(prefix+key)}catch{return null}};
  const write=(key,value)=>{try{value===null?localStorage.removeItem(prefix+key):localStorage.setItem(prefix+key,value)}catch{}};
  const draftKey=()=> 'draft:'+(state.session?.id||'new');
  const closeMenu=()=>{$('chat-actions-menu').hidden=true;if(menuTrigger?.isConnected)menuTrigger.setAttribute('aria-expanded','false')};
  function saveDraft(){write(draftKey(),JSON.stringify({text:$('chat-message').value,mode:$('chat-mode').value,run:$('chat-run').value,files:[...state.attached]}))}
  function rememberSession(id){write('selected',id||'')}
  function restoreDraft(record=null){
    let draft=null;try{draft=JSON.parse(read(draftKey())||'null')}catch{}
    const last=[...(record?.messages||[])].reverse().find(item=>item.role==='user');
    $('chat-message').value=typeof draft?.text==='string'?draft.text:'';
    const mode=draft?.mode||last?.mode||'chat';$('chat-mode').value=['chat','research','analysis'].includes(mode)?mode:'chat';
    const run=draft?.run??last?.run_id??'';$('chat-run').value=state.workspace.runs.some(item=>item.id===run)?run:'';
    const files=draft?.files??last?.import_ids??[];state.attached=new Set(Array.isArray(files)?files.filter(id=>state.imports.some(item=>item.id===id)).slice(0,5):[]);
    updateContext();updateMode();rememberSession(record?.id);closeChats();
  }
  function updateMode(){
    if($('chat-mode').selectedOptions[0]?.disabled)$('chat-mode').value='chat';
    const mode=$('chat-mode').value;
    document.dispatchEvent(new Event('agent-mode-updated'));
    $('chat-message').placeholder=mode==='research'?'Research a material, compare publications, or ask a follow-up...':mode==='analysis'?'Ask about this run’s inputs, curves, numerical checks, or logs...':'Ask about your materials, runs, or next experiment...';
  }
  function updateContext(){
    const box=$('composer-chips');box.replaceChildren();
    const run=state.workspace.runs.find(item=>item.id===$('chat-run').value);
    if(run)addChip(run.name,'run',()=>{$('chat-run').value='';if($('chat-mode').value==='analysis')$('chat-mode').value='chat';updateMode();updateContext();saveDraft()},'Remove saved run');
    for(const id of state.attached){const file=state.imports.find(item=>item.id===id);if(file)addChip(file.filename,'file',()=>{state.attached.delete(id);context.renderAttachments();saveDraft()},'Remove file '+file.filename)}
    box.hidden=!box.childElementCount;
    function addChip(label,type,remove,name){const chip=document.createElement('div');chip.className='composer-chip';chip.innerHTML=icon(type)+'<span>'+escape(label)+'</span>';chip.title=label;const button=document.createElement('button');button.type='button';button.setAttribute('aria-label',name);button.innerHTML=icon('close');button.onclick=remove;chip.append(button);box.append(chip)}
  }
  function renderSessions(){
    const query=$('chat-search').value.trim().toLowerCase();
    const sessions=(state.bootstrap.sessions||[]).filter(item=>item.title.toLowerCase().includes(query));
    const box=$('session-list');box.replaceChildren();
    for(const item of sessions){
      const row=document.createElement('div');row.className='chat-row'+(state.session?.id===item.id?' active':'');
      const select=document.createElement('button');select.type='button';select.dataset.session=item.id;select.setAttribute('aria-current',state.session?.id===item.id?'page':'false');
      select.innerHTML='<span class="chat-row-title">'+escape(item.title)+'</span><small>'+(item.active_turn_id?'<i class="chat-active-dot"></i>Responding':item.message_count+' messages')+(item.queued_count?' ? '+item.queued_count+' queued':'')+'</small>';
      select.onclick=()=>loadSession(item.id).catch(error=>feedback(error.message,true));
      const menu=document.createElement('button');menu.type='button';menu.className='agent-icon-button';menu.innerHTML=icon('more');menu.setAttribute('aria-label','Chat actions: '+item.title);menu.setAttribute('aria-haspopup','menu');menu.setAttribute('aria-expanded','false');menu.dataset.chatActions=item.id;
      menu.onclick=event=>{event.stopPropagation();if(menuTarget?.id===item.id&&!$('chat-actions-menu').hidden){closeMenu();return}closeMenu();menuTarget=item;menuTrigger=menu;menu.setAttribute('aria-expanded','true');const node=$('chat-actions-menu');($('mobile-chats').open?$('mobile-chats'):document.body).append(node);node.hidden=false;const rect=menu.getBoundingClientRect();node.style.left=Math.max(8,Math.min(innerWidth-165,rect.right-155))+'px';node.style.top=Math.max(8,Math.min(innerHeight-node.offsetHeight-8,rect.bottom+4))+'px';$('delete-chat').disabled=Boolean(item.active_turn_id||item.queued_count);$('delete-chat').title=item.active_turn_id||item.queued_count?'Stop the response and clear queued prompts before deleting this chat':'';$('rename-chat').focus()};
      row.append(select,menu);box.append(row);
    }
    if(!sessions.length){const note=document.createElement('p');note.className='agent-source-note';note.textContent=query?'No matching chats.':'Start a conversation. Your chats will appear here.';box.append(note)}
    const active=state.campaigns.filter(item=>['running','waiting','pausing','cancelling'].includes(item.status)).length;$('campaign-count').textContent=active;$('campaign-count').hidden=!active;
  }
  function renderRunPicker(){
    const term=$('run-search').value.trim().toLowerCase();const box=$('chat-run-list');box.replaceChildren();
    for(const run of state.workspace.runs.filter(item=>(item.name+' '+item.status).toLowerCase().includes(term))){const button=document.createElement('button');button.type='button';button.className='chat-run-option'+(run.id===$('chat-run').value?' active':'');button.innerHTML=escape(run.name)+'<small>'+escape(run.status.replaceAll('_',' '))+'</small>';button.dataset.pickRun=run.id;button.onclick=()=>{$('chat-run').value=run.id;updateContext();saveDraft();$('chat-run-dialog').close();$('chat-message').focus()};box.append(button)}
    if(!box.childElementCount)box.innerHTML='<p class="agent-source-note">No saved runs match this search.</p>';
  }
  function openRun(){renderRunPicker();$('chat-run-dialog').showModal()}
  function closeChats(){if($('mobile-chats').open)$('mobile-chats').close()}
  function syncChrome(){
    const height=$('agent-site-header')?.getBoundingClientRect().height??document.querySelector('.academic-masthead').getBoundingClientRect().height+document.querySelector('.navigation').getBoundingClientRect().height;
    document.body.style.setProperty('--agent-chrome-height',height+'px');
    if(innerWidth>860)closeChats();
  }
  const observer=new ResizeObserver(syncChrome);observer.observe(document.querySelector('.academic-masthead'));observer.observe(document.querySelector('.navigation'));window.addEventListener('resize',syncChrome);syncChrome();
  if($('agent-site-header'))observer.observe($('agent-site-header'));
  $('chat-search').oninput=renderSessions;
  $('chat-mode').onchange=()=>{updateMode();saveDraft();if($('chat-mode').value==='analysis'&&!$('chat-run').value)openRun()};
  $('chat-message').addEventListener('input',saveDraft);
  $('attach-run').onclick=openRun;$('run-search').oninput=renderRunPicker;
  $('attach-files').onclick=()=>{context.renderAttachments();$('chat-files-dialog').showModal()};
  $('open-knowledge').onclick=()=>{closeChats();openTool('knowledge')};$('open-campaigns').onclick=()=>{closeChats();openTool('campaigns')};$('open-tools').onclick=()=>openTool('analysis');
  $('agent-tools-dialog').addEventListener('close',()=>{state.tab='chat'});
  $('open-chats').onclick=()=>{$('mobile-chats').append($('agent-sidebar'));$('mobile-chats').showModal()};$('close-chats').onclick=closeChats;
  $('mobile-chats').addEventListener('close',()=>{closeMenu();document.body.append($('chat-actions-menu'));$('sidebar-slot').append($('agent-sidebar'));$('open-chats').focus()});
  $('mobile-chats').addEventListener('click',event=>{if(event.target===$('mobile-chats')&&event.clientX>$('mobile-chats').getBoundingClientRect().right)closeChats()});
  $('dismiss-feedback').onclick=()=>{$('agent-feedback').hidden=true};
  $('session-list').addEventListener('scroll',closeMenu);
  document.addEventListener('click',event=>{if(!event.target.closest('#chat-actions-menu'))closeMenu()});
  document.addEventListener('keydown',event=>{if(event.key==='Escape'&&!$('chat-actions-menu').hidden){event.preventDefault();closeMenu();menuTrigger?.focus()}if(!$('chat-actions-menu').hidden&&['ArrowDown','ArrowUp'].includes(event.key)){event.preventDefault();const buttons=[...$('chat-actions-menu').querySelectorAll('button:not(:disabled)')],index=buttons.indexOf(document.activeElement);buttons[(index+(event.key==='ArrowDown'?1:-1)+buttons.length)%buttons.length].focus()}});
  $('rename-chat').onclick=()=>{const item=menuTarget;closeMenu();$('rename-chat-dialog').dataset.id=item.id;$('chat-title-input').value=item.title;$('rename-error').hidden=true;$('rename-chat-dialog').showModal();$('chat-title-input').focus();$('chat-title-input').select()};
  $('rename-chat-form').onsubmit=async event=>{event.preventDefault();$('save-chat-title').disabled=true;$('rename-error').hidden=true;try{const id=$('rename-chat-dialog').dataset.id,record=await post('/api/agent/sessions/'+id+'/rename',{title:$('chat-title-input').value});if(state.session?.id===id){state.session.title=record.title;$('conversation-title').textContent=record.title}await refreshMetadata();$('rename-chat-dialog').close();feedback('Chat renamed.')}catch(error){$('rename-error').textContent=error.message;$('rename-error').hidden=false}finally{$('save-chat-title').disabled=false}};
  $('delete-chat').onclick=()=>{const item=menuTarget;closeMenu();$('delete-chat-dialog').dataset.id=item.id;$('delete-chat-name').textContent=item.title;$('delete-error').hidden=true;$('delete-chat-dialog').showModal()};
  $('confirm-delete-chat').onclick=async()=>{const id=$('delete-chat-dialog').dataset.id;$('confirm-delete-chat').disabled=true;try{await post('/api/agent/sessions/'+id+'/delete');write('draft:'+id,null);if(state.session?.id===id)newChat();await refreshMetadata();$('delete-chat-dialog').close();feedback('Chat deleted.');$('undo-chat').hidden=false;$('undo-chat').onclick=async()=>{try{await post('/api/agent/sessions/'+id+'/restore');await refreshMetadata();await loadSession(id);feedback('Chat restored.')}catch(error){feedback(error.message,true)}}}catch(error){$('delete-error').textContent=error.message;$('delete-error').hidden=false}finally{$('confirm-delete-chat').disabled=false}};
  $('chat-messages').addEventListener('scroll',()=>{$('jump-latest').hidden=$('chat-messages').scrollHeight-$('chat-messages').scrollTop-$('chat-messages').clientHeight<100});
  $('jump-latest').onclick=()=>{$('chat-messages').scrollTop=$('chat-messages').scrollHeight};
  const composer=$('chat-form');composer.addEventListener('dragover',event=>{if(event.dataTransfer.types.includes('Files')){event.preventDefault();composer.classList.add('composer-drag-over')}});composer.addEventListener('dragleave',()=>composer.classList.remove('composer-drag-over'));composer.addEventListener('drop',event=>{event.preventDefault();composer.classList.remove('composer-drag-over');if(event.dataTransfer.files.length)context.importFiles({target:{files:event.dataTransfer.files,value:''}})});
  window.addEventListener('beforeunload',saveDraft);
  return {renderSessions,updateContext,saveDraft,restoreDraft,rememberSession,lastSession:()=>read('selected'),closeChats,
    didSend(){write(draftKey(),null);$('chat-message').value=''},
    setMode(mode,{focus=true}={}){$('chat-mode').value=mode;updateMode();saveDraft();if(mode==='analysis'&&!$('chat-run').value)openRun();if(focus)$('chat-message').focus()}};
}
