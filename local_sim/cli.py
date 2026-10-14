"""Reproducible local v1 commands. Run ``python -m local_sim --help``."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import os
import platform
import urllib.request
import zipfile
from pathlib import Path

from .deck import write_deck
from .extract import extract_outputs
from .geometry import generate_gyroid
from .report import write_report
from .results import analyze_history
from .solver import Solver


ROOT = Path(__file__).resolve().parent.parent
RELEASE = "latest-20261011"
PACKAGES = {
    "win64": "6d0ea8b43b68aa12f0a2787b339384a554978cbb65a5d3dbaf1e40598f02e7e6",
    "linuxa64": "ded9814e2460767353d591c89695ba1f76251291041943ab0ad73070a6c865f7",
    "linux64": "6cb419677ca36d73acb96218cc0cf5e4f7d50494d9c7812ba27935e3c0f8ec94",
}


def _save_json(path, value):
    Path(path).write_text(json.dumps(value, indent=2, allow_nan=False))


def setup(destination):
    """Download a pinned package, verify its SHA256, then extract safely."""
    architecture = "win64" if os.name == "nt" else "linuxa64" if platform.machine() in ("arm64", "aarch64") else "linux64"
    destination = Path(destination).absolute()
    destination.mkdir(parents=True, exist_ok=True)
    archive = destination / f"OpenCourant_{architecture}.zip"
    url = f"https://github.com/OpenCourant/OpenCourant/releases/download/{RELEASE}/{archive.name}"
    if not archive.exists():
        print(f"Downloading {RELEASE} / {architecture}…", flush=True)
        urllib.request.urlretrieve(url, archive)
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    if digest != PACKAGES[architecture]:
        raise RuntimeError(f"Package checksum mismatch: {archive}; remove this archive and retry")
    with zipfile.ZipFile(archive) as zipped:
        for entry in zipped.infolist():
            target = (destination / entry.filename).resolve()
            if not target.is_relative_to(destination.resolve()):
                raise RuntimeError("Package contains a path outside its installation directory")
        zipped.extractall(destination)
        if os.name != "nt":
            for path in (destination / "OpenCourant" / "exec").iterdir():
                path.chmod(path.stat().st_mode | 0o111)
    installed = destination / "OpenCourant"
    _save_json(installed / "local_install.json", {"release": RELEASE, "architecture": architecture, "url": url, "sha256": digest})
    print(f"Solver ready: {installed}")
    if platform.system() == "Darwin":
        print("This is the Linux ARM64 package. Run it through a Linux VM, as described in the v1 guide.")


def prepare(args):
    config = json.loads(Path(args.config).read_text())
    if args.resolution is not None:
        config["specimen"]["samples_per_cell"] = args.resolution
    if args.time_step_scale is not None:
        config["time_step_scale"] = args.time_step_scale
    if args.duration is not None:
        config[args.test]["duration_s"] = args.duration
    specimen = config["specimen"]
    mesh = generate_gyroid(size_mm=specimen["size_mm"], cells_per_axis=specimen["cells_per_axis"],
                           samples_per_cell=specimen["samples_per_cell"], relative_density=specimen["relative_density"])
    # Mesh refinement must not change the physical wall thickness.
    if "shell_wall_thickness_mm" in specimen:
        thickness = float(specimen["shell_wall_thickness_mm"])
        if not math.isfinite(thickness) or thickness <= 0:
            raise ValueError("shell_wall_thickness_mm must be finite and positive")
        mesh["shell_wall_thickness_mm"] = thickness
        mesh["estimated_relative_density"] = mesh["surface_area_mm2"] * thickness / mesh["size_mm"]**3
        mesh["conservative_contact_envelope_z_mm"] = [-thickness / 2, mesh["size_mm"] + thickness / 2]
        mesh["thickness_source"] = "Fixed physical wall thickness from case; retained across mesh refinements"
    directory = Path(args.output).resolve()
    if (directory / "summary.json").exists() or (directory / f"{args.test}_0001.out").exists():
        raise RuntimeError("Use a new output directory to preserve previous results")
    metadata = write_deck(directory, mesh, config, args.test, duration_s=args.duration)
    _save_json(directory / "mesh.json", mesh)
    _save_json(directory / "case.json", config)
    metadata["case_sha256"] = hashlib.sha256((directory / "case.json").read_bytes()).hexdigest()
    metadata["starter_sha256"] = hashlib.sha256((directory / f"{args.test}_0000.rad").read_bytes()).hexdigest()
    metadata["engine_sha256"] = hashlib.sha256((directory / f"{args.test}_0001.rad").read_bytes()).hexdigest()
    metadata["mesh_sha256"] = hashlib.sha256((directory / "mesh.json").read_bytes()).hexdigest()
    metadata["software_versions"] = _versions()
    _save_json(directory / "metadata.json", metadata)
    print(f"Prepared {args.test}: {mesh['quality']['node_count']} nodes, {mesh['quality']['triangle_count']} triangles at {directory}", flush=True)
    return directory


def _versions():
    from importlib.metadata import version
    return {name: version(name) for name in ("numpy", "scipy", "scikit-image")}


def solver_from_args(args):
    root = args.solver_root or os.environ.get("OPENCOURANT_PATH")
    if not root:
        raise RuntimeError("Supply --solver-root or set OPENCOURANT_PATH after setup")
    return Solver(root, threads=args.threads, lima_instance=args.lima_instance, limactl=args.limactl)


def process(directory, csv_path=None, vtk_paths=None, execution=None):
    directory = Path(directory).resolve()
    mesh = json.loads((directory / "mesh.json").read_text())
    metadata = json.loads((directory / "metadata.json").read_text())
    if execution is None:
        execution = json.loads((directory / "execution.json").read_text())
    metadata.update(execution)
    files = {"case_sha256": directory / "case.json", "mesh_sha256": directory / "mesh.json",
             "starter_sha256": directory / f"{metadata['test_type']}_0000.rad",
             "engine_sha256": directory / f"{metadata['test_type']}_0001.rad"}
    for key, path in files.items():
        if key in metadata and hashlib.sha256(path.read_bytes()).hexdigest() != metadata[key]:
            raise RuntimeError(f"Prepared input changed after preparation: {path}")
    for name, expected in metadata.get("executed_input_sha256", {}).items():
        if hashlib.sha256((directory / name).read_bytes()).hexdigest() != expected:
            raise RuntimeError(f"Executed input changed after solving: {name}")
    if csv_path is None:
        paths = list(directory.glob("*.thy.csv")) + list(directory.glob("*T01.csv"))
        if len(paths) != 1:
            raise RuntimeError("Expected exactly one converted solver history CSV")
        csv_path = paths[0]
    vtk_paths = vtk_paths if vtk_paths is not None else sorted(directory.glob("frame_*.vtk"))
    from .conversion import normalize_native_history
    metadata["history_conversion"] = normalize_native_history(csv_path)
    history, frames, metadata = extract_outputs(csv_path, vtk_paths, mesh, metadata)
    # The history is periodic: its last record can precede the engine end by
    # one output interval. A normally terminated engine must reach that interval.
    case = json.loads((directory / "case.json").read_text())
    interval = metadata.get("history_interval_s", metadata["duration_s"] / case["history_intervals"])
    tolerance = 2 * interval + metadata["duration_s"] * 1e-7
    metadata["recorded_final_time_s"] = float(history["time_s"][-1])
    metadata["solver_completed"] = bool(metadata.get("solver_completed") and abs(history["time_s"][-1] - metadata["duration_s"]) <= tolerance)
    analysis = analyze_history(history, metadata)
    _save_json(directory / "metadata.json", metadata)
    _save_json(directory / "summary.json", analysis)
    with (directory / "history.csv").open("w", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(history)
        writer.writerows(zip(*history.values()))
    write_report(directory / "report.html", history, analysis,
                 mesh_vertices_mm=mesh["vertices_mm"],
                 mesh_triangles=[[n - 1 for n in face] for face in mesh["triangles"]],
                 frames=frames, metadata=metadata)
    print(f"Report: {directory / 'report.html'}")
    print(json.dumps(analysis["metrics"], indent=2))
    return analysis


def main(argv=None):
    parser = argparse.ArgumentParser(description="One Gyroid, assumed PLA, local open-source impact and compression")
    sub = parser.add_subparsers(dest="command", required=True)
    install = sub.add_parser("setup", help="Download and checksum-verify the pinned solver package")
    install.add_argument("--destination", default=str(ROOT / ".tools"))
    for name in ("prepare", "run"):
        command = sub.add_parser(name, help="Generate verified geometry and solver inputs" if name == "prepare" else "Prepare, solve, extract actual frames and write an offline report")
        command.add_argument("--test", choices=("impact", "compression"), default="impact")
        command.add_argument("--config", default=str(ROOT / "params" / "local_v1.json"))
        command.add_argument("--output", required=True)
        command.add_argument("--resolution", type=int)
        command.add_argument("--duration", type=float)
        command.add_argument("--time-step-scale", type=float)
        if name == "run":
            _solver_arguments(command)
    report = sub.add_parser("report", help="Rebuild presentation from a completed run without rerunning the solver")
    report.add_argument("directory")
    verify = sub.add_parser("verify", help="Record fixed-thickness mesh and time-step comparisons, then rebuild the finer-mesh report")
    verify.add_argument("--coarse", required=True, help="Completed coarser-mesh run")
    verify.add_argument("--fine", required=True, help="Completed finer mesh at the same time-step scale")
    verify.add_argument("--smaller-step", required=True, help="Same coarse mesh with a smaller time-step scale")
    verify.add_argument("--end-time", type=float, help="Common observation window; both impacts must have completed rebound")
    benchmark = sub.add_parser("benchmark", help="Run an independent analytical elastic-cube solver check")
    benchmark.add_argument("--output", required=True)
    benchmark.add_argument("--kind", choices=("compression", "impact", "shell"), default="compression")
    _solver_arguments(benchmark)
    args = parser.parse_args(argv)
    if args.command == "setup":
        setup(args.destination)
    elif args.command in ("prepare", "run"):
        directory = prepare(args)
        if args.command == "run":
            csv_path, vtks, execution = solver_from_args(args).solve(directory, args.test)
            _save_json(directory / "execution.json", execution)
            analysis = process(directory, csv_path, vtks, execution)
            if any(check["status"] == "failed" for check in analysis["checks"]):
                raise SystemExit(1)
    elif args.command == "report":
        process(args.directory)
    elif args.command == "verify":
        from .verification import compare_impact_runs
        comparisons = [compare_impact_runs(args.coarse, args.fine, kind="mesh", comparison_end_s=args.end_time),
                       compare_impact_runs(args.coarse, args.smaller_step, kind="time_step", comparison_end_s=args.end_time)]
        evidence = {"passed": all(item["passed"] is True for item in comparisons),
                    "scope": "One mesh refinement and one time-step refinement on the coarse mesh; captured impact only. This is a finite sensitivity screen, not asymptotic convergence or experimental validation.",
                    "comparisons": comparisons}
        directory = Path(args.fine).resolve()
        _save_json(directory / "verification.json", evidence)
        metadata = json.loads((directory / "metadata.json").read_text())
        metadata["convergence"] = evidence
        _save_json(directory / "metadata.json", metadata)
        analysis = process(directory)
        if not evidence["passed"] or any(check["status"] != "passed" for check in analysis["checks"]):
            raise SystemExit(1)
    elif args.command == "benchmark":
        from .benchmarks import run_elastic_benchmark, run_impact_benchmark, run_shell_benchmark
        runner = {"compression": run_elastic_benchmark, "impact": run_impact_benchmark, "shell": run_shell_benchmark}[args.kind]
        result = runner(solver_from_args(args), args.output)
        print(json.dumps(result, indent=2))
        if not result["passed"]:
            raise SystemExit(1)


def _solver_arguments(parser):
    parser.add_argument("--solver-root", help="OpenCourant directory containing exec/ and extlib/")
    parser.add_argument("--threads", type=int, default=2)
    parser.add_argument("--lima-instance", help="Existing Mac Linux ARM64 VM with repository and solver directories mounted")
    parser.add_argument("--limactl", default="limactl")
