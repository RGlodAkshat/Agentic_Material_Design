"""Build a two-page report from completed, preserved server evidence only.

Usage: python scripts/build_server_comparison_report.py results/server_comparison_20261018
This script never runs a solver, modifies inputs, or fits inputs to a reference.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from xml.sax.saxutils import escape

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from local_sim.literature_validation import compare_recorded_case, read_history


def save_json(path, data):
    path.write_text(json.dumps(data, indent=2, allow_nan=False), encoding="utf-8")


def timing_record(folder, detail, plan):
    native = folder / "native"
    execution = json.loads((native / "execution.json").read_text())
    events = [json.loads(line) for line in (native / "events.jsonl").read_text().splitlines() if line.strip()]
    def moment(event):
        return datetime.fromisoformat(event["time"])
    initial = next(e for e in events if e.get("stage") == "preparing")
    prepared = next(e for e in events if e.get("stage") == "prepared")
    complete = next(e for e in reversed(events) if e.get("stage") == "completed")
    tools = [e for e in events if e.get("kind") == "tool" and e.get("action") == "finished"]
    seconds = lambda name: sum(e["elapsed_s"] for e in tools if e.get("tool") == name)
    records = []
    sampling = folder / "resource_samples.jsonl"
    if sampling.exists():
        records = [json.loads(line) for line in sampling.read_text().splitlines() if line.strip()]
    samples = [x["engine_process"] for x in records if x.get("engine_process")]
    utilization = None
    if len(samples) > 1:
        a, b = samples[0], samples[-1]
        elapsed = b["process_elapsed_s"] - a["process_elapsed_s"]
        if elapsed > 0:
            utilization = 100 * (b["user_cpu_s"] + b["system_cpu_s"] - a["user_cpu_s"] - a["system_cpu_s"]) / elapsed
    engine = next(x for x in execution["runs"] if x["tool"] == "engine")
    engine_log = (native / "engine.log").read_text(errors="replace")
    cycle_match = re.search(r"TOTAL NUMBER OF CYCLES\s*:\s*(\d+)", engine_log)
    wall_match = re.search(r"ELAPSED TIME\s*=\s*([\d.]+)\s*s", engine_log)
    profile_text = engine_log.split("CUMULATIVE CPU TIME SUMMARY")[-1].split("MEMORY USAGE STATISTICS")[0]
    profile = {m.group(1).strip(): float(m.group(2)) for m in
               re.finditer(r"^\s*(.*?)\.{2,}:\s*([.\dEe+-]+)\s+[\d.]+\s*%", profile_text, re.M)}
    progress = json.loads((folder / "final_progress.json").read_text())
    engine_state = progress.get("engine") or {}
    checksums = {name: hashlib.sha256((native / name).read_bytes()).hexdigest()
                 for name in ("request.json", "case.json", "history.csv", "summary.json", "execution.json")}
    record = {
        "run_id": detail["id"], "name": detail["name"], "threads": execution["threads"],
        "target": execution["target"], "solver_release": execution["release"],
        "started_utc": initial["time"], "completed_utc": complete["time"],
        "preparation_s": (moment(prepared) - moment(initial)).total_seconds(),
        "starter_s": seconds("starter"), "engine_s": engine["elapsed_s"],
        "history_conversion_s": seconds("th_to_csv"), "animation_conversion_s": seconds("anim_to_vtk"),
        "total_job_s": (moment(complete) - moment(initial)).total_seconds(),
        "native_steps_reported": int(cycle_match.group(1)) if cycle_match else engine_state.get("cycles"),
        "native_engine_wall_s": float(wall_match.group(1)) if wall_match else None,
        "native_cpu_user_s_printed": profile.get("TOTAL"),
        "native_cpu_profile_s_printed": profile,
        "last_stable_time_step_s": engine_state.get("time_step_s"),
        "average_observed_cpu_percent": utilization,
        "resource_sample_count": len(samples),
        "first_resource_sample_utc": next((r["time_utc"] for r in records if r.get("engine_process")), None),
        "last_resource_sample_utc": next((r["time_utc"] for r in reversed(records) if r.get("engine_process")), None),
        "cumulative_process_cpu_s_at_last_sample": samples[-1]["user_cpu_s"] + samples[-1]["system_cpu_s"] if samples else None,
        "maximum_observed_rss_bytes": max((s["rss_bytes"] for s in samples), default=None),
        "resource_sampling_note": "Ten-second process samples begin after submission. CPU utilization and maximum RSS describe the observed window, not an exact full-run accounting or system-wide peak.",
        "source_request_sha256": checksums["request.json"], "artifact_sha256": checksums,
        "timing_scope": "Preparation-state timestamp through completion-state timestamp; excludes browser preflight, queueing before preparation, SSH transfers and PDF generation.",
        "execution_route": "Ordinary website Run simulation; no agent campaign timeout. The copied source-study protocol's 300-second runner budget belongs to the historical study, not this website job.",
        "solver_executable_sha256": {r["tool"]: r["executable_sha256"] for r in execution["runs"]},
        "comparison_rules": "Keep resolved geometry/material/loading, mesh, time-step scale, histories, frames, solver binaries and code fixed. Change only thread count; include output conversion in the separate end-to-end timing. One run is not a scaling study.",
    }
    record["other_processing_and_overhead_s"] = record["total_job_s"] - sum(record[k] for k in
        ("preparation_s", "starter_s", "engine_s", "history_conversion_s", "animation_conversion_s"))
    return record


def charts(folder, comparison, plan):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    history = read_history(folder / "native/history.csv")
    case = json.loads((folder / "native/case.json").read_text())
    loading = case["compression"]["loading_duration_s"]
    strain = .5 * (1 - (1 - history["platen_displacement_mm"] / 40)**2)
    stress = history["contact_force_n"] / 1600
    take = history["time_s"] <= loading
    expected = plan["reference"]["reference_modulus_mpa"]
    allowance = plan["reference"]["readout_uncertainty_mpa"]
    x = np.linspace(0, .003, 120)
    plt.rcParams.update({"font.size": 9, "axes.spines.top": False, "axes.spines.right": False})
    fig, axes = plt.subplots(1, 2, figsize=(10.2, 3.0), gridspec_kw={"width_ratios": [1.8, 1]})
    ax = axes[0]
    ax.plot(100*strain[take], stress[take], color="#176e77", lw=1.7, label="Server: recorded loading history")
    ax.plot(100*x, expected*x, "--", color="#ba7e23", lw=1.3, label="Published modulus x strain (constructed)")
    ax.fill_between(100*x, (expected-allowance)*x, (expected+allowance)*x, color="#ba7e23", alpha=.12)
    ax.axvspan(.05, .2, color="#176e77", alpha=.06)
    ax.set(xlabel="Compressive Green-Lagrange strain (%)", ylabel="Apparent stress (MPa)", title="Stiffness comparison; shaded fit window")
    ax.grid(alpha=.16);ax.legend(loc="upper left", fontsize=6.8, frameon=False)
    ax = axes[1]
    ax.errorbar([0], [expected/1000], yerr=[allowance/1000], fmt="o", color="#ba7e23", capsize=5)
    ax.scatter([1], [comparison["elastic_modulus_mpa"]/1000], color="#176e77", s=45)
    ax.set_xticks([0, 1], ["Published\nmarker", "Server\n48 samples/cell"])
    ax.set(ylabel="Apparent modulus (GPa)", title="Reference versus measured slope", ylim=(0, max(1.3,comparison["elastic_modulus_mpa"]/1000*1.2)))
    ax.grid(axis="y", alpha=.16)
    fig.tight_layout(pad=1.5)
    fig.savefig(folder/"comparison.png", dpi=220)
    fig.savefig(folder/"comparison.svg")
    plt.close(fig)


def report_pdf(folder, comparison, timing, detail, plan):
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Table, TableStyle, Spacer, Image, PageBreak
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    normal, bold = "Helvetica", "Helvetica-Bold"
    fonts = Path("C:/Windows/Fonts")
    if (fonts/"segoeui.ttf").exists():
        pdfmetrics.registerFont(TTFont("ReportSans", str(fonts/"segoeui.ttf")))
        pdfmetrics.registerFont(TTFont("ReportSansBold", str(fonts/"segoeuib.ttf")))
        from reportlab.pdfbase.pdfmetrics import registerFontFamily
        registerFontFamily("ReportSans", normal="ReportSans", bold="ReportSansBold")
        normal, bold = "ReportSans", "ReportSansBold"
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(name="BodySmall", fontName=normal, fontSize=10.0, leading=13.5, spaceAfter=5))
    styles.add(ParagraphStyle(name="TinyReport", fontName=normal, fontSize=8.3, leading=11.3, spaceAfter=4))
    styles.add(ParagraphStyle(name="SectionReport", fontName=bold, fontSize=11.2, leading=15, textColor=colors.HexColor("#173e65"), spaceBefore=9, spaceAfter=6))
    styles.add(ParagraphStyle(name="TitleReport", fontName=bold, fontSize=19, leading=23, textColor=colors.HexColor("#173e65"), spaceAfter=7))
    def para(text, kind="BodySmall"):
        return Paragraph(text, styles[kind])
    def table(rows, widths):
        items=[[para(escape(str(cell)),"TinyReport") for cell in row] for row in rows]
        t=Table(items,colWidths=widths,hAlign="LEFT")
        t.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,0),colors.HexColor("#edf3f8")),("LINEBELOW",(0,0),(-1,0),.6,colors.HexColor("#c8d6e4")),("LINEBELOW",(0,1),(-1,-1),.25,colors.HexColor("#dce5ed")),("VALIGN",(0,0),(-1,-1),"TOP"),("LEFTPADDING",(0,0),(-1,-1),7),("RIGHTPADDING",(0,0),(-1,-1),7),("TOPPADDING",(0,0),(-1,-1),5),("BOTTOMPADDING",(0,0),(-1,-1),3)]))
        return t
    width=A4[0]-78
    doc=SimpleDocTemplate(str(folder/"Gyroid_Server_Comparison_8_Threads.pdf"),pagesize=A4,rightMargin=39,leftMargin=39,topMargin=35,bottomMargin=35,title="Gyroid compression: eight-thread server comparison",author="Akshat Kumar | DDP - 1")
    e=comparison["elastic_modulus_mpa"]/1000;error=100*comparison["signed_relative_error"]
    word="below" if error<0 else "above"
    story=[]
    logo=ROOT/"web/iitb-logo.png"
    if logo.exists():story += [Image(str(logo),width=180,height=180*124/577,hAlign="LEFT"),Spacer(1,7)]
    story += [para("Gyroid compression: server comparison","TitleReport"),para("DDP - 1 · Akshat Kumar · 22B4513 · Supervisor: Prof. Alankar Alankar","TinyReport"),para("One detailed-mesh, eight-thread run submitted through the research website. Reference: Zimmerman et al., Scientific Reports 16, 5521 (2026), sample 7.")]
    story += [table([["Quantity","Published reference","This server run"],["Apparent elastic modulus","≈1.080 GPa (±0.100 GPa readout allowance)",f"{e:.6f} GPa"],["Signed difference","100 × (server/reference − 1)",f"{error:+.2f}%"]],[145,186,width-331])]
    story += [Spacer(1,7),para(f"<b>Measured outcome:</b> the server result is {abs(error):.2f}% {word} the digitised reference. "+("It falls within" if comparison['within_declared_literature_screen'] else "It falls outside")+" the predeclared ±20% comparison screen. This screen is an engineering choice, not the paper's uncertainty or a validation certificate.")]
    story += [Image(str(folder/"comparison.png"),width=width,height=width*3.0/10.2),para("Dashed line = published modulus multiplied by strain; it is <b>not a raw experimental curve</b>. The gold band shows figure-readout allowance, not a confidence interval. Teal is actual recorded simulation data.","TinyReport")]
    story += [para("Inputs fixed before submission","SectionReport"),table([["Item","Setting"],["Specimen / mesh","40 × 40 × 40 mm; Gyroid; 1 × 1 × 1 unit cells; 0.793 mm shell; 48 samples/cell"],["Audited geometry",f"{comparison['nodes']:,} nodes; {comparison['triangles']:,} triangular shells"],["Constituent material","Linear elastic; E = 112 GPa; ν = 0.34; density = 4,430 kg/m³"],["Loading / contact","0.3% terminal engineering strain (0.12 mm); 8 ms loading + 2 ms hold; platen friction 0.2; self-contact off"],["Integration / output","Stable-step scale 0.5; 2,000 history intervals; 30 animation intervals; eight CPU threads"]],[111,width-111])]
    story += [para("The 112 GPa input describes solid titanium; the ≈1.08 GPa target describes the porous structure. Density and Poisson ratio are modelling assumptions. The accelerated explicit loading is not the experimental strain rate.","TinyReport")]
    story += [PageBreak(),para("Numerical evidence and timing baseline","TitleReport")]
    status=[f"{c['name'].replace('_',' ')}: {c['status']}" for c in comparison['pipeline_checks']]
    kinetic=comparison.get('maximum_specimen_kinetic_to_internal_in_fit')
    checks=[["Check","Recorded result"],["Native solver",f"Completed; Starter and Engine exit 0; {timing['target']}; {timing['solver_release']}"],["Stiffness extraction",f"{comparison['fitted_samples']} recorded loading points; R² = {comparison['r_squared']:.6f}; Green-Lagrange strain 0.0005–0.002"],["Specimen kinetic / internal energy in fit",("Unavailable" if kinetic is None else f"Maximum {100*kinetic:.4f}% (predeclared limit 5%)")],["Pipeline numerical status",comparison['pipeline_numerical_status']],["Pipeline checks","; ".join(status)]]
    story += [table(checks,[155,width-155])]
    story += [para("Eight-thread benchmark record","SectionReport")]
    rss=timing.get('maximum_observed_rss_bytes');cpu=timing.get('average_observed_cpu_percent')
    seconds=lambda x:f"{x:.3f} s ({x/60:.2f} min)"
    rows=[["Phase / observation","Value"],["Preparation / Starter",f"{timing['preparation_s']:.3f} s / {timing['starter_s']:.3f} s"],["Engine wall time",seconds(timing['engine_s'])],["History / animation converters",f"{timing['history_conversion_s']:.3f} s / {timing['animation_conversion_s']:.3f} s"],["Other processing / overhead",f"{timing['other_processing_and_overhead_s']:.3f} s (derived residual)"],["Total server job wall time",seconds(timing['total_job_s'])],["Observed CPU / resident memory",f"{cpu:.1f}% CPU; {rss/2**20:.1f} MiB maximum sampled RSS; {timing['resource_sample_count']} samples" if cpu is not None and rss else "See resource_samples.jsonl"],["Stable time step / native increments",f"{timing['last_stable_time_step_s']*1e9:.4f} ns / {timing['native_steps_reported']:,}"],["Solver-reported CPU user time",f"{timing['native_cpu_user_s_printed']:,.0f} CPU s ({timing['native_cpu_user_s_printed']/3600:.2f} CPU h); printed precision"]]
    story += [table(rows,[190,width-190]),para("CPU/RSS observations cover the sampled window, not exact full-run accounting. Total job time includes preparation, solving and result processing; browser preflight, pre-preparation queueing, network transfer and PDF generation are excluded. CPU threads are logical execution threads, not GPUs.","TinyReport")]
    story += [para("Interpretation and limits","SectionReport"),para("This is a conditional comparison of <b>initial stiffness only</b>. The exact source STL/gyroid phase is unavailable; manufactured/bonded face plates are not reproduced by our guided contact planes. Our uniform thin-shell geometry and linear-elastic material differ from the source's solid-volume constitutive model. Reported nominal relative density is "+f"{comparison['reported_nominal_relative_density']:.4f}; our shell area × thickness / envelope volume is {comparison['estimated_shell_relative_density']:.4f}. "+"The reference is digitised, not raw test data. One refined run does not establish mesh/rate convergence, impact accuracy, strength or fracture survival.")]
    story += [para("Sources and reproducible evidence","SectionReport"),para('Zimmerman et al., “Investigating property-porosity relationships for micro-architected lattice structures.” <link href="https://doi.org/10.1038/s41598-026-35262-6" color="#176e77">doi:10.1038/s41598-026-35262-6</link>. Table 1: sample geometry; Figure 5a: digitised stiffness marker; Supplementary Table S1: constituent E = 112 GPa. The ±0.10 GPa allowance describes our readout precision.',"TinyReport")]
    story += [para("Run: <b>"+escape(detail['id'])+"</b> · <link href=\""+escape(plan['results_url'])+"\" color=\"#176e77\">Open saved website results</link><br/>Evidence: comparison.json, benchmark.json/CSV, plan.json, source records, native histories/logs/decks, execution hashes and resource_samples.jsonl. Future scaling comparisons must preserve all resolved inputs, output settings, mesh and solver binaries; vary only threads.","TinyReport")]
    def footer(canvas, document):
        canvas.saveState();canvas.setFont(normal,7);canvas.setFillColor(colors.HexColor("#6a7f92"));canvas.drawString(39,21,"DDP - 1 | Conditional literature comparison | Run "+detail['id']);canvas.drawRightString(A4[0]-39,21,str(document.page));canvas.restoreState()
    doc.build(story,onFirstPage=footer,onLaterPages=footer)


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('folder',type=Path);args=parser.parse_args();folder=args.folder.resolve()
    plan=json.loads((folder/'plan.json').read_text());submission=json.loads((folder/'submission.json').read_text());detail=json.loads((folder/'run_detail.json').read_text())
    if detail['state']['status']!='completed':raise SystemExit('A completed real run is required.')
    comparison=compare_recorded_case(folder/'native',plan['reference'],plan['protocol'])
    timing=timing_record(folder,detail,plan)
    assert timing['threads']==plan['solver_threads']==8
    plan['results_url']=submission['results_url']
    save_json(folder/'comparison.json',comparison);save_json(folder/'benchmark.json',timing)
    csv_row={k:v for k,v in timing.items() if not isinstance(v,(dict,list))}
    csv_row.update(nodes=comparison['nodes'],triangles=comparison['triangles'],elastic_modulus_mpa=comparison['elastic_modulus_mpa'])
    with (folder/'benchmark.csv').open('w',newline='',encoding='utf8') as f:
        writer=csv.DictWriter(f,fieldnames=csv_row.keys());writer.writeheader();writer.writerow(csv_row)
    charts(folder,comparison,plan);report_pdf(folder,comparison,timing,detail,plan)
    evidence={str(p.relative_to(folder)).replace('\\','/'):hashlib.sha256(p.read_bytes()).hexdigest()
              for p in sorted(folder.rglob('*')) if p.is_file() and p.name!='evidence_manifest.json'}
    save_json(folder/'evidence_manifest.json',evidence)
    from pypdf import PdfReader
    pdf=PdfReader(folder/'Gyroid_Server_Comparison_8_Threads.pdf')
    if len(pdf.pages)!=2:raise RuntimeError(f'Report requires two pages, generated {len(pdf.pages)}')
    print(json.dumps({'pdf':str(folder/'Gyroid_Server_Comparison_8_Threads.pdf'),'pages':len(pdf.pages),'modulus_gpa':comparison['elastic_modulus_mpa']/1000,'signed_difference_pct':100*comparison['signed_relative_error'],'engine_seconds':timing['engine_s'],'total_seconds':timing['total_job_s']},indent=2))


if __name__=='__main__':main()
