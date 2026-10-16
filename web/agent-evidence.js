const NS='http://www.w3.org/2000/svg';
export const escapeText=value=>String(value??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const format=value=>typeof value==='number'&&Number.isFinite(value)?new Intl.NumberFormat('en',{maximumSignificantDigits:6}).format(value):'Unavailable';
const formatTick=value=>new Intl.NumberFormat('en',{maximumSignificantDigits:3}).format(value);
const node=(tag,attributes={},text='')=>{const result=document.createElementNS(NS,tag);for(const [name,value] of Object.entries(attributes))result.setAttribute(name,value);if(text)result.textContent=text;return result};
const palette=['#246b65','#b18749','#477c9a','#936e88','#a15c4b','#8c9856','#6b7b88','#bd9e70'];

export function comparisonHTML(data){
  const rows=data.metric_names.map(metric=>`<tr><th>${escapeText(metric)}</th>${data.runs.map(run=>`<td>${format(run.metrics[metric])}</td>`).join('')}</tr>`).join('');
  const differences=(data.input_differences||[]).map(item=>`<tr><th>${escapeText(item.field)}</th>${data.runs.map(run=>`<td>${escapeText(JSON.stringify(item.values[run.run_id])??'Missing')}</td>`).join('')}</tr>`).join('');
  const heads='<tr><th>Recorded quantity</th>'+data.runs.map(run=>`<th><a href="/results?run=${encodeURIComponent(run.run_id)}" target="_blank" rel="noopener">${escapeText(run.name)}</a><small>${escapeText(run.numerical_status||run.state.status)}</small></th>`).join('')+'</tr>';
  return `<h3>Metrics and comparison conditions</h3><p class="agent-source-note">${escapeText(data.scope)}</p>${warningsHTML(data.warnings)}<div class="agent-table-scroll"><table class="agent-case-table"><thead>${heads}</thead><tbody>${rows||'<tr><td>No finite response metrics</td></tr>'}</tbody></table></div><details><summary>All resolved input differences (${data.input_differences?.length||0})</summary><div class="agent-table-scroll"><table class="agent-case-table"><thead>${heads}</thead><tbody>${differences||'<tr><td>No resolved input differences</td></tr>'}</tbody></table></div></details>`;
}

export function diagnosisHTML(data){
  return `<h3>${escapeText(data.name)} · ${escapeText(data.status)}</h3><p class="agent-source-note">${escapeText(data.scope)} Current/last stage: ${escapeText(data.phase)}.</p>`+data.findings.map(item=>`<article class="agent-diagnosis-item"><h4>${escapeText(item.finding)}</h4><p>${escapeText(item.next_step)}</p><details><summary>Recorded evidence</summary><pre class="agent-json-view">${escapeText(JSON.stringify(item.evidence,null,2))}</pre></details></article>`).join('');
}

export function warningsHTML(warnings){return warnings?.length?'<div class="agent-campaign-notes">'+warnings.map(escapeText).join('<br>')+'</div>':''}

export function downloadArtifact(filename,value,type='application/json'){
  const link=document.createElement('a'),url=URL.createObjectURL(new Blob([value],{type}));link.href=url;link.download=filename;link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
}

export function drawEvidencePlot(container,data){
  container.replaceChildren();
  const host=container.parentElement;
  host.querySelector('.agent-plot-legend')?.remove();host.querySelector('.agent-plot-summary')?.remove();
  const curves=data.series,finite=curves.flatMap(curve=>curve.x.map((x,index)=>({x,y:curve.y[index]})).filter(point=>Number.isFinite(point.x)&&Number.isFinite(point.y)));
  if(!finite.length){container.textContent='No finite recorded pairs available.';return}
  const width=Math.max(240,container.clientWidth||800),height=container.clientHeight||390,left=74,right=width<480?12:24,top=24,bottom=53;
  const pw=width-left-right,ph=height-top-bottom;
  let xmin=Math.min(...finite.map(point=>point.x)),xmax=Math.max(...finite.map(point=>point.x));
  let ymin=Math.min(0,...finite.map(point=>point.y)),ymax=Math.max(0,...finite.map(point=>point.y));
  if(xmax===xmin)xmax=xmin+1;if(ymax===ymin)ymax=ymin+1;
  const timeScale=data.x_field==='time_s'&&xmax<1?1000:1,axisUnit=timeScale===1000?'ms':data.x_unit;
  const X=x=>left+(x-xmin)/(xmax-xmin)*pw,Y=y=>top+ph-(y-ymin)/(ymax-ymin)*ph;
  const svg=node('svg',{xmlns:NS,viewBox:`0 0 ${width} ${height}`,role:'img','aria-label':data.title});
  const intervals=width<480?2:4;
  for(let i=0;i<=intervals;i++){const q=i/intervals,y=top+ph*(1-q);svg.append(node('line',{x1:left,y1:y,x2:width-right,y2:y,stroke:'#e0e8ee','stroke-dasharray':'3 4'}),node('text',{x:left-9,y:y+4,'text-anchor':'end'},format(ymin+q*(ymax-ymin))),node('text',{x:left+pw*q,y:height-bottom+22,'text-anchor':'middle'},formatTick((xmin+q*(xmax-xmin))*timeScale)))}
  svg.append(node('text',{x:left+pw/2,y:height-5,'text-anchor':'middle'},`${data.x_label||data.x_field} (${axisUnit})`),node('text',{transform:`translate(15,${top+ph/2}) rotate(-90)`,'text-anchor':'middle'},data.y_unit));
  const groups=curves.map((curve,index)=>{const group=node('g');let segment=[];const flush=()=>{if(segment.length){if(data.chart_type==='scatter')for(const point of segment)group.append(node('circle',{cx:X(point.x),cy:Y(point.y),r:5,fill:palette[index%palette.length],opacity:.8}));else{group.append(node('polyline',{points:segment.map(point=>`${X(point.x)},${Y(point.y)}`).join(' '),fill:'none',stroke:palette[index%palette.length],'stroke-width':2}));if(segment.length===1)group.append(node('circle',{cx:X(segment[0].x),cy:Y(segment[0].y),r:3,fill:palette[index%palette.length]}))}segment=[]}};curve.x.forEach((x,i)=>{const y=curve.y[i];if(Number.isFinite(x)&&Number.isFinite(y))segment.push({x,y});else flush()});flush();svg.append(group);return group});
  const cursor=node('line',{x1:left,y1:top,x2:left,y2:top+ph,stroke:'#809bad','stroke-dasharray':'3 3',visibility:'hidden'}),overlay=node('rect',{x:left,y:top,width:pw,height:ph,fill:'transparent'});
  svg.append(cursor,overlay);const tooltip=document.createElement('div');tooltip.className='chart-tooltip hidden';container.append(svg,tooltip);
  const visible=curves.map(()=>true);
  overlay.onpointermove=event=>{const rect=svg.getBoundingClientRect(),target=xmin+((event.clientX-rect.left)/rect.width*width-left)/pw*(xmax-xmin);tooltip.replaceChildren();curves.forEach((curve,index)=>{if(!visible[index])return;let best=-1,error=Infinity;curve.x.forEach((x,i)=>{if(Number.isFinite(x)&&Number.isFinite(curve.y[i])&&Math.abs(x-target)<error){best=i;error=Math.abs(x-target)}});if(best>=0){const row=document.createElement('div');row.textContent=curve.label+': '+format(curve.y[best])+' '+data.y_unit+' at '+format(curve.x[best])+' '+data.x_unit;tooltip.append(row)}});const cursorX=Math.max(left,Math.min(width-right,X(target)));cursor.setAttribute('x1',cursorX);cursor.setAttribute('x2',cursorX);cursor.setAttribute('visibility','visible');tooltip.classList.remove('hidden');const cr=container.getBoundingClientRect();tooltip.style.left=Math.max(4,Math.min(cr.width-tooltip.offsetWidth-8,event.clientX-cr.left+12))+'px';tooltip.style.top=Math.max(4,event.clientY-cr.top-tooltip.offsetHeight-10)+'px'};
  overlay.onpointerleave=()=>{tooltip.classList.add('hidden');cursor.setAttribute('visibility','hidden')};
  overlay.setAttribute('tabindex','0');overlay.setAttribute('role','slider');overlay.setAttribute('aria-label','Inspect recorded samples with Left and Right arrows');overlay.setAttribute('aria-valuemin',xmin);overlay.setAttribute('aria-valuemax',xmax);
  const inspection=document.createElement('p');inspection.className='agent-source-note';inspection.setAttribute('aria-live','polite');let sampleIndex=0;const ticks=[...new Set(finite.map(point=>point.x))].sort((a,b)=>a-b);
  const inspect=()=>{const target=ticks[sampleIndex];overlay.setAttribute('aria-valuenow',target);inspection.textContent=curves.filter((curve,index)=>visible[index]).map(curve=>{let best=-1,error=Infinity;curve.x.forEach((x,index)=>{if(Number.isFinite(x)&&Number.isFinite(curve.y[index])&&Math.abs(x-target)<error){best=index;error=Math.abs(x-target)}});return best<0?curve.label+': unavailable':curve.label+': '+format(curve.y[best])+' '+data.y_unit+' at '+format(curve.x[best]*timeScale)+' '+axisUnit}).join(' · ');cursor.setAttribute('x1',X(target));cursor.setAttribute('x2',X(target));cursor.setAttribute('visibility','visible')};
  overlay.onfocus=inspect;overlay.onkeydown=event=>{if(!['ArrowLeft','ArrowRight','Home','End'].includes(event.key))return;event.preventDefault();sampleIndex=event.key==='Home'?0:event.key==='End'?ticks.length-1:Math.max(0,Math.min(ticks.length-1,sampleIndex+(event.key==='ArrowRight'?1:-1)));inspect()};
  const legend=document.createElement('div');legend.className='agent-plot-legend';
  curves.forEach((curve,index)=>{const button=document.createElement('button');button.type='button';button.className='agent-button';button.textContent=curve.label;button.style.borderLeft='3px solid '+palette[index%palette.length];button.setAttribute('aria-pressed','true');button.onclick=()=>{visible[index]=!visible[index];groups[index].setAttribute('visibility',visible[index]?'visible':'hidden');button.setAttribute('aria-pressed',String(visible[index]));button.style.opacity=visible[index]?'1':'.45'};legend.append(button)});
  container.after(legend);
  host.querySelector('.agent-plot-summary')?.remove();const summary=document.createElement('div');summary.className='agent-plot-summary';summary.innerHTML='<div class="agent-table-scroll"><table class="agent-case-table"><thead><tr><th>Curve</th><th>Minimum ('+escapeText(data.y_unit)+')</th><th>Maximum ('+escapeText(data.y_unit)+')</th></tr></thead><tbody>'+curves.map(curve=>{const measured=curve.y.filter(Number.isFinite),minimum=curve.statistics?.min??(measured.length?Math.min(...measured):null),maximum=curve.statistics?.max??(measured.length?Math.max(...measured):null);return '<tr><td>'+escapeText(curve.label)+'</td><td>'+format(minimum)+'</td><td>'+format(maximum)+'</td></tr>'}).join('')+'</tbody></table></div>';summary.append(inspection);legend.after(summary);
  for(const text of svg.querySelectorAll('text')){text.style.fill='#4e6276';text.style.fontFamily='Arial, sans-serif';text.style.fontSize='11px'}
}

export function exportPlotSVG(container,data){
  const original=container.querySelector('svg');if(!original)return;
  const svg=original.cloneNode(true),box=svg.getAttribute('viewBox').split(' ').map(Number),extra=26*data.series.length+38;
  svg.setAttribute('viewBox',`${box[0]} ${box[1]} ${box[2]} ${box[3]+extra}`);svg.setAttribute('xmlns',NS);
  svg.append(node('title',{},data.title||'Recorded numerical evidence'),node('desc',{},(data.scope||'Curves from recorded samples; see accompanying JSON for source data and numerical caveats.')+' '+(data.warnings||[]).join('; ')));
  data.series.forEach((curve,index)=>{const y=box[3]+20+index*26;svg.append(node('line',{x1:74,x2:98,y1:y-4,y2:y-4,stroke:palette[index%palette.length],'stroke-width':2}),node('text',{x:108,y,fill:'#31485f',style:'font:11px Arial, sans-serif'},curve.label))});
  return svg.outerHTML;
}

export function plotCSV(data){
  const cell=value=>{if(typeof value==='string'&&/^[=+@-]/.test(value))value="'"+value;return '"'+String(value??'').replaceAll('"','""')+'"'};
  return ['run_id,label,x_field,x_value,y_field,y_value'].concat(data.series.flatMap(curve=>curve.x.map((x,index)=>[curve.run_id||'',curve.label,data.x_field,x,curve.y_field||'score',curve.y[index]].map(cell).join(',')))).join('\n');
}
