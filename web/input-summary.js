const readable = value => String(value ?? 'Default').replaceAll('_', ' ');
const number = value => value == null ? 'Default' : new Intl.NumberFormat('en', {maximumSignificantDigits: 7}).format(value);
const quantity = (value, unit) => value == null ? 'Default' : `${number(value)} ${unit}`;
const vector = (value, unit='') => Array.isArray(value) ? `${value.map(number).join(' × ')} ${unit}` : quantity(value, unit);

/** A human-readable record, with exact submitted JSON available on demand. */
export function renderInputSummary(container, request, {materials=[], onEditStep=null}={}) {
  container.replaceChildren();
  if (!request) { container.textContent = 'This run has no saved input definition.'; return; }
  const s=request.specimen||{}, m={...materials.find(item=>item.id===request.material?.id), ...request.material},
    impact=request.impact||{}, compression=request.compression||{}, contact=request.contact||{}, n=request.numerics||{};
  const sections = [
    ['Case & loading', [['Case name',request.name],['Procedure',request.test_type==='compression'?'Displacement-controlled compression':'Dynamic drop impact'],['Loading axis',(request.loading_axis||'z').toUpperCase()]]],
    ['Lattice geometry', [['Surface',readable(s.topology)],['Dimensions',vector(s.dimensions_mm||[s.size_mm,s.size_mm,s.size_mm],'mm')],['Cells per axis',vector(s.cells_per_axis)],['Wall',s.shell_wall_thickness_mm!=null?quantity(s.shell_wall_thickness_mm,'mm thick'):quantity(s.relative_density,'relative density')],['Sampling',s.mesh_size_mm!=null?quantity(s.mesh_size_mm,'mm grid spacing'):quantity(s.samples_per_cell,'samples per cell')],['Phase',s.phase_radians?vector(s.phase_radians,'rad'):'Topology default']]],
    ['Material', [['Material',readable(m.name||m.id)],['Model',readable(m.model)],['Young’s modulus',quantity(m.youngs_modulus_mpa,'MPa')],['Density',quantity(m.density_kg_m3,'kg/m³')],['Poisson’s ratio',number(m.poissons_ratio)],...(m.plastic_curve?[['Plastic hardening',m.plastic_curve.map(row=>`${number(row[0])}, ${number(row[1])} MPa`).join('; ')]]:[])]],
    ['Test conditions', request.test_type==='compression'
      ? [['Target',compression.displacement_mm!=null?quantity(compression.displacement_mm,'mm travel'):quantity(compression.terminal_strain,'terminal strain')],['Loading duration',quantity(compression.loading_duration_s??compression.duration_s,'s')],['Hold duration',quantity(compression.hold_duration_s,'s')],['Platen mass',quantity(compression.platen_mass_kg,'kg')]]
      : [['Initial impact',impact.drop_height_mm!=null?quantity(impact.drop_height_mm,'mm equivalent drop'):quantity(impact.initial_velocity_mm_s,'mm/s initial speed')],['Impactor mass',quantity(impact.impactor_mass_kg,'kg')],['Clearance',quantity(impact.initial_gap_mm,'mm')],['Duration',quantity(impact.duration_s,'s')]]],
    ['Contact & integration', [['Platen friction',number(contact.platen_friction??request.friction_coefficient)],['Self-contact',contact.self_contact===false?'Disabled':'Enabled'],['Self-contact friction',number(contact.self_friction??request.friction_coefficient)],['Time-step scale',number(request.time_step_scale)],['Shell damping',number(n.shell_damping)],['Contact damping',number(n.contact_damping)],['History intervals',number(request.history_intervals)],['Animation intervals',number(request.animation_intervals)]]],
  ];
  const grid=document.createElement('div'); grid.className='input-summary-grid';
  sections.forEach(([title,rows],index)=>{
    const section=document.createElement('section'); section.className='input-summary-card';
    const header=document.createElement('div'); header.className='summary-heading';
    const heading=document.createElement('h3'); heading.textContent=title; header.append(heading);
    if(onEditStep){const edit=document.createElement('button');edit.type='button';edit.className='text-button';edit.textContent='Edit';edit.setAttribute('aria-label',`Edit ${title}`);edit.onclick=()=>onEditStep(index);header.append(edit)}
    section.append(header);const list=document.createElement('dl');
    rows.forEach(([label,value])=>{const row=document.createElement('div'),term=document.createElement('dt'),definition=document.createElement('dd');term.textContent=label;definition.textContent=value??'Default';row.append(term,definition);list.append(row)});
    section.append(list);grid.append(section);
  });container.append(grid);
  const details=document.createElement('details');details.className='summary-json';
  const summary=document.createElement('summary');summary.textContent='Exact submitted JSON';
  const pre=document.createElement('pre');pre.textContent=JSON.stringify(request,null,2);details.append(summary,pre);container.append(details);
}
