"""Offline, self-contained scientific result report using actual solver fields.

``write_report`` accepts the history/analysis contract from ``results.py``.
Mesh vertices use mm; triangle indices are zero-based. Animation frames contain
``time_s`` and ``displacement_mm`` with shape (frames, vertices, 3). Optional
``nodal_stress_mpa`` is an actual solver field with shape (frames, vertices),
not a force-derived estimate. Frames are shown individually without interpolating
unprovided deformations. HTML needs no network, server, plotting library or GPU.
"""

from __future__ import annotations

import html
import base64
import gzip
import json
from pathlib import Path

import numpy as np

from .results import loading_axis, normalize_history


ENERGY_LABELS = {
    "kinetic_energy_j": "Global kinetic energy", "internal_energy_j": "Global internal energy",
    "external_work_j": "Signed external work", "elastic_energy_j": "Derived recoverable IE − PW estimate",
    "plastic_energy_j": "Global plastic work", "friction_energy_j": "Self-contact friction only (excludes platen)",
    "contact_energy_j": "Global contact energy", "artificial_energy_j": "Global hourglass/artificial energy",
    "impactor_kinetic_energy_j": "Impactor kinetic energy (½mv²)", "accounted_balance_energy_j": "Source-accounted stored-energy total",
    "rotation_energy_j": "Global rotational energy", "spring_energy_j": "Global spring energy",
    "part_artificial_energy_j": "Specimen-part hourglass/artificial energy", "part_internal_energy_j": "Specimen-part internal energy",
    "part_plastic_energy_j": "Specimen-part plastic work", "elastic_contact_energy_j": "Global elastic contact energy",
    "part_kinetic_energy_j": "Specimen-part kinetic energy (excludes prescribed platen)",
    "global_friction_contact_energy_j": "Global frictional contact energy", "global_contact_damping_energy_j": "Global contact damping energy",
    "self_contact_elastic_energy_j": "Self-contact elastic energy", "self_contact_damping_energy_j": "Self-contact damping energy",
}


def _escape(value) -> str:
    return html.escape(str(value), quote=True)


def _number(value) -> str:
    return "Unavailable" if value is None else f"{value:.5g}"


def _plot(x, series, xlabel, ylabel) -> str:
    """SVG plot with labelled physical axes and no smoothing of sampled data."""
    if not series:
        return '<div class="empty">No solver history available for this plot.</div>'
    width, height = 700, 290
    left, right, top, bottom = 68, 20, 26, 62
    pw, ph = width - left - right, height - top - bottom
    ymin = min(0, min(float(np.min(y)) for _, y, _ in series))
    ymax = max(float(np.max(y)) for _, y, _ in series)
    if ymax <= ymin:
        ymax = ymin + 1
    xmin, xmax = float(np.min(x)), float(np.max(x))
    if xmax <= xmin:
        xmax = xmin + 1
    parts = [f'<svg viewBox="0 0 {width} {height}" role="img" aria-label="{_escape(ylabel)} versus {_escape(xlabel)}">']
    for i in range(5):
        a = i / 4
        sx, sy = left + pw * a, top + ph * (1 - a)
        parts.append(f'<path d="M{left},{sy}H{left + pw}" stroke="#dce3e8"/>')
        parts.append(f'<text x="{left - 8}" y="{sy + 4}" text-anchor="end">{_number(ymin + a * (ymax - ymin))}</text>')
        parts.append(f'<text x="{sx}" y="{top + ph + 20}" text-anchor="middle">{_number(xmin + a * (xmax - xmin))}</text>')
    parts.append(f'<path d="M{left},{top}V{top + ph}H{left + pw}" stroke="#7b8b98" fill="none"/>')
    for label, y, color in series:
        points = " ".join(f"{left + (float(a) - xmin) / (xmax - xmin) * pw:.2f},{top + ph - (float(b) - ymin) / (ymax - ymin) * ph:.2f}" for a, b in zip(x, y))
        parts.append(f'<polyline points="{points}" stroke="{color}" stroke-width="2" fill="none"><title>{_escape(label)}</title></polyline>')
    parts.append(f'<text x="{left + pw / 2}" y="{height - 8}" text-anchor="middle">{_escape(xlabel)}</text>')
    parts.append(f'<text transform="translate(14,{top + ph / 2}) rotate(-90)" text-anchor="middle">{_escape(ylabel)}</text></svg>')
    legend = "".join(f'<span><i style="background:{color}"></i>{_escape(label)}</span>' for label, _, color in series)
    return "".join(parts) + f'<div class="legend">{legend}</div>'


def _convergence_section(convergence, report_directory) -> str:
    """Render a recorded finite sensitivity comparison without broad claims.

    Uses verification.compare_impact_runs results in ``comparisons``. Optional
    explicit report links must resolve to existing HTML files inside this report's
    artifact directory; source run directory names never become links themselves.
    """
    if not isinstance(convergence, dict):
        return ""
    sections = ['<section class="card full"><h2>Recorded numerical sensitivity comparisons</h2>',
                f'<p>{_escape(convergence.get("scope", "Scope unspecified; see recorded evidence"))}</p>',
                '<p class="muted">A finite comparison checks these captured cases. It does not establish asymptotic mesh convergence or experimental agreement.</p>']
    report_directory = Path(report_directory).resolve()

    def case_label(comparison, prefix):
        name = Path(str(comparison.get(prefix + "_directory", "Unspecified"))).name
        href = comparison.get(prefix + "_report")
        if isinstance(href, str) and not Path(href).is_absolute() and ":" not in href:
            target = (report_directory / href).resolve()
            if target.is_relative_to(report_directory) and target.suffix.lower() == ".html" and target.is_file():
                return f'<a href="{_escape(href)}">{_escape(name)}</a>'
        return _escape(name)

    for comparison in convergence.get("comparisons", []):
        status = comparison.get("status", "unavailable")
        if status not in ("passed", "failed", "unavailable"):
            status = "unavailable"
        sections.append(f'<h3>{_escape(str(comparison.get("kind", "Comparison")).replace("_", " "))} <span class="badge {status}">{status}</span></h3>')
        sections.append(f'<p>Reference: {case_label(comparison, "reference")} · Candidate: {case_label(comparison, "candidate")} · Recorded window ends at {_number(comparison.get("comparison_end_s"))} s</p>')
        metrics = comparison.get("metrics", {})
        if metrics:
            sections.append('<table><thead><tr><th>Metric (named units)</th><th>Reference</th><th>Candidate</th><th>Relative difference</th></tr></thead><tbody>')
            for name, values in metrics.items():
                difference = values.get("relative_difference")
                difference_text = _number(difference * 100) + "%" if difference is not None else "Unavailable"
                sections.append(f'<tr><td>{_escape(name.replace("_", " "))}</td><td>{_number(values.get("reference"))}</td><td>{_number(values.get("candidate"))}</td><td>{difference_text}</td></tr>')
            sections.append('</tbody></table>')
        if comparison.get("checks"):
            sections.append('<table><thead><tr><th>Recorded acceptance check</th><th>Status</th><th>Value / limit (source units)</th></tr></thead><tbody>')
            for check in comparison["checks"]:
                flag = "unavailable" if check.get("passed") is None else "passed" if check["passed"] else "failed"
                value = check.get("value", check.get("relative_difference"))
                evidence = {k: v for k, v in check.items() if k not in ("name", "passed", "value", "limit", "relative_difference", "detail")}
                detail = check.get("detail", "") or (json.dumps(evidence) if evidence else "")
                value_text = _number(value) if value is not None else "Boolean check"
                limit_text = _number(check["limit"]) if check.get("limit") is not None else "Not applicable"
                sections.append(f'<tr><td>{_escape(check["name"].replace("_", " "))}<small>{_escape(detail)}</small></td><td><span class="badge {flag}">{flag}</span></td><td>{value_text} / {limit_text}</td></tr>')
            sections.append('</tbody></table>')
        if comparison.get("detail"):
            sections.append(f'<p>{_escape(comparison["detail"])}</p>')
        sections.append(f'<small>{_escape(comparison.get("limitations", "Finite numerical sensitivity screen only"))}</small>')
    sections.append('</section>')
    return "".join(sections)


def write_report(output_path, history, analysis, mesh_vertices_mm=None,
                 mesh_triangles=None, frames=None, metadata=None) -> Path:
    """Write a portable HTML artifact; absent fields remain visibly unavailable.

    Metadata is provenance, not proof: analysis quality gates are displayed
    unchanged. Deformation is always rendered at physical scale (1×). Rotating
    the camera changes only the view. All CSV/JSON exports contain recorded data.
    """
    h = normalize_history(history)
    meta = dict(metadata or {})
    axis = loading_axis(meta)
    geometry = meta.get("geometry", {})
    material = meta.get("material", {})
    material_name = material.get("name", "Material unspecified") if isinstance(material, dict) else str(material)
    material_model = material.get("model") if isinstance(material, dict) else None
    calibration = meta.get("material_calibration") or (material.get("calibration_status") if isinstance(material, dict) else None) or meta.get("material_status") or "assumed; not experimentally calibrated"
    energy_labels = dict(ENERGY_LABELS)
    if material_model == "linear_elastic":
        energy_labels["elastic_energy_j"] = "Derived recoverable energy (linear-elastic IE)"
    animation = None
    if frames is not None:
        if mesh_vertices_mm is None or mesh_triangles is None:
            raise ValueError("Animation requires mesh vertices and triangles")
        vertices = np.asarray(mesh_vertices_mm, dtype=float)
        triangles = np.asarray(mesh_triangles, dtype=int)
        times = np.asarray(frames["time_s"], dtype=float)
        displacement = np.asarray(frames["displacement_mm"], dtype=float)
        if vertices.ndim != 2 or vertices.shape[1] != 3 or not np.isfinite(vertices).all():
            raise ValueError("Mesh vertices must be finite (nodes, 3)")
        if triangles.ndim != 2 or triangles.shape[1] != 3 or not len(triangles) or triangles.min() < 0 or triangles.max() >= len(vertices):
            raise ValueError("Triangles must be nonempty zero-based (triangles, 3) indices")
        if times.ndim != 1 or not len(times) or not np.isfinite(times).all() or np.any(np.diff(times) <= 0):
            raise ValueError("Animation times must increase strictly")
        if displacement.shape != (len(times), len(vertices), 3) or not np.isfinite(displacement).all():
            raise ValueError("Animation requires actual finite displacement for every mesh node and frame")
        animation = {"vertices": vertices.tolist(), "triangles": triangles.tolist(),
                     "time_s": times.tolist(), "displacement_mm": displacement.tolist()}
        if frames.get("fixture_vertices_mm") is not None:
            fixture_vertices = np.asarray(frames["fixture_vertices_mm"], dtype=float)
            fixture_triangles = np.asarray(frames["fixture_triangles"], dtype=int)
            if fixture_vertices.ndim != 3 or fixture_vertices.shape[0] != len(times) or fixture_vertices.shape[2] != 3 or not np.isfinite(fixture_vertices).all():
                raise ValueError("Actual fixture points must be finite (frames, points, 3)")
            if fixture_triangles.ndim != 2 or fixture_triangles.shape[1] != 3 or fixture_triangles.min() < 0 or fixture_triangles.max() >= fixture_vertices.shape[1]:
                raise ValueError("Fixture triangles must reference actual zero-based fixture points")
            fixture_parts = np.asarray(frames.get("fixture_part_ids", [0] * len(fixture_triangles)), dtype=int)
            if fixture_parts.shape != (len(fixture_triangles),):
                raise ValueError("Fixture part IDs must align with fixture triangles")
            animation.update(fixture_vertices_mm=fixture_vertices.tolist(), fixture_triangles=fixture_triangles.tolist(), fixture_part_ids=fixture_parts.tolist())
        if frames.get("nodal_stress_mpa") is not None:
            stress = np.asarray(frames["nodal_stress_mpa"], dtype=float)
            if stress.shape != displacement.shape[:2] or not np.isfinite(stress).all():
                raise ValueError("Nodal stress must be finite (frames, nodes)")
            animation["nodal_stress_mpa"] = stress.tolist()
            animation["nodal_stress_label"] = str(frames.get("nodal_stress_label", "Actual solver nodal stress (MPa)"))

    time_ms = h["time_s"] * 1000
    blue, green, amber, red = "#176b9b", "#168c74", "#c58612", "#bf5353"
    force_series = [("Contact resultant", h["contact_force_n"], blue)]
    if "inertial_force_crosscheck_n" in analysis["traces"]:
        force_series.append(("m(g − dv/dt) cross-check", analysis["traces"]["inertial_force_crosscheck_n"], amber))
    force_plot = _plot(time_ms, force_series, "Time (ms)", "Force (N)")
    work_plot = _plot(h["platen_displacement_mm"], [("Contact force", h["contact_force_n"], blue)], "Platen compression (mm)", "Force (N)")
    energy_plot = _plot(time_ms, [(label, h[key], color) for key, label, color in
                                [("kinetic_energy_j", "Global kinetic", blue), ("internal_energy_j", "Global internal", green),
                                 ("external_work_j", "External work", amber)] if key in h], "Time (ms)", "Energy (J)")
    additional = [(energy_labels[key], h[key], color)
                  for key, color in [("elastic_energy_j", blue), ("plastic_energy_j", green),
                                     ("friction_energy_j", amber), ("contact_energy_j", red),
                                     ("artificial_energy_j", "#8b6fb5"), ("part_artificial_energy_j", "#bd3e91"),
                                     ("rotation_energy_j", "#637383"), ("spring_energy_j", "#796730"),
                                     ("self_contact_elastic_energy_j", "#3e819c"), ("self_contact_damping_energy_j", "#d25735"),
                                     ("impactor_kinetic_energy_j", "#1f4b65")] if key in h]
    extra_plot = _plot(time_ms, additional, "Time (ms)", "Reported energy component (J)")
    residual = analysis["traces"].get("energy_balance_residual_j")
    balance_plot = _plot(time_ms, [("Stored − initial − external work", residual, red)] if residual is not None else [],
                         "Time (ms)", "Energy balance residual (J)")
    displayed_metrics = analysis["metrics"]
    if analysis["test_type"] == "impact":
        compression_prefixes = ("compressive_modulus_", "work_to_50_", "terminal_engineering_strain",
                                "peak_engineering_stress_", "initial_stiffness_", "work_to_current_strain_")
        displayed_metrics = {key: value for key, value in displayed_metrics.items() if not key.startswith(compression_prefixes)}
    metric_rows = "".join(f'<tr><td>{_escape(key.replace("_", " "))}</td><td>{_number(value)}</td></tr>' for key, value in displayed_metrics.items())
    energy_rows = "".join(f'<tr><td>{_escape(energy_labels.get(key, key))}</td><td>{_number(item["initial"] if item else None)}</td><td>{_number(item["final"] if item else None)}</td><td>{_number(item["maximum"] if item else None)}</td></tr>' for key, item in analysis["energies"].items())
    def quality_value(check):
        value = check["value"]
        if not isinstance(value, dict):
            return _number(value)
        if check["name"] == "geometry_quality" and "node_count" in value and "triangle_count" in value:
            return f'{value["node_count"]:,} nodes<br>{value["triangle_count"]:,} triangles<small>Full audit in provenance</small>'
        return '<details><summary>View recorded check</summary><pre>' + _escape(json.dumps(value, indent=2)) + '</pre></details>'

    quality_rows = "".join(f'<tr><td>{_escape(c["name"].replace("_", " "))}<small>{_escape(c["detail"])}</small></td><td><span class="badge {c["status"]}">{c["status"]}</span></td><td>{quality_value(c)}</td></tr>' for c in analysis["checks"])
    notes = "".join(f'<li>{_escape(note)}</li>' for note in analysis["notes"])
    convergence_section = _convergence_section(meta.get("convergence"), Path(output_path).parent)
    topology = meta.get("structure", str(geometry.get("topology", "Gyroid")).capitalize())
    title = f'{topology} · {analysis["test_type"].replace("_", " ").capitalize()}'
    case_description = f"Loading axis {axis.upper()}"
    if geometry.get("dimensions_mm") is not None:
        case_description += " · Dimensions X × Y × Z: " + " × ".join(_number(float(v)) for v in geometry["dimensions_mm"]) + " mm"
    if material_model:
        case_description += " · Material model: " + material_model.replace("_", " ")
    raw_payload = json.dumps({"animation": animation, "history": {k: v.tolist() for k, v in h.items()},
                              "analysis": analysis, "metadata": meta}, allow_nan=False, separators=(",", ":"),
                             default=lambda v: v.item() if isinstance(v, np.generic) else str(v)).encode("utf-8")
    payload = json.dumps({"encoding": "gzip-base64", "data": base64.b64encode(gzip.compress(raw_payload, mtime=0)).decode("ascii")})
    animation_note = "Actual solver displacement frames · physical scale 1× · drag to rotate" if animation else "Deformation animation unavailable: actual solver field frames were not supplied."
    if animation and "fixture_vertices_mm" in animation:
        animation_note += " · translucent grey: actual solver-exported rigid planes (fixed support / guided moving platen); drawing extents are not physical block dimensions"
    stress_scope = meta.get("output_provenance", {}).get("stress_scope")
    if animation and "nodal_stress_mpa" in animation and stress_scope:
        animation_note += " · " + stress_scope
    document = '''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>__TITLE__</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#edf2f5;color:#173142;font:15px/1.5 system-ui,-apple-system,sans-serif}header{background:#102e40;color:white;padding:36px max(24px,calc((100vw - 1280px)/2));border-bottom:4px solid #23a58b}header p{color:#b7cedb;margin:8px 0}h1{font-size:32px;letter-spacing:-.7px;margin:8px 0}h2{font-size:18px;margin:0 0 12px}h3{font-size:15px}main{max-width:1328px;margin:auto;padding:24px}.grid{display:grid;grid-template-columns:1fr 1fr;gap:20px}.card{background:white;border:1px solid #dce5eb;border-radius:12px;padding:22px;margin-bottom:20px;min-width:0}.grid .card{margin-bottom:0}.full{grid-column:1/-1}.muted,small{color:#617987}small{display:block;margin-top:5px;font-size:12px}.kpis{display:grid;grid-template-columns:repeat(3,1fr);gap:18px;margin-bottom:22px}.kpi{padding:20px;background:white;border:1px solid #dce5eb;border-radius:10px}.kpi b{display:block;font-size:28px;font-weight:600}.kpi span{color:#617987;font-size:13px}.badge{display:inline-block;padding:4px 9px;border-radius:5px;background:#e5ebf0;font-size:12px;font-weight:650}.passed{background:#d9f4e9;color:#176b4a}.failed{background:#ffe5e4;color:#9f3333}.unavailable,.checks_incomplete{background:#fff0d2;color:#845e1b}.checks_failed{background:#ffe5e4;color:#9f3333}.checks_passed{background:#d9f4e9;color:#176b4a}.notice{background:#f4f8fa;border-left:3px solid #c58612;padding:12px 16px;margin-bottom:20px}svg{width:100%;display:block}svg text{font:11px system-ui;fill:#536978}.legend{display:flex;gap:18px;flex-wrap:wrap;font-size:12px}.legend i{width:14px;height:3px;display:inline-block;margin:0 6px 3px 0}table{width:100%;border-collapse:collapse;font-size:13px}td,th{text-align:left;padding:11px 8px;border-bottom:1px solid #e4ebef;vertical-align:top}td:last-child{text-align:right;font-variant-numeric:tabular-nums}th{color:#617987;font-weight:600}button,select{border:1px solid #bdced8;background:#fff;color:#173142;padding:8px 13px;border-radius:6px;cursor:pointer}button:hover{background:#edf4f7}canvas{width:100%;height:420px;display:block;background:#102e40;border-radius:8px;touch-action:none}.controls{display:flex;align-items:center;gap:12px;flex-wrap:wrap;margin-top:12px}input[type=range]{flex:1;min-width:120px;accent-color:#168c74}pre{overflow:auto;white-space:pre-wrap;background:#f4f8fa;padding:16px;font-size:12px}.empty{padding:40px;color:#617987}.exports{display:flex;gap:12px;margin-top:12px}footer{padding:24px 0;color:#617987;font-size:12px}@media(max-width:850px){.grid{grid-template-columns:1fr}.kpis{grid-template-columns:1fr}main{padding:16px}header{padding:25px 20px}h1{font-size:26px}canvas{height:350px}.card{padding:16px}td{word-break:break-word}}@media print{button,.controls{display:none}body{background:white}.card{break-inside:avoid}.grid{display:block}}
select{max-width:100%}
</style></head><body><header><p>LOCAL MATERIAL MECHANICS / V1</p><h1>__TITLE__</h1><p>__SOLVER__ · __MATERIAL__ · Abaqus-independent result artifact</p><p>__CASE__</p><span class="badge __STATUS__">__STATUSLABEL__</span></header><main>
<div class="notice"><strong>Numerical evidence, not experimental validation.</strong> Material calibration: __CALIBRATION__. Missing outputs stay unavailable. A passing energy screen alone does not verify the specimen or test.</div>
<div class="kpis"><div class="kpi"><span>Peak contact force</span><b>__PEAK__ N</b></div><div class="kpi"><span>Maximum platen compression</span><b>__DISPLACEMENT__ mm</b></div><div class="kpi"><span>Peak global internal energy</span><b>__INTERNAL__ J</b></div></div>
<div class="grid"><section class="card full"><h2>Deformation playback</h2><p class="muted">__ANIMATIONNOTE__</p><canvas id="scene" aria-label="Recorded specimen deformation"></canvas><div class="controls"><button id="play">Play</button><input id="frame" type="range" min="0" max="0" value="0" aria-label="Animation frame"><span id="stamp"></span><select id="field" aria-label="Mesh field"><option value="disp">Displacement magnitude (mm)</option></select></div><small id="fieldrange"></small></section>
<section class="card"><h2>Force history</h2>__FORCE__</section><section class="card"><h2>Force–displacement response</h2>__WORK__<small>Actual sampled path; enclosed work includes recoverable deformation and is not automatically dissipation.</small></section>
<section class="card"><h2>Global energy accounting</h2>__ENERGY__<small>Global internal energy can contain multiple contributions; separate components are not added again.</small></section><section class="card"><h2>Separately reported energy components</h2>__EXTRA__<small>Only components explicitly available from the solver are plotted.</small></section>
<section class="card full"><h2>Energy conservation residual</h2>__BALANCE__<small>Computed only when the source accounting and signed external work are available; see the quality gate for the exact balance terms.</small></section>
<section class="card full"><h2>Quality gates</h2><table><thead><tr><th>Check and interpretation</th><th>Status</th><th>Value</th></tr></thead><tbody>__QUALITY__</tbody></table></section>
__CONVERGENCE__
<section class="card"><h2>Measured simulation metrics</h2><table>__METRICS__</table></section><section class="card"><h2>Energy availability (J)</h2><table><thead><tr><th>Solver quantity</th><th>Initial</th><th>Final</th><th>Maximum</th></tr></thead><tbody>__ENERGYROWS__</tbody></table></section>
<section class="card full"><h2>Interpretation and provenance</h2><ul>__NOTES__</ul><details><summary>Case metadata and solver provenance</summary><pre>__META__</pre></details><div class="exports"><button id="csv">Download recorded histories CSV</button><button id="json">Download analysis JSON</button></div></section></div><footer>Offline artifact · recorded solver data · no AI optimisation · missing results are never synthesized</footer></main>
<script type="application/json" id="payload">__PAYLOAD__</script><script>
(async()=>{
const encoded=JSON.parse(document.getElementById('payload').textContent),bytes=Uint8Array.from(atob(encoded.data),c=>c.charCodeAt(0));
const decoded=await new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'))).text();
const data=JSON.parse(decoded),a=data.animation;
const canvas=document.getElementById('scene'),ctx=canvas.getContext('2d'),slider=document.getElementById('frame'),field=document.getElementById('field'),play=document.getElementById('play');
let frame=0,playing=false,yaw=.65,pitch=-.45,drag=null;
function download(name,text,type){const url=URL.createObjectURL(new Blob([text],{type})),link=document.createElement('a');link.href=url;link.download=name;link.click();setTimeout(()=>URL.revokeObjectURL(url),1000)}
document.getElementById('csv').onclick=()=>{const keys=Object.keys(data.history);download('history.csv',keys.join(',')+'\\n'+data.history.time_s.map((_,i)=>keys.map(k=>data.history[k][i]).join(',')).join('\\n'),'text/csv')};
document.getElementById('json').onclick=()=>download('analysis.json',JSON.stringify({analysis:data.analysis,metadata:data.metadata},null,2),'application/json');
function resize(){const r=canvas.getBoundingClientRect();canvas.width=r.width*devicePixelRatio;canvas.height=r.height*devicePixelRatio;draw()}
let centre=[0,0,0],radius=1,maxField=0,maxStress=0;
if(a){slider.max=a.time_s.length-1;for(let j=0;j<3;j++){let lo=Infinity,hi=-Infinity;for(const v of a.vertices){lo=Math.min(lo,v[j]);hi=Math.max(hi,v[j])}centre[j]=(lo+hi)/2;radius=Math.max(radius,hi-lo)}for(const ds of a.displacement_mm)for(const d of ds)maxField=Math.max(maxField,Math.hypot(...d));if(a.nodal_stress_mpa){for(const ss of a.nodal_stress_mpa)for(const s of ss)maxStress=Math.max(maxStress,Math.abs(s));const o=document.createElement('option');o.value='stress';o.textContent=a.nodal_stress_label||'Solver nodal stress (MPa)';field.append(o)}}else{play.disabled=true;slider.disabled=true;field.disabled=true}
function draw(){const w=canvas.width,h=canvas.height;ctx.clearRect(0,0,w,h);if(!a){ctx.fillStyle='#b7cedb';ctx.font=14*devicePixelRatio+'px system-ui';ctx.fillText('No actual solver frames supplied',24*devicePixelRatio,h/2);return}
const stress=field.value==='stress',ds=a.displacement_mm[frame],values=stress?a.nodal_stress_mpa[frame]:ds.map(d=>Math.hypot(...d));const vmax=stress?maxStress:maxField,colorMax=Math.max(vmax,1e-12);
const scale=Math.min(w,h)*.62/radius,cy=Math.cos(yaw),sy=Math.sin(yaw),cp=Math.cos(pitch),sp=Math.sin(pitch);
function project(v){const x=v[0]-centre[0],y=v[1]-centre[1],z=v[2]-centre[2],xx=cy*x-sy*y,yy=sy*x+cy*y,zz=cp*z-sp*yy,depth=sp*z+cp*yy;return [w/2+xx*scale,h/2-zz*scale,depth]}
const deformed=a.vertices.map((v,i)=>v.map((c,j)=>c+ds[i][j])),points=deformed.map(project);
const faces=a.triangles.map(tr=>({tr,points,depth:tr.reduce((s,i)=>s+points[i][2],0)/3,fixture:false}));
if(a.fixture_vertices_mm){const fp=a.fixture_vertices_mm[frame].map(project);a.fixture_triangles.forEach((tr,i)=>faces.push({tr,points:fp,depth:tr.reduce((s,j)=>s+fp[j][2],0)/3,fixture:true,part:a.fixture_part_ids[i]}))}
faces.sort((x,y)=>x.depth-y.depth);
for(const face of faces){const tr=face.tr,q=face.fixture?0:tr.reduce((s,i)=>s+Math.abs(values[i]),0)/3/colorMax;let light=1;if(!face.fixture){const p0=deformed[tr[0]],u=deformed[tr[1]].map((v,j)=>v-p0[j]),v=deformed[tr[2]].map((x,j)=>x-p0[j]),n=[u[1]*v[2]-u[2]*v[1],u[2]*v[0]-u[0]*v[2],u[0]*v[1]-u[1]*v[0]];light=Math.abs((.3*n[0]-.6*n[1]+.7*n[2])/Math.max(Math.hypot(...n)*Math.sqrt(.94),1e-12))}ctx.beginPath();for(let j=0;j<3;j++){const p=face.points[tr[j]];j?ctx.lineTo(p[0],p[1]):ctx.moveTo(p[0],p[1])}ctx.closePath();ctx.fillStyle=face.fixture?(face.part===2?'rgba(210,219,225,.30)':'rgba(163,179,191,.25)'):'hsl('+(210-q*175)+',65%,'+(31+light*25)+'%)';ctx.fill();ctx.strokeStyle=face.fixture?'rgba(231,239,244,.55)':'rgba(8,30,43,.20)';ctx.lineWidth=(face.fixture?1:.8)*devicePixelRatio;ctx.stroke()}
document.getElementById('stamp').textContent=(a.time_s[frame]*1000).toFixed(3)+' ms · frame '+(frame+1)+' / '+a.time_s.length;
document.getElementById('fieldrange').textContent=(stress?(a.nodal_stress_label||'Actual solver nodal stress magnitude'):'Actual displacement magnitude')+' · blue 0 → green → yellow '+vmax.toPrecision(4)+(stress?' MPa':' mm')+' · fixed scale across frames · true deformation scale 1×';slider.value=frame}
slider.oninput=()=>{frame=Number(slider.value);draw()};field.onchange=draw;
let last=0;function tick(now){if(playing&&a&&now-last>100){frame=(frame+1)%a.time_s.length;last=now;draw()}requestAnimationFrame(tick)}
play.onclick=()=>{playing=!playing;play.textContent=playing?'Pause':'Play'};
canvas.onpointerdown=e=>{drag=[e.clientX,e.clientY];canvas.setPointerCapture(e.pointerId)};canvas.onpointerup=()=>drag=null;canvas.onpointercancel=()=>drag=null;canvas.onpointermove=e=>{if(drag){yaw+=(e.clientX-drag[0])*.008;pitch+=(e.clientY-drag[1])*.008;drag=[e.clientX,e.clientY];draw()}};
window.addEventListener('resize',resize);resize();requestAnimationFrame(tick);
})().catch(error=>{document.getElementById('stamp').textContent='Playback or data loading failed: '+error.message+'. Use a current Edge, Chrome, Firefox or Safari browser.';document.getElementById('play').disabled=true});
</script></body></html>'''
    replacements = {
        "TITLE": _escape(title), "SOLVER": _escape(meta.get("solver", "Solver provenance unavailable")),
        "MATERIAL": _escape(material_name), "CASE": _escape(case_description),
        "STATUS": _escape(analysis["numerical_status"]), "STATUSLABEL": _escape(analysis["numerical_status"].replace("_", " ")),
        "CALIBRATION": _escape(str(calibration).replace("_", " ")),
        "PEAK": _number(analysis["metrics"]["peak_contact_force_n"]),
        "DISPLACEMENT": _number(analysis["metrics"]["maximum_compression_mm"]),
        "INTERNAL": _number(analysis["metrics"]["peak_internal_energy_j"]),
        "ANIMATIONNOTE": _escape(animation_note), "FORCE": force_plot, "WORK": work_plot,
        "ENERGY": energy_plot, "EXTRA": extra_plot, "BALANCE": balance_plot, "QUALITY": quality_rows, "METRICS": metric_rows,
        "ENERGYROWS": energy_rows, "NOTES": notes, "CONVERGENCE": convergence_section, "META": _escape(json.dumps(meta, indent=2, default=str)),
        "PAYLOAD": payload,
    }
    for key, value in replacements.items():
        document = document.replace(f"__{key}__", value)
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(document, encoding="utf-8")
    return path
