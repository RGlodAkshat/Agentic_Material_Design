import {drawEvidencePlot, exportPlotSVG, downloadArtifact} from './agent-evidence.js';

const labels={time_s:'Time',contact_force_n:'Contact force',platen_displacement_mm:'Platen displacement',
  internal_energy_j:'Internal energy',kinetic_energy_j:'Kinetic energy',engineering_strain:'Engineering strain',
  engineering_stress_mpa:'Engineering stress'};
const label=field=>labels[field]||String(field||'Response').replaceAll('_',' ');
function unit(field){
  if(['engineering_strain','terminal_engineering_strain','restitution_coefficient_at_end'].includes(field))return 'dimensionless';
  if(field==='contact_impulse_ns')return 'N·s';
  for(const [suffix,value] of [['_j_kg','J/kg'],['_n_mm','N/mm'],['_j_mm3','J/mm³'],['_mm_s2','mm/s²'],['_mm_s','mm/s'],['_mpa','MPa'],['_kg','kg'],['_mm','mm'],['_n','N'],['_j','J'],['_s','s']])if(field?.endsWith(suffix))return value;
  return field||'Unknown unit';
}

export function chartData(artifact){
  if(artifact.kind==='comparison_plot')return {...artifact,x_label:label(artifact.x_field)};
  return {title:label(artifact.y_field)+' vs '+label(artifact.x_field),x_field:artifact.x_field,x_label:label(artifact.x_field),
    x_unit:unit(artifact.x_field),y_unit:unit(artifact.y_field),scope:artifact.data.scope,
    series:[{label:label(artifact.y_field),run_id:artifact.run_id,y_field:artifact.y_field,
      x:artifact.data.columns[artifact.x_field],y:artifact.data.columns[artifact.y_field],
      statistics:artifact.data.statistics?.[artifact.y_field]}]};
}

const charts=new Map();
function redraw(container){
  const record=charts.get(container);
  if(!record||!container.isConnected||!container.clientWidth)return;
  const width=container.clientWidth,height=container.clientHeight;
  if(record.width===width&&record.height===height)return;
  const hidden=[...container.parentElement.querySelectorAll('.agent-plot-legend button')].map(button=>button.getAttribute('aria-pressed')==='false');
  record.width=width;record.height=height;drawEvidencePlot(container,record.data);
  container.parentElement.querySelectorAll('.agent-plot-legend button').forEach((button,index)=>{if(hidden[index])button.click()});
}
const observer=new ResizeObserver(entries=>{for(const entry of entries)redraw(entry.target)});

export function disposeInlineCharts(root){
  for(const container of root.querySelectorAll('.inline-chart-canvas')){observer.unobserve(container);charts.delete(container)}
}

export function mountInlineChart(parent,artifact,onExpand){
  const data=chartData(artifact),figure=document.createElement('figure');
  figure.className='agent-inline-chart';figure.dataset.chartId=artifact.id;
  const caption=document.createElement('figcaption'),eyebrow=document.createElement('p'),title=document.createElement('h3');
  eyebrow.className='inline-chart-kicker';eyebrow.textContent=artifact.kind==='comparison_plot'?'Recorded comparison':'Recorded simulation';
  title.textContent=data.title;caption.append(eyebrow,title);figure.append(caption);
  if(artifact.warnings?.length){const warnings=document.createElement('p');warnings.className='agent-campaign-notes';warnings.textContent=artifact.warnings.join(' · ');figure.append(warnings)}
  const plot=document.createElement('div'),canvas=document.createElement('div');plot.className='inline-chart-plot';canvas.className='inline-chart-canvas';plot.append(canvas);figure.append(plot);
  const source=document.createElement('p');source.className='inline-chart-source';
  source.textContent=artifact.kind==='history_plot'
    ? `${artifact.data.displayed_rows.toLocaleString()} / ${artifact.data.recorded_rows.toLocaleString()} recorded rows displayed. Statistics use all recorded rows; displayed curves use selected recorded samples.`
    : artifact.scope||'Curves use recorded samples on each run’s native grid.';
  figure.append(source);
  const actions=document.createElement('div');actions.className='inline-chart-actions';
  for(const [text,action] of [['Expand chart',()=>onExpand(artifact)],
    ['Download SVG',()=>{const svg=exportPlotSVG(canvas,data);if(svg)downloadArtifact('recorded-chart.svg',svg,'image/svg+xml')}],
    ['Download data',()=>downloadArtifact('chart-evidence.json',JSON.stringify(artifact,null,2))]]){
    const button=document.createElement('button');button.type='button';button.className='agent-button';button.textContent=text;button.onclick=action;actions.append(button);
  }
  figure.append(actions);parent.append(figure);charts.set(canvas,{data});observer.observe(canvas);
  return figure;
}
