const effortLabels = {auto:'Auto effort',low:'Low effort',medium:'Medium effort',high:'High effort'};
const effortNotes = {
  auto:'Uses this model’s default thinking level.',
  low:'Uses less thinking for quicker replies to straightforward questions.',
  medium:'Balances reasoning and response time for analysis and comparisons.',
  high:'Allows more reasoning for complex questions. It can take longer and use more tokens.'
};
let models=[], storageKey='', initialized=false;
const $=id=>document.getElementById(id);

export function getModelSelection(){
  return {model:$('agent-model').value,effort:$('agent-effort').value};
}

export function selectedModelAvailable(){return models.find(item=>item.id===$('agent-model').value)?.available!==false}

export function llmLabel(selection){
  if(!selection)return 'Agent';
  const label=models.find(item=>item.id===selection.model)?.label||selection.model;
  const option=models.find(item=>item.id===selection.model);
  return label+' · '+(option?.effort_labels?.[selection.effort]||(selection.effort==='auto'?'Auto effort':selection.effort[0].toUpperCase()+selection.effort.slice(1)+' effort'));
}

export function initModelSettings(provider){
  if(initialized)return;
  initialized=true;
  models=provider.model_options||[];
  const modelSelect=$('agent-model'),effortSelect=$('agent-effort');
  if(!provider.configured||!models.length){
    modelSelect.disabled=effortSelect.disabled=true;
    $('agent-model-note').textContent=provider.message||'Restart the server to load response settings.';
    return;
  }
  storageKey='tpms-agent-llm:'+provider.project;
  let saved=null;
  try{saved=JSON.parse(localStorage.getItem(storageKey)||'null')}catch{}
  for(const item of models){
    const option=document.createElement('option');option.value=item.id;
    option.textContent=item.label+(item.available===false?' · Unavailable':'');option.title=item.available===false?item.availability_message:item.description;modelSelect.append(option);
  }
  const configured=models.find(item=>item.id===provider.model);
  const chosen=configured?.provider==='ollama'&&saved?.default_model!==provider.model?configured:models.find(item=>item.id===saved?.model)||configured||models[0];
  modelSelect.value=chosen.id;
  updateEfforts(saved?.model===chosen.id?saved.effort:provider.effort||'auto');
  modelSelect.onchange=()=>{updateEfforts(effortSelect.value);save()};
  effortSelect.onchange=save;
  describe();

  function updateEfforts(preferred){
    const current=models.find(item=>item.id===modelSelect.value);effortSelect.replaceChildren();
    for(const value of current.efforts){const option=document.createElement('option');option.value=value;option.textContent=current.effort_labels?.[value]||effortLabels[value]||value;effortSelect.append(option)}
    effortSelect.value=current.efforts.includes(preferred)?preferred:'auto';
  }
  function describe(){
    const current=models.find(item=>item.id===modelSelect.value),selection=getModelSelection();
    const note=current.effort_notes?.[selection.effort]||effortNotes[selection.effort];
    $('agent-model-note').textContent=(current.available===false?current.availability_message+' ':current.description+' ')+note+' Applies to the next message; running responses keep their settings.';
    modelSelect.title=current.description;effortSelect.title=note;
    $('agent-provider').textContent=llmLabel(selection)+(current.provider==='ollama'?' · Self-hosted Ollama':' · Vertex ADC');
    $('agent-provider-dot').classList.toggle('available',current.available!==false);
    const local=current.provider==='ollama';
    const research=$('chat-mode').querySelector('option[value="research"]');
    if(research)research.disabled=local;
    if(local&&$('chat-mode').value==='research')$('chat-mode').value='chat';
    const privacy=$('agent-privacy-note');
    if(privacy)privacy.textContent=local?'Runs on the website host. Attach files or saved runs; web research unavailable.':'Selected context is sent to Gemini through Vertex ADC.';
    document.dispatchEvent(new Event('agent-model-updated'));
  }
  function save(){
    try{localStorage.setItem(storageKey,JSON.stringify({...getModelSelection(),default_model:provider.model}))}catch{}
    describe();
  }
}
