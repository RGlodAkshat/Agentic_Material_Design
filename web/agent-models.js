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

export function llmLabel(selection){
  if(!selection)return 'Gemini';
  const label=models.find(item=>item.id===selection.model)?.label||selection.model;
  return label+' · '+(selection.effort==='auto'?'Auto effort':selection.effort[0].toUpperCase()+selection.effort.slice(1)+' effort');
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
    option.textContent=item.label;option.title=item.default?'Configured default: '+item.label:item.description;modelSelect.append(option);
  }
  const chosen=models.find(item=>item.id===saved?.model)||models.find(item=>item.id===provider.model)||models[0];
  modelSelect.value=chosen.id;
  updateEfforts(saved?.model===chosen.id?saved.effort:provider.effort||'auto');
  modelSelect.onchange=()=>{updateEfforts(effortSelect.value);save()};
  effortSelect.onchange=save;
  describe();

  function updateEfforts(preferred){
    const current=models.find(item=>item.id===modelSelect.value);effortSelect.replaceChildren();
    for(const value of current.efforts){const option=document.createElement('option');option.value=value;option.textContent=effortLabels[value]||value;effortSelect.append(option)}
    effortSelect.value=current.efforts.includes(preferred)?preferred:'auto';
  }
  function describe(){
    const current=models.find(item=>item.id===modelSelect.value),selection=getModelSelection();
    $('agent-model-note').textContent=current.description+' '+effortNotes[selection.effort]+' Applies to the next chat or research request; running responses keep their settings.';
    modelSelect.title=current.description;effortSelect.title=effortNotes[selection.effort];
    $('agent-provider').textContent=llmLabel(selection)+' · Vertex ADC';
  }
  function save(){
    try{localStorage.setItem(storageKey,JSON.stringify(getModelSelection()))}catch{}
    describe();
  }
}
