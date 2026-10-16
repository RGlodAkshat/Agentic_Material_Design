"""Curate completed validation evidence and reproducible scientific figures.

No new solver job, fitted constitutive law, or edited native history is created.
"""
from pathlib import Path
import argparse
from datetime import datetime, timezone
import hashlib
import json
import shutil
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from local_sim.benchmarks import read_benchmark_csv
from local_sim.literature_validation import read_history


def save(path, value):
    path.write_text(json.dumps(value, indent=2, allow_nan=False)+"\n", encoding="utf-8")


def copy_evidence(source, destination):
    destination.mkdir(parents=True, exist_ok=True)
    names = {"request.json", "case.json", "mesh.json", "metadata.json", "execution.json", "status.json", "summary.json", "history.csv", "report.html", "events.jsonl", "benchmark.json"}
    for path in sorted(source.iterdir()):
        if path.is_file() and (path.name in names or path.suffix in (".log", ".rad", ".out", ".csv")):
            shutil.copyfile(path, destination/path.name)


def export_figure(fig, destination, name):
    fig.savefig(destination/(name+".png"), dpi=180, bbox_inches="tight")
    fig.savefig(destination/(name+".svg"), bbox_inches="tight")
    plt.close(fig)


def reference_figures(directory, suite, destination):
    fig, axes = plt.subplots(2, 2, figsize=(12, 8), constrained_layout=True)
    for ax, item in zip(axes.flat, suite["cases"]):
        result, p = item["result"], item["specification"]
        raw = read_benchmark_csv(directory/item["id"]/result["raw_history"])
        if item["kind"] == "compression":
            key = next(k for k in raw if k.endswith("DZ"))
            displacement = -raw[key]
            key = next(k for k in raw if "Top wall" in k and k.endswith("FNZ"))
            force = -raw[key]
            # Use the benchmark's recorded force orientation if the converter uses
            # the wall reaction rather than specimen resultant sign.
            if np.median(force[-50:]) < 0:
                force = -force
            k = p["youngs_modulus_mpa"]*p["cube_length_mm"]
            ax.plot(displacement, force, color="#176b65", label="Recorded native FE")
            ax.plot([0, p["compression_mm"]], [0, k*p["compression_mm"]], "--", color="#a65a24", label="Independent EA/L reference")
            ax.set(xlabel="Compression (mm)", ylabel="Contact force (N)")
        elif item["kind"] == "impact":
            h = result["history"]
            t = np.asarray(h["time_s"])
            k = p["youngs_modulus_mpa"]*p["cube_length_mm"]
            omega = np.sqrt(k*1000/p["platen_mass_kg"])
            tau = t-p["initial_gap_mm"]/p["initial_velocity_mm_s"]
            oracle = np.where((tau>=0)&(tau<=np.pi/omega), k*p["initial_velocity_mm_s"]/omega*np.sin(omega*tau), 0)
            ax.plot(t*1000, h["force_n"], color="#176b65", label="Recorded native FE")
            ax.plot(t*1000, oracle, "--", color="#a65a24", label="Independent elastic collision")
            ax.set(xlabel="Time (ms)", ylabel="Contact force (N)")
        else:
            displacement = -np.mean([value for key, value in raw.items() if key.endswith("DZ")], axis=0)
            # Force output sign is fixed by the benchmark's prescribed direction.
            force = np.sum([value for key, value in raw.items() if key.endswith("REACZ")], axis=0)
            if np.median(force[-50:]) < 0:
                force = -force
            ax.plot(displacement, force*1e6, color="#176b65", label="Recorded native FE")
            k = result["metrics"]["analytical_tip_stiffness_n_mm"]
            ax.plot([0, p["tip_displacement_mm"]], [0, k*p["tip_displacement_mm"]*1e6], "--", color="#a65a24", label="Independent 3EI/L³ reference")
            ax.set(xlabel="Tip displacement (mm)", ylabel="Tip reaction (µN)")
        ax.set_title(item["id"].replace("_", " "), loc="left", fontsize=11)
        ax.grid(alpha=.18)
        ax.legend(fontsize=8, frameon=False)
    fig.suptitle("Fresh Windows solver verification against independent elastic mechanics", fontsize=14)
    export_figure(fig, destination, "analytical_comparisons")


def literature_figures(directory, study, destination):
    jobs = [job for job in study["jobs"] if job["role"] == "literature_comparison"]
    completed = [job for job in jobs if job["status"] == "completed"]
    fig, ax = plt.subplots(figsize=(10, 5), constrained_layout=True)
    x = np.arange(len(completed))
    measured = np.array([j["comparison"]["elastic_modulus_mpa"] for j in completed])/1000
    expected = np.array([j["comparison"]["reference_modulus_mpa"] for j in completed])/1000
    uncertainty = np.array([j["comparison"]["readout_uncertainty_mpa"] for j in completed])/1000
    ax.bar(x-.19, expected, .36, color="#c7975a", yerr=uncertainty, capsize=4, label="Published experimental marker (digitised ±0.10 GPa)")
    ax.bar(x+.19, measured, .36, color="#267a83", label="Our production shell model")
    for i, (a, b) in enumerate(zip(expected, measured)):
        ax.text(i-.19, a+uncertainty[i]+.05, f"{a:.2f}", ha="center", fontsize=9)
        ax.text(i+.19, b+.05, f"{b:.2f}", ha="center", fontsize=9)
    ax.set(xticks=x, xticklabels=["Sample "+str(j["published_sample"]) for j in completed], ylabel="Apparent elastic modulus (GPa)", title="Conditional literature comparison — geometry and boundary fidelity remain unresolved")
    ax.legend(frameon=False, fontsize=9, loc="upper left")
    ax.grid(axis="y", alpha=.18)
    export_figure(fig, destination, "experimental_moduli")
    fig, axes = plt.subplots(2, 2, figsize=(12, 8), constrained_layout=True)
    for ax, job in zip(axes.flat, jobs):
        ax.set_title("Published sample "+str(job["published_sample"]), loc="left")
        if job["status"] != "completed":
            ax.text(.1, .5, "No completed response\n"+job.get("error", {}).get("message", ""), transform=ax.transAxes)
            continue
        h = read_history(directory/job["id"]/"history.csv")
        t = h["time_s"]
        request = json.loads((directory/job["id"]/"request.json").read_text())
        use = t <= request["compression"]["duration_s"]
        strain = .5*(1-(1-h["platen_displacement_mm"]/40)**2)
        stress = h["contact_force_n"]/1600
        ax.plot(strain[use]*100, stress[use], color="#176b65", label="Actual FE loading history")
        reference = job["comparison"]["reference_modulus_mpa"]
        readout = job["comparison"]["readout_uncertainty_mpa"]
        xx = np.linspace(0, strain[use].max(), 150)
        ax.plot(xx*100, reference*xx, "--", color="#a65a24", label="Line = digitised modulus × strain")
        ax.fill_between(xx*100, (reference-readout)*xx, (reference+readout)*xx, color="#c7975a", alpha=.15)
        lo, hi = study["manifest"]["protocol"]["fit_green_lagrange_strain"]
        ax.axvspan(lo*100, hi*100, color="#267a83", alpha=.07, label="Predeclared fit interval")
        ax.set(xlabel="Compressive Green–Lagrange strain (%)", ylabel="Apparent stress (MPa)")
        ax.grid(alpha=.18)
        ax.legend(fontsize=7, frameon=False)
    fig.suptitle("Actual FE histories and modulus-equivalent reference lines (not raw experimental curves)", fontsize=13)
    export_figure(fig, destination, "elastic_response_comparisons")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw-root", type=Path, default=ROOT/"runs/validation_20261016")
    parser.add_argument("--output", type=Path, default=ROOT/"results/validation_20261016")
    args = parser.parse_args()
    raw, output = args.raw_root.resolve(), args.output.resolve()
    if output.exists() and any(output.iterdir()):
        parser.error("Preserve the existing publication; choose an empty output directory")
    output.mkdir(parents=True, exist_ok=True)
    suite = json.loads((raw/"references/suite.json").read_text())
    study = json.loads((raw/"literature/study.json").read_text())
    if len([j for j in study["jobs"] if j["role"] == "literature_comparison"]) != 4:
        raise ValueError("Publish all four planned comparisons, including failed ones")
    for item in suite["cases"]:
        copy_evidence(raw/"references"/item["id"], output/"references"/item["id"])
    for item in study["jobs"]:
        copy_evidence(raw/"literature"/item["id"], output/"literature"/item["id"])
    copy_evidence(raw/"phase_audit_12", output/"phase_audit_12")
    save(output/"reference_suite.json", suite)
    save(output/"literature_study.json", study)
    save(output/"protocol.json", study["manifest"])
    plots = output/"plots"
    plots.mkdir()
    plt.rcParams.update({"font.family": "DejaVu Sans", "axes.spines.top": False, "axes.spines.right": False, "savefig.facecolor": "white"})
    reference_figures(raw/"references", suite, plots)
    literature_figures(raw/"literature", study, plots)
    import csv
    with (output/"comparison.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(["case", "published_sample", "status", "reference_modulus_mpa", "readout_uncertainty_mpa", "simulated_modulus_mpa", "signed_error_percent", "shell_relative_density", "published_nominal_relative_density", "experimental_validation"])
        for job in study["jobs"]:
            if job["role"] == "literature_comparison":
                c = job.get("comparison", {})
                writer.writerow([job["id"], job["published_sample"], job["status"], c.get("reference_modulus_mpa"), c.get("readout_uncertainty_mpa"), c.get("elastic_modulus_mpa"), 100*c["signed_relative_error"] if c else None, c.get("estimated_shell_relative_density"), c.get("reported_nominal_relative_density"), False])
    files = {p.relative_to(output).as_posix(): {"sha256": hashlib.sha256(p.read_bytes()).hexdigest(), "bytes": p.stat().st_size}
             for p in sorted(output.rglob("*")) if p.is_file()}
    save(output/"evidence_manifest.json", {"algorithm": "SHA256", "files": files})
    bundle = output/"validation_evidence.zip"
    with zipfile.ZipFile(bundle, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for p in sorted(output.rglob("*")):
            if p.is_file() and p != bundle:
                archive.write(p, p.relative_to(output).as_posix())
    index = {"contract_version": 1, "date": "2026-10-16", "generated_utc": datetime.now(timezone.utc).isoformat(),
             "reference_suite": suite, "literature_study": study, "experimental_validation": False,
             "artifact_files": [*files, "evidence_manifest.json", bundle.name],
             "bundle": {"path": bundle.name, "sha256": hashlib.sha256(bundle.read_bytes()).hexdigest(), "bytes": bundle.stat().st_size},
             "evidence_manifest_sha256": hashlib.sha256((output/"evidence_manifest.json").read_bytes()).hexdigest(),
             "plots": [p.relative_to(output).as_posix() for p in sorted(plots.iterdir())]}
    save(output/"validation.json", index)
    print(json.dumps({"publication": str(output), "evidence_files": len(files), "bundle_bytes": bundle.stat().st_size,
                      "numerical_reference_passed": suite["passed"], "experimental_validation": False}), flush=True)


if __name__ == "__main__":
    main()
