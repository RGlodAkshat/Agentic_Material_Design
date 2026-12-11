// Isolated printing-export UI, shared by saved results and agent artifact cards.
const terminal = new Set(['completed', 'failed']);
async function request(url, body) {
  const controller=new AbortController(), timeout=setTimeout(()=>controller.abort(),15000);
  try {
    const response = await fetch(url, {...(body === undefined ? {} : {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(body)}),signal:controller.signal});
    const value = await response.json();
    if (!response.ok) throw new Error(value.error?.message || 'Printing export request failed');
    return value;
  } finally {clearTimeout(timeout);}
}
function duration(seconds) {
  const value=Math.max(0,Math.ceil(Number(seconds)||0));
  return value<60?`${value} s`:`${Math.floor(value/60)} min ${value%60} s`;
}
function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}
function safeLink(label, url) {
  const a = element('a', label, 'printing-link');
  if (typeof url === 'string' && /^\/api\/printing\/exports\/[a-f0-9]{24}\/[a-z_.-]+$/.test(url)) a.href = url;
  if (label.includes('↗')) {a.target='_blank';a.rel='noopener noreferrer';}
  return a;
}

export function mountPrintingCard(host, {runId, exportId=null, enabled=true, latest=false}={}) {
  const card = element('section', undefined, 'printing-card');
  card.setAttribute('aria-label', '3D printing geometry export');
  const heading = element('div', undefined, 'printing-heading');
  const titleBox = element('div');
  titleBox.append(element('p', 'MANUFACTURING EXPORT', 'printing-eyebrow'), element('h3', '3D printing package'));
  heading.append(titleBox, element('span', 'H2S · geometry', 'printing-badge'));
  const intro = element('p', 'Create a closed solid from this saved shell mesh. Includes STL, millimetre 3MF, previews, manufacturing report and exact source parameters.');
  const controls = element('div', undefined, 'printing-controls');
  const label = element('label', 'Installed nozzle ');
  const select = element('select');
  select.setAttribute('aria-label', 'H2S nozzle diameter');
  for (const value of [.2,.4,.6,.8]) { const opt=element('option',value+' mm');opt.value=value;select.append(opt); }
  select.value='0.4';
  label.append(select);
  const confirmation = element('label', undefined, 'printing-confirm');
  const check=element('input'); check.type='checkbox';
  confirmation.append(check, document.createTextNode(' Confirmed installed nozzle'));
  const button=element('button','Generate printing ZIP','printing-generate'); button.type='button';button.disabled=!enabled;
  controls.append(label,confirmation,button);
  const progress=element('progress');progress.max=100;progress.value=0;progress.hidden=true;progress.setAttribute('aria-label','Printing export stage progress');
  const status=element('p',enabled?'Generated on request. Original simulation files are retained.':'Prepare or complete a saved mesh to enable export.','printing-status');
  status.setAttribute('role','status');status.setAttribute('aria-live','polite');
  const activity=element('div',undefined,'printing-activity');activity.hidden=true;
  const pulse=element('span',undefined,'printing-pulse');pulse.setAttribute('aria-hidden','true');
  const clockText=element('span');activity.append(pulse,clockText);
  const explanation=element('p',undefined,'printing-explanation');explanation.hidden=true;
  const steps=element('ol',undefined,'printing-steps');steps.setAttribute('aria-label','Printing export stages');steps.hidden=true;
  for(const name of ['Build solid','Check geometry','Create files','Package ZIP'])steps.append(element('li',name));
  const output=element('div',undefined,'printing-output');
  const detail=element('details');detail.append(element('summary','Checks, assumptions and export log'));const content=element('div');detail.append(content);detail.hidden=true;
  const foot=element('p','Geometry checks → Bambu Studio slicing review → trial print. Machine instructions and print settings are prepared in the slicer.','printing-footnote');
  card.append(heading,intro,controls,steps,progress,status,activity,explanation,output,detail,foot);host.append(card);
  let timer=null,disposed=false,key=exportId,inFlight=false,snapshot=null,receivedAt=0,connectionError=false;
  const clockTimer=setInterval(()=>{if(!card.isConnected){dispose();return;}renderClock();},1000);
  function dispose(){disposed=true;clearTimeout(timer);clearInterval(clockTimer);}
  function renderClock(){
    if(!snapshot)return;
    const busy=!terminal.has(snapshot.status), age=(Date.now()-receivedAt)/1000;
    const elapsed=(snapshot.timing?.elapsed_seconds??Math.max(0,(receivedAt-Date.parse(snapshot.created_at))/1000))+(busy?age:0);
    const last=(snapshot.timing?.last_activity_seconds??0)+(busy?age:0);
    let text=`${busy?'Elapsed':'Total export time'}: ${duration(elapsed)}`;
    if(busy){
      const eta=snapshot.activity?.eta_seconds;
      if(connectionError||last>15)text+=` · Waiting for an activity update (${duration(last)} since last update)`;
      else if(Number.isFinite(eta))text+=eta>age?` · Estimated audit remaining: ≈ ${duration(eta-age)}`:' · Audit estimate updating…';
      else text+=' · ETA: gathering progress data';
      text+=` · Last activity: ${duration(last)} ago`;
    }
    clockText.textContent=text;
    pulse.hidden=!busy;activity.classList.toggle('printing-waiting',busy&&(connectionError||last>15));
  }
  function render(value){
    snapshot=value;receivedAt=Date.now();connectionError=false;
    key=value.id;const busy=!terminal.has(value.status);
    button.disabled=busy||!enabled;select.disabled=check.disabled=busy;
    button.textContent=busy?'Creating package…':value.status==='completed'?'Regenerate / use current package':'Generate printing ZIP';
    progress.hidden=!busy;progress.value=value.progress_percent||0;
    status.textContent=value.status==='failed'?'Export failed: '+value.error:value.stage+(busy?' · '+Math.round(value.progress_percent||0)+'% of export stages':'');
    activity.hidden=false;steps.hidden=false;
    const stage=value.status==='completed'?4:value.status==='packaging'?(value.phase==='zip'?3:2):value.status==='validating'?1:0;
    [...steps.children].forEach((step,i)=>{step.classList.toggle('done',i<stage);step.classList.toggle('active',busy&&i===stage);});
    explanation.hidden=false;
    if(value.status==='failed')explanation.textContent='The export stopped. Your saved simulation is unchanged. You can retry with Generate printing ZIP.';
    else if(value.status==='completed')explanation.textContent='All export stages finished. Download the ZIP below.';
    else if(value.status==='validating')explanation.textContent=`Checking that solid faces do not cross each other. ${value.activity?.pairs_checked!=null?Number(value.activity.pairs_checked).toLocaleString()+' nearby face pairs examined. ':''}The ETA covers this audit; STL, 3MF, previews and ZIP generation follow.`;
    else if(value.status==='packaging')explanation.textContent='Writing the solid STL and 3MF, drawing previews, creating the lab report and compressing the download. Audit is complete; total-time ETA is unavailable.';
    else explanation.textContent='Building inner and outer walls and closing the cut edges from the saved shell mesh. No new simulation is running.';
    renderClock();
    output.replaceChildren();content.replaceChildren();detail.hidden=false;
    if(value.profile){select.value=String(value.profile.nozzle_diameter_mm);check.checked=Boolean(value.profile.nozzle_confirmed);}
    if(value.status==='completed'){
      output.append(safeLink('Download printing ZIP ↓',value.download_url),safeLink('Manufacturing report ↓',value.report_url),safeLink('Preview solid ↗',value.preview_url));
      const report=value.report;
      if(report){
        const values=element('p',`${report.outer_dimensions_mm.map(x=>Number(x).toFixed(3)).join(' × ')} mm · nominal wall ${Number(report.construction.nominal_thickness_mm).toFixed(4)} mm · estimated solid mass ${(report.solid_estimated_mass_kg*1000).toFixed(3)} g`,'printing-metrics');output.append(values);
        content.append(element('p',`Geometry: closed, oriented, one connected component. ${report.checks.triangle_count.toLocaleString()} triangles. Slicing: not performed. Trial print: unverified.`));
        const warnings=element('ul');for(const warning of report.warnings||[])warnings.append(element('li',warning));content.append(warnings);
      }
    }
    if(value.persistence_warning)content.append(element('p',value.persistence_warning,'printing-warning'));
    const log=element('ol');for(const event of value.events||[])log.append(element('li',(event.elapsed_seconds!=null?duration(event.elapsed_seconds)+' · ':'')+event.stage));content.append(log);
  }
  async function poll(){
    if(disposed||!card.isConnected)return;
    try{const value=await request('/api/printing/exports/'+key);if(disposed)return;render(value);if(!terminal.has(value.status))timer=setTimeout(poll,1000);}
    catch(error){if(disposed)return;connectionError=true;status.textContent='Cannot fetch export progress. Reconnecting automatically…';renderClock();timer=setTimeout(poll,2000);}
  }
  button.onclick=async()=>{
    if(inFlight)return;inFlight=true;button.disabled=true;clearTimeout(timer);status.textContent='Submitting printing export…';
    try{const value=await request('/api/runs/'+encodeURIComponent(runId)+'/printing-export',{nozzle_diameter_mm:Number(select.value),nozzle_confirmed:check.checked});if(disposed)return;render(value);if(!terminal.has(value.status))timer=setTimeout(poll,300);else await poll();}
    catch(error){if(!disposed){status.textContent=error.message;button.disabled=!enabled;}}
    finally{inFlight=false;}
  };
  if(key)timer=setTimeout(poll,0);
  else if(latest&&enabled)request('/api/runs/'+encodeURIComponent(runId)+'/printing-exports').then(value=>{if(!disposed&&value.exports?.length){key=value.exports[0].id;poll();}}).catch(error=>{if(!disposed)status.textContent=error.message;});
  return {element:card,dispose};
}

let resultCard=null;
export function renderPrintingExport(host,detail){
  resultCard?.dispose();host.replaceChildren();
  resultCard=mountPrintingCard(host,{runId:detail.id,enabled:['prepared','completed'].includes(detail.state?.status)&&Boolean(detail.artifacts?.mesh),latest:true});
}
