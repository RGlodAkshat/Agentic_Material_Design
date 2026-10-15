// A read-only workload check: no native simulation is started here.
const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const finite = value => typeof value === 'number' && Number.isFinite(value);
const num = value => finite(value) ? new Intl.NumberFormat('en-IN', Number.isInteger(value) ? {maximumFractionDigits: 0} : {maximumSignificantDigits: 5}).format(value) : 'Unavailable';
const bytes = value => !finite(value) ? 'Unavailable' : value >= 1024 ** 3 ? `${num(value / 1024 ** 3)} GiB` : `${num(value / 1024 ** 2)} MiB`;
const minutes = value => value < 60 ? `${Math.round(value)} s` : `${Math.round(value / 60)} min`;

export function workloadAdvice() {
  return `<details class="workload-advice"><summary>Which mesh settings should I start with?</summary><p>These measured counts are for Gyroid with its default phase. They are practical starting points; the appropriate mesh still depends on your convergence requirements.</p><div class="preflight-table-scroll"><table><thead><tr><th>Purpose / specimen</th><th>Sampling</th><th>Nodes / triangles</th><th>CPU starting point</th></tr></thead><tbody><tr><td>Software setup check<br><small>20 mm cube, 1 cell per axis</small></td><td>6 per cell</td><td>236 / 368</td><td>1 thread</td></tr><tr><td>Full-specimen starting mesh<br><small>50 mm cube, 3 cells per axis</small></td><td>8 per cell</td><td>8,688 / 16,416</td><td>4 threads</td></tr><tr><td>Finer mesh<br><small>50 mm cube, 3 cells per axis</small></td><td>10 per cell</td><td>13,800 / 26,352</td><td>Measure at 4 threads</td></tr><tr><td>Substantial refinement<br><small>50 mm cube, 3 cells per axis</small></td><td>20 per cell</td><td>53,976 / 104,976</td><td>Benchmark before a long run</td></tr></tbody></table></div><p>The small setup case changes the physical specimen. For mesh comparisons, retain the required dimensions, cell counts, wall definition, material and loading. Lower sampling may reduce work but needs appropriate convergence evidence.</p><p>More triangles and smaller stable time steps can both increase cost. More CPU threads can add overhead on small meshes; these are starting points, not measured speed optima. The native solver uses CPU / OpenMP; the GPU renders the browser viewer.</p><a href="/guide/inputs#preflight" target="_blank" rel="noopener">Read the workload guide &nearr;</a></details>`;
}

export class PreflightReview {
  constructor(container, options = {}) {
    this.container = container;
    this.options = options;
    this.generation = 0;
    this.pending = false;
    this.ready = false;
    this.key = null;
  }

  clear() {
    this.generation++;
    this.abort?.abort();
    this.key = null;
    this.ready = false;
    this.pending = false;
    this.data = null;
    this.container.replaceChildren();
    this.options.onChange?.();
  }

  async ensure(request) {
    const data = await this.inspect(request);
    if (!data || this.key !== JSON.stringify(request) || !this.ready) throw Error('Complete the mesh and workload check before starting.');
    return data;
  }

  inspect(request, {force = false} = {}) {
    const key = JSON.stringify(request);
    if (!force && key === this.key && (this.pending || (this.ready && Date.now() - this.checkedAt < 30000))) return this.promise;
    this.abort?.abort();
    const generation = ++this.generation;
    const controller = this.abort = new AbortController();
    this.key = key;
    this.ready = false;
    this.pending = true;
    this.data = null;
    this.container.innerHTML = `<div class="preflight-card" aria-busy="true"><p class="eyebrow">BEFORE YOU RUN</p><h3>Checking mesh and workload</h3><p role="status">Sampling your selected geometry and reading available resources. No simulation is running.</p><div class="preflight-loading" role="progressbar" aria-label="Checking mesh; no measured percentage available"><span></span></div></div>`;
    this.options.onChange?.();
    this.promise = (async () => {
      try {
        let data;
        for (let attempt = 0; attempt < 6; attempt++) {
          const response = await fetch('/api/preflight', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({request}), signal:controller.signal});
          data = await response.json();
          if (response.status === 409 && attempt < 5) {
            await new Promise((resolve, reject) => {
              const abort = () => {clearTimeout(timer); reject(new DOMException('Aborted', 'AbortError'));};
              const timer = setTimeout(() => {controller.signal.removeEventListener('abort', abort); resolve();}, 400 * (attempt + 1));
              controller.signal.addEventListener('abort', abort, {once:true});
              if (controller.signal.aborted) abort();
            });
            continue;
          }
          if (!response.ok) throw Error(data.error?.message || `Workload check returned ${response.status}`);
          break;
        }
        if (generation !== this.generation) return null;
        this.data = data;
        this.ready = true;
        this.checkedAt = Date.now();
        this.render(data);
        return data;
      } catch (error) {
        if (generation !== this.generation || error.name === 'AbortError') return null;
        this.ready = false;
        this.data = null;
        this.container.innerHTML = `<div class="preflight-card preflight-error" role="status"><h3>Workload check could not finish</h3><p>${esc(error.message)}</p><p>Review the inputs or retry before preparing a mesh or starting the solver.</p><button type="button" data-preflight-retry>Retry check</button> <button type="button" data-preflight-edit>Edit mesh settings</button></div>`;
        this.container.querySelector('[data-preflight-retry]').onclick = () => this.inspect(request, {force:true});
        this.bindEdit();
        return null;
      } finally {
        if (generation === this.generation) {this.pending = false; this.options.onChange?.();}
      }
    })();
    return this.promise;
  }

  bindEdit() {
    this.container.querySelector('[data-preflight-edit]')?.addEventListener('click', () => this.options.onEdit?.(1));
  }

  render(data) {
    const {mesh:m, outputs:o, resources:r, resolved:c} = data;
    const risk = data.risk?.level || 'normal';
    const label = {normal:'No workload flags', caution:'Review workload', high:'High workload flags'}[risk] || 'Review workload';
    const warnings = data.warnings || [];
    const prior = data.previous_engine_measurement, pace = data.previous_engine_progress;
    const timing = prior ? `<div class="preflight-runtime"><strong>Previous matching run: ${minutes(prior.engine_elapsed_s)} in the engine.</strong><p>Measured with ${num(prior.threads)} CPU threads. Preparation, conversion and reporting add time; machine load and native step changes can affect the next run.</p><a href="/results?run=${encodeURIComponent(prior.run_id)}" target="_blank" rel="noopener">Inspect the matching record &nearr;</a></div>` : pace ? `<div class="preflight-runtime"><strong>Previous matching pace projects to about ${minutes(pace.projected_engine_total_s)} in the engine.</strong><p>A ${esc(pace.recorded_status)} run recorded ${num(pace.cycles)} steps over ${num(pace.engine_elapsed_s)} s of compute (${num(pace.coverage_fraction * 100)}% of the requested physical window), using ${num(pace.threads)} threads. This extrapolates earlier progress; it is not a current ETA. Contact, deformation and machine load can change it. Preparation and result conversion add time.</p><a href="/results?run=${encodeURIComponent(pace.run_id)}" target="_blank" rel="noopener">Inspect the recorded evidence &nearr;</a></div>` : `<p class="preflight-runtime">No matching timing measurement is available for these inputs and this thread count. A reliable ETA requires native solver progress; triangle count alone cannot predict it.</p>`;
    const metric = (title, value, note) => `<div><dt>${esc(title)}</dt><dd>${value}</dd><small>${esc(note)}</small></div>`;
    const detail = (title, value) => `<div><dt>${esc(title)}</dt><dd>${esc(value)}</dd></div>`;
    this.container.innerHTML = `<section class="preflight-card" aria-labelledby="preflight-title"><div class="preflight-heading"><div><p class="eyebrow">BEFORE YOU RUN</p><h3 id="preflight-title">Mesh & compute check</h3></div><span class="preflight-risk preflight-risk-${esc(risk)}">${esc(label)}</span></div><dl class="preflight-metrics">${metric('Specimen nodes', num(m.node_count), 'Exact sampled count')}${metric('Shell triangles', num(m.triangle_count), `${num(m.reference_triangle_ratio)} times the 8-sample comparison mesh`)}${metric('Requested animation frames', num(o.requested_frames), 'Intervals + 1; actual output can vary')}${metric('Bare animation numbers', bytes(o.animation_numeric_bytes), 'Excludes overhead; not peak RAM or total disk')}</dl><p class="preflight-audit">Counts use the production geometry sampler. Full mesh quality checks happen during preparation and can still reject a mesh.</p>${timing}${warnings.length ? `<ul class="preflight-warnings">${warnings.slice(0,2).map(w => `<li><strong>${esc(w.message)}</strong><p>${esc(w.recommendation)}</p></li>`).join('')}</ul>${warnings.length > 2 ? `<details class="preflight-extra"><summary>${warnings.length-2} more workload notes</summary><ul>${warnings.slice(2).map(w=>`<li>${esc(w.message)} ${esc(w.recommendation)}</li>`).join('')}</ul></details>` : ''}` : '<p class="preflight-audit">No heuristic resource thresholds were crossed. This does not guarantee a fast run or reserve memory.</p>'}<div class="preflight-actions"><button type="button" data-preflight-edit>Edit mesh settings</button><a href="/guide/inputs#preflight" target="_blank" rel="noopener">How to read this check &nearr;</a></div>${workloadAdvice()}<details class="preflight-extra"><summary>Compute, output budget & assumptions</summary><dl class="preflight-details">${detail('Sampling grid', `${m.grid_shape.join(' × ')} = ${num(m.grid_points)} points (${num(m.grid_guard_fraction*100)}% of ${num(m.max_grid_points)} guard)`)}${detail('Grid spacing X / Y / Z', `${m.sampling_spacing_mm.map(num).join(' / ')} mm`)}${detail('Shell degrees of freedom', `${num(m.approximate_shell_dofs)} before constraints; auxiliary nodes excluded`)}${detail('Through-thickness integration sites', num(m.through_thickness_integration_points))}${detail('Requested physical duration', `${num(c[c.test_type].duration_s)} s`)}${detail('Time-step scale', `${num(c.time_step_scale)}; actual stable step is determined by the native solver`)}${detail('Requested history records', num(o.requested_history_records))}${detail('Native compute', `${r.solver_compute}; ${num(r.solver_threads)} threads / ${num(r.logical_cores)} logical CPUs`)}${detail('Physical RAM available / total', `${bytes(r.memory_available_bytes)} / ${bytes(r.memory_total_bytes)}`)}${detail('Free disk on run volume', bytes(r.free_disk_bytes))}${detail('GPU role', r.gpu_role)}${detail('Resource snapshot', new Date(r.observed_at).toLocaleString())}</dl><p>${esc(o.animation_numeric_bytes_formula)}</p><ul>${(data.assumptions || []).map(note=>`<li>${esc(note)}</li>`).join('')}</ul></details><p class="sr-only" role="status">Workload check complete: ${num(m.node_count)} nodes and ${num(m.triangle_count)} triangles.</p></section>`;
    this.bindEdit();
  }
}
