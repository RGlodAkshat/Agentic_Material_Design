const $=id=>document.getElementById(id);

export function initFocusUI(){
  const body=document.body,feed=$('chat-messages'),header=$('agent-site-header');
  const narrow=()=>innerWidth<=860;
  const read=key=>{try{return localStorage.getItem('tpms-agent-layout:'+key)}catch{return null}};
  const write=(key,value)=>{try{localStorage.setItem('tpms-agent-layout:'+key,value)}catch{}};
  const oldOpen=$('open-chats').onclick,oldClose=$('close-chats').onclick;
  function sidebar(collapsed,persist=true){
    body.classList.toggle('chat-sidebar-collapsed',collapsed);
    $('sidebar-slot').inert=collapsed&&!narrow();
    $('open-chats').setAttribute('aria-expanded',String(!narrow()&&!collapsed));
    $('open-chats').title=narrow()||collapsed?'Show chat history':'Hide chat history';
    $('close-chats').setAttribute('aria-label',narrow()?'Close chat history':'Collapse chat history');
    if(persist)write('sidebar-collapsed',String(collapsed));
  }
  sidebar(read('sidebar-collapsed')==='true',false);
  $('open-chats').onclick=()=>{if(narrow()){oldOpen();$('open-chats').setAttribute('aria-expanded','true')}else sidebar(!body.classList.contains('chat-sidebar-collapsed'))};
  $('close-chats').onclick=()=>{if(narrow())oldClose();else{sidebar(true);$('open-chats').focus()}};
  $('mobile-chats').addEventListener('close',()=>{if(narrow())$('open-chats').setAttribute('aria-expanded','false')});
  window.addEventListener('resize',()=>sidebar(body.classList.contains('chat-sidebar-collapsed'),false));
  $('quick-new-chat').onclick=()=>$('new-session').click();

  // The compact chat heading remains visible even when institutional/navigation
  // chrome folds away. User wheel/touch movement, not streaming autoscroll,
  // controls reveal behaviour.
  let idle,overHeader=false,touchY=null,wheelTotal=0,lastDirection=0;
  function fold(hidden){
    body.classList.toggle('chat-header-folded',hidden);header.inert=hidden;
    $('toggle-site-header').setAttribute('aria-expanded',String(!hidden));
    const label=hidden?'Show workspace header':'Hide workspace header';
    $('toggle-site-header').setAttribute('aria-label',label);$('toggle-site-header').title=label;
  }
  function arm(){clearTimeout(idle);idle=setTimeout(()=>{if(!overHeader&&!header.contains(document.activeElement)&&!document.querySelector('dialog[open],:popover-open'))fold(true)},6500)}
  $('toggle-site-header').onclick=()=>{fold(!body.classList.contains('chat-header-folded'));arm()};
  header.addEventListener('pointerenter',()=>{overHeader=true;clearTimeout(idle)});
  header.addEventListener('pointerleave',()=>{overHeader=false;arm()});
  header.addEventListener('focusin',()=>clearTimeout(idle));header.addEventListener('focusout',arm);
  function reading(delta){
    if(Math.sign(delta)!==lastDirection)wheelTotal=0;
    lastDirection=Math.sign(delta);wheelTotal+=delta;
    if(wheelTotal>35){fold(true);wheelTotal=0}else if(wheelTotal< -25){fold(false);wheelTotal=0;arm()}
  }
  feed.addEventListener('wheel',event=>reading(event.deltaY),{passive:true});
  feed.addEventListener('touchstart',event=>{touchY=event.touches[0]?.clientY??null},{passive:true});
  feed.addEventListener('touchmove',event=>{const y=event.touches[0]?.clientY;if(touchY!==null&&y!==undefined){reading(touchY-y);touchY=y}},{passive:true});
  feed.addEventListener('keydown',event=>{if(['ArrowDown','PageDown','End'].includes(event.key))fold(true);if(['ArrowUp','PageUp','Home'].includes(event.key)){fold(false);arm()}});
  arm();

  const pairs=[['composer-context-toggle','composer-context-menu'],['composer-model-toggle','composer-model-menu'],['composer-study-toggle','composer-study-menu']];
  function place(trigger,popup){
    if(!popup.matches(':popover-open'))return;
    const rect=trigger.getBoundingClientRect(),width=popup.offsetWidth,height=popup.offsetHeight;
    popup.style.left=Math.max(12,Math.min(innerWidth-width-12,rect.left))+'px';
    popup.style.top=Math.max(12,rect.top-height-9)+'px';
  }
  for(const [triggerId,popupId] of pairs){
    const trigger=$(triggerId),popup=$(popupId);
    trigger.setAttribute('aria-haspopup','dialog');trigger.setAttribute('aria-expanded','false');
    popup.setAttribute('role','dialog');
    popup.addEventListener('toggle',()=>{
      const open=popup.matches(':popover-open');
      trigger.setAttribute('aria-expanded',String(open));place(trigger,popup);
      if(open){clearTimeout(idle);popup.querySelector('select,button')?.focus({preventScroll:true})}else arm();
    });
    popup.addEventListener('click',event=>{if(event.target.closest('#attach-files,#attach-run,#execution-limits'))popup.hidePopover()},true);
    popup.addEventListener('keydown',event=>{if(event.key==='Escape'){event.preventDefault();popup.hidePopover();trigger.focus()}});
  }
  for(const dialog of document.querySelectorAll('dialog'))dialog.addEventListener('close',arm);
  function sync(){
    const mode=$('chat-mode').selectedOptions[0]?.textContent||'Chat';
    $('composer-mode-label').textContent=mode;
    const model=$('agent-model').selectedOptions[0]?.textContent||'Model',effort=$('agent-effort').selectedOptions[0]?.textContent||'Auto';
    $('composer-model-label').textContent=model.split(' · ')[0];
    $('composer-model-toggle').title=model+' · '+effort;
    $('composer-model-toggle').setAttribute('aria-label','Model: '+model+'; effort: '+effort);
    const readOnly=$('execution-policy').disabled,auto=$('execution-policy').value==='run'&&!readOnly;
    $('composer-policy-label').textContent=readOnly?'Read only':auto?'Auto run':'Review';
    $('composer-study-toggle').dataset.policy=readOnly?'read':auto?'run':'review';
    $('composer-study-toggle').title=(readOnly?'Evidence only':auto?'Run within limits':'Review before running')+' · '+$('execution-limits').textContent;
    $('composer-study-toggle').setAttribute('aria-label','Simulation settings: '+$('composer-study-toggle').title);
    $('quick-new-chat').disabled=$('new-session').disabled;
    for(const [triggerId,popupId] of pairs)place($(triggerId),$(popupId));
  }
  for(const event of ['agent-model-updated','agent-mode-updated'])document.addEventListener(event,sync);
  for(const id of ['chat-mode','agent-model','agent-effort','execution-policy'])$(id).addEventListener('change',sync);
  const observer=new MutationObserver(sync);
  observer.observe($('execution-limits'),{childList:true,subtree:true});observer.observe($('execution-policy'),{attributes:true,attributeFilter:['disabled']});observer.observe($('new-session'),{attributes:true,attributeFilter:['disabled']});
  window.addEventListener('resize',()=>{for(const [triggerId,popupId] of pairs)place($(triggerId),$(popupId))});
  function sizeInput(){const input=$('chat-message');input.style.height='auto';input.style.height=Math.min(144,Math.max(42,input.scrollHeight))+'px'}
  $('chat-message').addEventListener('input',sizeInput);
  new MutationObserver(sizeInput).observe($('conversation-title'),{childList:true,subtree:true});
  document.addEventListener('submit',()=>requestAnimationFrame(sizeInput));
  sync();sizeInput();
}
