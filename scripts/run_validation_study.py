"""Run the frozen literature comparisons through the production Windows pipeline."""
from pathlib import Path
import argparse
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
import platform
import sys
import threading

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from local_sim.cancellation import CancellationToken, cancellation_scope
from local_sim.literature_validation import compare_recorded_case
from local_sim.pipeline import run_case, _save
from local_sim.solver import Solver


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--solver-root", type=Path, default=ROOT/".tools/OpenCourant")
    parser.add_argument("--threads", type=int, default=1)
    parser.add_argument("--case", choices=["llnl_sample_01", "llnl_sample_07", "llnl_sample_10", "llnl_sample_13"])
    parser.add_argument("--resume", action="store_true", help="Reuse only completed jobs with exactly matching frozen request hashes")
    parser.add_argument("--sensitivities", action="store_true", help="Add fixed mesh, time-step and loading-rate checks for sample 7")
    args = parser.parse_args()
    source = ROOT/"examples/validation_literature"
    manifest_path = source/"manifest.json"
    manifest = json.loads(manifest_path.read_text())
    output = args.output.resolve()
    if output.exists() and any(output.iterdir()) and not args.resume:
        parser.error("Use a fresh output directory or --resume to verify and reuse completed jobs")
    output.mkdir(parents=True, exist_ok=True)
    solver = Solver(args.solver_root, threads=args.threads)
    plans = []
    for reference in manifest["cases"]:
        if args.case and reference["id"] != args.case:
            continue
        request = json.loads((source/reference["request_file"]).read_text())
        plans.append({"id": reference["id"], "reference": reference, "request": request, "role": "literature_comparison"})
    if args.sensitivities:
        anchor = next(item for item in manifest["cases"] if item["id"] == manifest["protocol"]["sensitivity_anchor"])
        base = json.loads((source/anchor["request_file"]).read_text())
        for kind in ("mesh", "time_step", "rate"):
            request = deepcopy(base)
            key = anchor["id"]+"_"+kind
            request["name"] = key
            if kind == "mesh":
                request["specimen"]["samples_per_cell"] = 16
            elif kind == "time_step":
                request["time_step_scale"] *= .5
            else:
                request["compression"]["duration_s"] *= 2
                request["compression"]["hold_duration_s"] *= 2
            plans.append({"id": key, "reference": anchor, "request": request, "role": "sensitivity_"+kind})
    study = {"title": manifest["title"], "created_utc": datetime.now(timezone.utc).isoformat(),
             "manifest_sha256": hashlib.sha256(manifest_path.read_bytes()).hexdigest(), "manifest": manifest,
             "solver_threads": args.threads, "planned_jobs": len(plans), "jobs": [],
             "experimental_validation": False}
    study["software"] = {"os": platform.platform(), "python": platform.python_version(),
        "source_sha256": {str(p.relative_to(ROOT)).replace('\\', '/'): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in [*sorted((ROOT/"local_sim").glob("*.py")), Path(__file__)]}}
    path = output/"study.json"
    _save(path, study)
    for plan in plans:
        directory = output/plan["id"]
        record = {"id": plan["id"], "role": plan["role"], "published_sample": plan["reference"]["published_sample"], "status": "pending"}
        study["jobs"].append(record)
        print(json.dumps({"case": plan["id"], "event": "starting", "role": plan["role"]}), flush=True)
        _save(path, study)
        try:
            if directory.exists() and any(directory.iterdir()):
                recorded = json.loads((directory/"request.json").read_text())
                if not args.resume or recorded != plan["request"]:
                    raise ValueError("Existing input differs or --resume was not selected; no job repeated")
                if json.loads((directory/"status.json").read_text())["status"] != "completed":
                    raise ValueError("Unfinished/failed evidence retained; choose a fresh output directory to repeat this case")
            else:
                token = CancellationToken()
                token.reason = "Predeclared validation job time budget exhausted"
                timer = threading.Timer(manifest["protocol"]["per_job_timeout_seconds"], token.request)
                timer.daemon = True
                timer.start()
                try:
                    with cancellation_scope(token):
                        run_case(plan["request"], directory, solver, progress=lambda value: print(json.dumps({"case": plan["id"], "stage": value["status"]}), flush=True))
                finally:
                    timer.cancel()
            record.update(status="completed", comparison=compare_recorded_case(directory, plan["reference"], manifest["protocol"]))
            print(json.dumps({"case": plan["id"], "event": "measured", "modulus_mpa": record["comparison"]["elastic_modulus_mpa"],
                              "relative_error": record["comparison"]["signed_relative_error"]}), flush=True)
        except Exception as error:
            record.update(status="failed", error={"type": type(error).__name__, "message": str(error)})
            print(json.dumps({"case": plan["id"], "event": "failed", "error": str(error)}), flush=True)
        _save(path, study)
    anchor = next((job for job in study["jobs"] if job["id"] == manifest["protocol"]["sensitivity_anchor"] and job["status"] == "completed"), None)
    study["sensitivity_checks"] = []
    if anchor:
        baseline = anchor["comparison"]["elastic_modulus_mpa"]
        for item in study["jobs"]:
            if item["role"].startswith("sensitivity_"):
                kind = item["role"].removeprefix("sensitivity_")
                change = item["comparison"]["elastic_modulus_mpa"]/baseline-1 if item["status"] == "completed" else None
                limit = manifest["protocol"][kind+"_change_limit"]
                study["sensitivity_checks"].append({"kind": kind, "anchor_id": anchor["id"], "candidate_id": item["id"],
                    "relative_change": change, "limit": limit, "passed": change is not None and abs(change) <= limit})
    study["finished_utc"] = datetime.now(timezone.utc).isoformat()
    study["all_native_jobs_completed"] = all(job["status"] == "completed" for job in study["jobs"])
    _save(path, study)
    print(json.dumps({"study": str(path), "all_native_jobs_completed": study["all_native_jobs_completed"], "experimental_validation": False}), flush=True)
    return 0 if study["all_native_jobs_completed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
