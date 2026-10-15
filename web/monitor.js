// Live execution evidence. Progress comes from the backend, never a simulated timer.
import {workloadAdvice} from './preflight.js';
const human = value => String(value ?? '').replaceAll('_', ' ');
const finite = value => typeof value === 'number' && Number.isFinite(value);
const number = value => finite(value) ? new Intl.NumberFormat('en-IN', Number.isInteger(value) ? {maximumFractionDigits: 0} : {maximumSignificantDigits: 5}).format(value) : 'Not reported';
const duration = seconds => {
  if (!finite(seconds)) return 'Not reported';
  if (seconds < 60) return `${Math.round(seconds)} s`;
  const minutes = Math.floor(seconds / 60), remainder = Math.round(seconds % 60);
  return seconds < 3600 ? `${minutes} min ${remainder} s` : `${Math.floor(minutes / 60)} h ${minutes % 60} min`;
};
const stamp = value => {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? String(value || '') : date.toLocaleTimeString('en-IN', {hour12: false});
};
const clone = value => value ? JSON.parse(JSON.stringify(value)) : null;
const phaseIndex = phase => ({queued: 0, validating: 0, validated: 0, idle: 0, preparing: 1, prepared: 1, starter: 2, engine: 2, solving: 2, converting: 3, extracting: 3, completed: 3}[phase] ?? 0);
let instanceCount = 0;

export class RunMonitor {
  constructor(container, options = {}) {
    if (!container) throw Error('RunMonitor needs a container element');
    this.container = container;
    this.options = options;
    this.uid = `monitor-${++instanceCount}`;
    this.generation = 0;
    this.paused = false;
    this.destroyed = false;
    this.updateCount = 0;
    this.localEvents = [];
    this.selectedLog = 'activity';
    this.lastActivePhase = null;
    this.lastUpdate = null;
    this.follow = true;
    container.innerHTML = `
      <section class="monitor-card" aria-labelledby="${this.uid}-title">
        <div class="monitor-heading"><div><p class="monitor-eyebrow">LIVE WORKFLOW</p><h2 id="${this.uid}-title">Run progress</h2></div><span class="monitor-badge" data-monitor="status">Ready</span></div>
        <div class="monitor-phase-row"><p class="monitor-phase" data-monitor="phase" role="status" aria-live="polite">Start by validating your inputs.</p><strong class="monitor-percent" data-monitor="percent">—</strong></div>
        <div class="monitor-progress" data-monitor="progress" role="progressbar" aria-label="Current stage progress"><div class="monitor-progress-fill" data-monitor="fill"></div></div>
        <p class="monitor-progress-note" data-monitor="progress-note">Progress is shown when the current stage reports it.</p>
        <dl class="monitor-timing"><div><dt>Current stage elapsed</dt><dd data-monitor="elapsed">—</dd></div><div><dt>Engine ETA estimate</dt><dd data-monitor="eta">—</dd></div><div><dt>Recorded solver time</dt><dd data-monitor="solver-time">—</dd></div></dl>
        <p class="monitor-eta-note" data-monitor="eta-note">Engine estimates exclude conversion and reporting. Stage duration can vary.</p>
        <p class="monitor-workload-note" data-monitor="workload-note" hidden></p>
        <details class="monitor-workload"><summary>Why can this take time? Mesh & compute guidance</summary><dl class="preflight-details" data-monitor="workload-evidence"></dl><p>Explicit simulation advances through many tiny stable time steps. A short physical event can require minutes or hours of compute. Contact and deformation can reduce the stable step during a run. The estimates here use the latest recorded step and pace, so they can change.</p>${workloadAdvice()}</details>
        <div class="monitor-alert" data-monitor="alert" role="status" hidden></div>
        <details class="monitor-inputs" hidden><summary>Submitted inputs <span data-monitor="input-name">No active request</span></summary><dl class="monitor-input-summary" data-monitor="input-summary"></dl><details class="monitor-request"><summary>Full submitted JSON</summary><pre data-monitor="request">No request submitted.</pre></details></details>
        <details class="monitor-resolved" data-monitor="resolved" hidden><summary>Validated settings and warnings</summary><p>Resolved defaults, derived settings and warnings returned by the local validator.</p><pre data-monitor="resolved-json"></pre></details>
        <details class="monitor-details"><summary>Stage details</summary>        <ol class="monitor-stepper" aria-label="Simulation workflow">
          <li data-step="0"><span class="monitor-step-number">1</span><span>Inputs</span><small>Validate request</small></li>
          <li data-step="1"><span class="monitor-step-number">2</span><span>Mesh</span><small>Generate and audit</small></li>
          <li data-step="2"><span class="monitor-step-number">3</span><span>Solver</span><small>Native computation</small></li>
          <li data-step="3"><span class="monitor-step-number">4</span><span>Results</span><small>Extract and report</small></li>
        </ol>
<div class="monitor-stage-results" aria-label="Available stage results" data-monitor="outputs"></div></details>
        <div class="monitor-terminal">
          <div class="monitor-terminal-toolbar"><label class="monitor-log-label" for="${this.uid}-source">Activity and logs</label><select id="${this.uid}-source" data-monitor="source" aria-label="Choose activity or native log"><option value="activity">Workflow activity</option></select><button type="button" class="monitor-pause" data-monitor="pause" aria-pressed="false">Pause reading</button><a class="monitor-log-download" data-monitor="download" hidden download>Download full log ↓</a></div>
          <p class="monitor-log-description" data-monitor="log-description">Lifecycle events and stage results will appear here.</p>
          <pre class="monitor-log" data-monitor="log" tabindex="0" aria-label="Execution activity log">No execution activity yet.</pre>
          <div class="monitor-terminal-footer"><label class="monitor-follow"><input type="checkbox" data-monitor="follow" checked> Auto-follow latest lines</label><span data-monitor="updates" role="status">Waiting for activity</span></div>
          <p class="monitor-read-note" data-monitor="read-note">Pause reading only freezes this log view; it does not pause or cancel a simulation.</p>
        </div>
      </section>`;
    this.el = Object.fromEntries([...container.querySelectorAll('[data-monitor]')].map(element => [element.dataset.monitor, element]));
    this.steps = [...container.querySelectorAll('[data-step]')];
    if(options.terminalElement) options.terminalElement.append(container.querySelector('.monitor-terminal'));
    this.el.source.addEventListener('change', () => { this.selectedLog = this.el.source.value; if (!this.paused) this.renderLog(); });
    this.el.follow.addEventListener('change', () => { this.follow = this.el.follow.checked; if (this.follow) this.el.log.scrollTop = this.el.log.scrollHeight; });
    this.el.pause.addEventListener('click', () => this.togglePaused());
    this.idle();
  }

  stop() {
    clearTimeout(this.timer);
    this.timer = null;
    this.abort?.abort();
    this.abort = null;
    this.generation += 1;
  }

  idle() {
    this.stop();
    this.id = null;
    this.snapshot = null;
    this.request = null;
    this.validationResult = null;
    this.action = null;
    this.localEvents = [];
    this.updateCount = 0;
    this.paused = false;
    this.el.source.disabled = false;
    this.terminal = false;
    this.selectedLog = 'activity';
    this.lastActivePhase = null;
    this.lastUpdate = null;
    this.render({status: 'idle', phase: 'idle', message: 'Start by validating your inputs.', percent: null, logs: [], events: [], outputs: {}});
    this.el.pause.disabled = true;
    this.el['progress-note'].textContent = 'Progress is shown when the current stage reports it.';
    return this;
  }

  validationStarted(request) {
    this.idle();
    this.request = clone(request);
    this.localEvents.push({time: new Date().toISOString(), stage: 'inputs', message: 'Validating submitted inputs with the local backend.'});
    this.render({status: 'validating', phase: 'validating', message: 'Validating input definitions and resolving settings', percent: null, logs: [], events: [], outputs: {}});
    return this;
  }

  validationComplete(result) {
    this.validationResult = clone(result);
    const warnings = Array.isArray(result?.warnings) ? result.warnings : [];
    this.localEvents.push({time: new Date().toISOString(), stage: 'inputs', message: 'Input validation completed. Resolved settings are available.'});
    for (const warning of warnings) this.localEvents.push({time: new Date().toISOString(), stage: 'inputs', message: `Note: ${warning}`});
    this.render({status: 'validated', phase: 'validated', message: 'Inputs validated. Prepare a mesh or run the simulation.', percent: 100, progress_label: 'Input validation complete', logs: [], events: [], outputs: {}});
    this.el['progress-note'].textContent = 'Validation finished. No mesh or mechanical response has been calculated yet.';
    if (warnings.length) this.alert(warnings.join('\n'), 'note');
    this.el.pause.disabled = true;
    return this;
  }

  error(message) {
    this.stop();
    this.paused = false;
    const text = typeof message === 'string' ? message : message?.message || 'The request could not be completed.';
    this.localEvents.push({time: new Date().toISOString(), stage: 'error', message: text});
    this.render({...this.snapshot, status: 'failed', phase: 'failed', message: 'The requested operation could not be completed', percent: null, error: {message: text}});
    this.terminal = true;
    this.el.pause.disabled = true;
    return this;
  }

  watch(id, {request = null, action = null} = {}) {
    this.stop();
    this.id = String(id);
    this.action = action;
    this.request = clone(request);
    this.validationResult = null;
    this.snapshot = null;
    this.paused = false;
    this.el.source.disabled = false;
    this.terminal = false;
    this.terminalNotified = false;
    this.updateCount = 0;
    this.lastSignature = null;
    this.lastUpdate = null;
    this.lastActivePhase = null;
    this.pollDelay = 1000;
    this.localEvents = [];
    this.selectedLog = 'activity';
    this.render({status: 'queued', phase: 'queued', message: 'Loading recorded execution progress…', percent: null, logs: [], events: [], outputs: {}});
    this.el.pause.disabled = false;
    this.poll(this.generation);
    return this;
  }

  async poll(generation) {
    if (this.destroyed || generation !== this.generation || !this.id) return;
    this.abort = new AbortController();
    try {
      const response = await fetch(`/api/runs/${encodeURIComponent(this.id)}/progress`, {signal: this.abort.signal, cache: 'no-store'});
      const snapshot = await response.json();
      if (response.status === 404) {
        this.pollDelay = 3000;
        throw Error('This server does not provide live monitoring yet. After any active simulation finishes, restart the local server to enable the new progress endpoint');
      }
      if (!response.ok) throw Error(snapshot.error?.message || `Progress request returned ${response.status}`);
      if (this.destroyed || generation !== this.generation) return;
      this.terminal = snapshot.status === 'completed' || snapshot.status === 'failed' || snapshot.status === 'cancelled' || (snapshot.status === 'prepared' && this.action !== 'run' && this.action !== 'solve');
      this.lastUpdate = new Date();
      this.pollDelay = 1000;
      const signature = JSON.stringify([snapshot.phase, snapshot.percent, snapshot.events, (snapshot.logs || []).map(log => [log.name, log.size_bytes]), snapshot.outputs]);
      if (signature !== this.lastSignature) { this.updateCount += 1; this.lastSignature = signature; }
      this.render(snapshot);
      this.el.pause.disabled = this.terminal && !this.paused;
      this.options.onSnapshot?.(snapshot);
      if (this.terminal && !this.terminalNotified) { this.terminalNotified = true; this.options.onTerminal?.(snapshot); }
    } catch (error) {
      if (error.name === 'AbortError' || this.destroyed || generation !== this.generation) return;
      this.alert(`Progress connection interrupted: ${error.message}. Retrying automatically; the native simulation may still be running.`, 'connection');
      this.el.updates.textContent = this.paused ? 'Terminal paused · progress connection interrupted' : this.lastUpdate ? `Last received ${stamp(this.lastUpdate)}` : 'Waiting for progress connection';
    } finally {
      if (!this.destroyed && !this.terminal && generation === this.generation) this.timer = setTimeout(() => this.poll(generation), this.pollDelay || 1000);
    }
  }

  togglePaused() {
    if ((this.terminal && !this.paused) || !this.id) return;
    this.paused = !this.paused;
    if (this.paused) {
      this.el.pause.textContent = 'Resume reading';
      this.el.pause.setAttribute('aria-pressed', 'true');
      this.el.source.disabled = true;
      this.el['read-note'].textContent = 'Terminal reading is paused. Progress and status continue updating; resume to show the latest logs.';
      this.el.updates.textContent = `Terminal paused${this.lastUpdate ? ` · progress received ${stamp(this.lastUpdate)}` : ''}`;
    } else {
      this.el.pause.textContent = 'Pause reading';
      this.el.pause.setAttribute('aria-pressed', 'false');
      this.el.source.disabled = false;
      this.el['read-note'].textContent = 'Pause reading only freezes this log view; it does not pause or cancel a simulation.';
      this.render(this.snapshot);
      this.el.pause.disabled = this.terminal;
    }
  }

  alert(message = '', kind = '') {
    this.el.alert.hidden = !message;
    this.el.alert.textContent = message;
    this.el.alert.className = `monitor-alert${kind ? ` monitor-alert-${kind}` : ''}`;
  }

  render(snapshot) {
    this.snapshot = snapshot;
    if (snapshot.request) this.request = clone(snapshot.request);
    const status = snapshot.status || 'idle', phase = snapshot.phase || status;
    this.container.dataset.monitorState = status;
    this.el.status.textContent = status === 'idle' ? 'Ready' : human(status);
    this.el.status.className = `monitor-badge monitor-badge-${status}`;
    this.el.phase.textContent = snapshot.message || human(phase);
    const percent = finite(snapshot.percent) ? Math.min(100, Math.max(0, snapshot.percent)) : null;
    this.el.percent.textContent = percent === null ? (status === 'cancelled' ? 'Cancelled' : status === 'failed' ? 'Stopped' : '—') : `${percent.toFixed(percent > 0 && percent < 1 ? 1 : 0)}%`;
    this.el.fill.style.width = percent === null ? '' : `${percent}%`;
    this.el.progress.classList.toggle('monitor-indeterminate', percent === null && !['idle', 'failed', 'cancelled'].includes(status));
    this.el.progress.classList.toggle('monitor-stopped', ['failed','cancelled'].includes(status));
    if (percent === null) {
      this.el.progress.removeAttribute('aria-valuenow');
      this.el.progress.setAttribute('aria-valuetext', status === 'cancelled' ? 'Execution cancelled' : status === 'failed' ? 'Execution stopped' : 'No measured percentage available');
    } else {
      this.el.progress.setAttribute('aria-valuemin', '0');
      this.el.progress.setAttribute('aria-valuemax', '100');
      this.el.progress.setAttribute('aria-valuenow', String(percent));
      this.el.progress.setAttribute('aria-valuetext', `${snapshot.progress_label || 'Current stage'}: ${number(percent)} percent`);
    }
    this.el['progress-note'].textContent = phase === 'engine' && percent !== null
      ? 'Percentage is reported physical solver time divided by the requested end time; it is not total wall-clock progress.'
      : status === 'prepared'
        ? (this.action === 'run' || this.action === 'solve' ? 'Mesh preparation complete. Waiting for the native solver stage to begin.' : 'Mesh and native solver input files are ready. Solve this prepared case to calculate a mechanical response.')
        : status === 'completed' ? 'Computation and extraction finished. Numerical acceptance is reported separately in the result checks.'
          : status === 'cancelled' ? 'Cancelled. Saved inputs and partial logs are retained in the archive.' : status === 'cancelling' ? 'Stopping this worker and its native processes. Please wait before starting a new case.' : status === 'failed' ? 'The operation stopped. Its saved stage outputs and diagnostic logs remain available.'
            : percent === null ? 'This stage does not report a measurable percentage. The indicator shows activity, not an estimated completion fraction.'
              : snapshot.progress_label || 'Current stage complete';
    this.el.elapsed.textContent = finite(snapshot.stage_elapsed_s) ? duration(snapshot.stage_elapsed_s) : '—';
    this.el.eta.textContent = finite(snapshot.eta_s) ? `≈ ${duration(snapshot.eta_s)}` : 'Not reported';
    const engine = snapshot.engine || {};
    this.el['solver-time'].textContent = finite(engine.simulated_time_s) ? `${number(engine.simulated_time_s)} / ${number(engine.target_time_s)} s` : 'Not reported';
    this.el['eta-note'].textContent = snapshot.eta_label || 'Engine estimates exclude conversion and reporting. Stage duration can vary.';
    const totalSteps = engine.time_step_s > 0 && engine.target_time_s > 0 ? Math.ceil(engine.target_time_s / engine.time_step_s) : null;
    const pace = engine.cycles > 0 && engine.engine_elapsed_s > 0 ? engine.engine_elapsed_s / engine.cycles * 1000 : null;
    const recorded = ['completed', 'cancelled', 'failed', 'cancelling'].includes(status);
    this.el['workload-note'].hidden = !totalSteps;
    this.el['workload-note'].textContent = totalSteps ? `${recorded ? 'Recorded' : 'Current'} stable step: ${number(engine.time_step_s * 1e9)} ns. At this step, the requested window needs about ${number(totalSteps)} integration steps${pace ? `; recorded pace is ${number(pace)} s per 1,000 steps` : ''}. A long ETA alone does not indicate an invalid setup.` : '';
    this.el['workload-evidence'].replaceChildren();
    const evidence = [
      ['Specimen mesh', `${number(snapshot.outputs?.node_count)} nodes / ${number(snapshot.outputs?.triangle_count)} shell triangles`],
      ['Recorded cycles', number(engine.cycles)],
      ['Stable step', engine.time_step_s > 0 ? `${number(engine.time_step_s * 1e9)} ns` : 'Available after the engine reports progress'],
      ['Steps for full window at this step', totalSteps ? number(totalSteps) : 'Not yet measurable'],
      ['Recorded compute per 1,000 steps', pace ? `${number(pace)} s` : 'Not yet measurable'],
      ['Compute backend', 'CPU / OpenMP; GPU is used for browser rendering when available']
    ];
    for (const [label, value] of evidence) {
      const row = document.createElement('div'), dt = document.createElement('dt'), dd = document.createElement('dd');
      dt.textContent = label; dd.textContent = value; row.append(dt, dd); this.el['workload-evidence'].append(row);
    }
    if (snapshot.error) this.alert(typeof snapshot.error === 'string' ? snapshot.error : snapshot.error.message || JSON.stringify(snapshot.error), 'error');
    else this.alert();
    const lastEvent = [...(snapshot.events || [])].reverse().find(event => event.stage && event.stage !== 'failed');
    const failurePhase = this.lastActivePhase || (lastEvent?.tool === 'anim_to_vtk' || lastEvent?.tool === 'th_to_csv' ? 'converting' : lastEvent?.stage) || 'validating';
    const current = phaseIndex(['failed','cancelled','cancelling'].includes(phase) ? failurePhase : phase);
    if (!['failed','cancelled','cancelling', 'idle', 'queued'].includes(phase)) this.lastActivePhase = phase;
    this.steps.forEach((step, index) => {
      const completed = status === 'completed' || index < current || (status === 'prepared' && index <= 1) || (status === 'validated' && index === 0);
      const active = status !== 'idle' && !['completed','cancelled'].includes(status) && !completed && index === current;
      step.classList.toggle('monitor-step-complete', completed);
      step.classList.toggle('monitor-step-active', active);
      step.classList.toggle('monitor-step-failed', status === 'failed' && index === current);
      if (active) step.setAttribute('aria-current', 'step'); else step.removeAttribute('aria-current');
    });
    this.renderInputs();
    this.renderOutputs(snapshot.outputs || {});
    this.el.source.disabled = this.paused;
    if (!this.paused) {
      this.renderSources();
      this.renderLog();
    }
    if (!this.paused) {
      this.el.pause.textContent = 'Pause reading';
      this.el.pause.setAttribute('aria-pressed', 'false');
      this.el['read-note'].textContent = this.terminal ? 'Final recorded state. Full saved logs remain available for download.' : 'Pause reading only freezes this log view; it does not pause or cancel a simulation.';
      this.el.updates.textContent = this.lastUpdate ? `${this.updateCount} content update${this.updateCount === 1 ? '' : 's'} · received ${stamp(this.lastUpdate)}` : 'Local workflow activity';
    } else {
      this.el.updates.textContent = `Terminal paused${this.lastUpdate ? ` · progress received ${stamp(this.lastUpdate)}` : ''}`;
      this.el['read-note'].textContent = this.terminal ? 'Execution finished. The terminal remains paused; resume to read its final recorded logs.' : 'Terminal reading is paused. Progress and status continue updating; resume to show the latest logs.';
    }
  }

  renderInputs() {
    this.el['input-name'].textContent = this.request?.name || 'No active request';
    this.el.request.textContent = this.request ? JSON.stringify(this.request, null, 2) : 'No request submitted.';
    this.el.resolved.hidden = !this.validationResult;
    this.el['resolved-json'].textContent = this.validationResult ? JSON.stringify(this.validationResult, null, 2) : '';
    this.el['input-summary'].replaceChildren();
    if (!this.request) return;
    const request = this.request, specimen = request.specimen || {}, material = request.material || {};
    const dimensions = specimen.dimensions_mm || (specimen.size_mm != null ? [specimen.size_mm, specimen.size_mm, specimen.size_mm] : null);
    const rows = [
      ['Procedure', human(request.test_type || 'impact')],
      ['Topology', human(specimen.topology || 'Backend default')],
      ['Loading axis', String(request.loading_axis || 'z').toUpperCase()],
      ['Dimensions', dimensions ? `${dimensions.map(number).join(' × ')} mm` : 'Backend default'],
      ['Material', material.name || human(material.id || 'Backend default')],
      ['Wall definition', finite(specimen.shell_wall_thickness_mm) ? `${number(specimen.shell_wall_thickness_mm)} mm thickness` : finite(specimen.relative_density) ? `${number(specimen.relative_density * 100)}% nominal density` : 'Backend default'],
      ['Sampling', finite(specimen.samples_per_cell) ? `${number(specimen.samples_per_cell)} intervals / cell` : finite(specimen.mesh_size_mm) ? `${number(specimen.mesh_size_mm)} mm grid target` : 'Backend default']
    ];
    if (request.test_type === 'compression') {
      const compression = request.compression || {};
      const loadingDuration = compression.loading_duration_s ?? compression.duration_s;
      rows.push(['Loading / hold', `${finite(loadingDuration) ? number(loadingDuration) + ' s' : 'Backend default'} / ${finite(compression.hold_duration_s) ? number(compression.hold_duration_s) + ' s' : 'Backend default'}`]);
    } else {
      const impact = request.impact || {};
      rows.push(['Impact mass / duration', `${number(impact.impactor_mass_kg)} kg / ${number(impact.duration_s)} s`]);
    }
    for (const [label, value] of rows) {
      const wrapper = document.createElement('div'), dt = document.createElement('dt'), dd = document.createElement('dd');
      dt.textContent = label; dd.textContent = value; wrapper.append(dt, dd); this.el['input-summary'].append(wrapper);
    }
  }

  renderOutputs(outputs) {
    const rows = [
      ['Mesh nodes', finite(outputs.node_count) ? number(outputs.node_count) : 'Pending'],
      ['Shell triangles', finite(outputs.triangle_count) ? number(outputs.triangle_count) : 'Pending'],
      ['Converted frames', outputs.vtk_files_written > 0 ? number(outputs.vtk_files_written) : 'Not available'],
      ['Normalized history', outputs.history_available ? 'CSV available' : 'Not available'],
      ['Offline report', outputs.report_available ? 'HTML available' : 'Not available']
    ];
    this.el.outputs.replaceChildren();
    for (const [label, value] of rows) {
      const cell = document.createElement('div'), heading = document.createElement('small'), detail = document.createElement('strong');
      cell.className = 'monitor-output'; heading.textContent = label; detail.textContent = value;
      cell.append(heading, detail); this.el.outputs.append(cell);
    }
  }

  renderSources() {
    const logs = this.snapshot.logs || [];
    const values = ['activity', ...logs.map(log => log.name)];
    if (!values.includes(this.selectedLog)) this.selectedLog = 'activity';
    const existing = [...this.el.source.options].map(option => option.value);
    if (JSON.stringify(existing) !== JSON.stringify(values)) {
      this.el.source.replaceChildren();
      for (const value of values) {
        const option = document.createElement('option'); option.value = value;
        option.textContent = value === 'activity' ? 'Workflow activity' : value;
        this.el.source.append(option);
      }
    }
    this.el.source.value = this.selectedLog;
  }

  renderLog() {
    const logs = this.snapshot?.logs || [], activity = this.selectedLog === 'activity';
    const log = logs.find(item => item.name === (activity ? 'events.jsonl' : this.selectedLog));
    const events = [...this.localEvents, ...(this.snapshot?.events || [])];
    const text = activity ? events.map(event => {
      const detail = Object.fromEntries(Object.entries(event).filter(([key]) => !['time', 'stage', 'message', 'kind'].includes(key)));
      return `[${stamp(event.time)}] ${human(event.stage || 'activity').toUpperCase()}  ${event.message || ''}${Object.keys(detail).length ? '\n    ' + JSON.stringify(detail) : ''}`;
    }).join('\n') : log?.text || '';
    const previousScroll = this.el.log.scrollTop;
    this.el.log.textContent = text || (this.snapshot?.status === 'completed' ? 'This saved result has no lifecycle event log. Inspect its recorded artifacts and available raw logs.' : this.snapshot?.status === 'prepared' ? 'The prepared mesh is ready. No recorded lifecycle messages are available for this saved case.' : 'Waiting for the next recorded event. Native output may be buffered; an unchanged log does not by itself mean the solver has stopped.');
    this.el.log.scrollTop = this.follow ? this.el.log.scrollHeight : previousScroll;
    this.el['log-description'].textContent = activity
      ? 'Recorded workflow events, including native tool starts, finishes and preserved stage outcomes. Raw stdout and stderr are selectable above.'
      : `Actual ${this.selectedLog} · ${number(log?.size_bytes)} bytes${log?.truncated ? ' · showing the bounded tail; download the full file for earlier lines' : ' · available file contents'}. Native tools may buffer their output.`;
    const expectedPrefix = this.id ? `/api/runs/${encodeURIComponent(this.id)}/artifacts/` : null;
    const safeDownload = expectedPrefix && typeof log?.download === 'string' && log.download.startsWith(expectedPrefix) && !log.download.slice(expectedPrefix.length).includes('/');
    this.el.download.hidden = !safeDownload;
    if (safeDownload) {
      this.el.download.href = log.download;
      this.el.download.download = log.name;
      this.el.download.textContent = activity ? 'Download full activity log ↓' : 'Download full log ↓';
    } else this.el.download.removeAttribute('href');
  }

  destroy() {
    this.stop();
    this.destroyed = true;
    this.container.replaceChildren();
  }
}
