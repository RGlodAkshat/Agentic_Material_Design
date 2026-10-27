"""Publish a frozen, inspectable Experiment 1 handbook record from saved runs.

Reads the existing local/SSH-forwarded website; never submits or resumes work.
Matplotlib is needed only to regenerate the publication, not to read the website.
"""
import argparse
import csv
from datetime import datetime, timezone
import hashlib
import io
import json
from pathlib import Path
from urllib.request import urlopen


def publish(base_url, campaign_id, destination):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    destination = Path(destination)
    destination.mkdir(parents=True, exist_ok=True)
    def read(path):
        with urlopen(base_url.rstrip("/") + path, timeout=30) as response:
            return response.read()
    raw = read("/api/agent/campaigns/" + campaign_id)
    campaign = json.loads(raw)
    evidence_files = {}
    def save(name, data):
        (destination / name).write_bytes(data)
        evidence_files[name] = hashlib.sha256(data).hexdigest()
    rows = []
    for case in campaign["cases"]:
        run_id = case.get("run_id")
        if not run_id:
            continue
        detail = json.loads(read("/api/runs/" + run_id))
        request_data = read(f"/api/runs/{run_id}/artifacts/request.json")
        actual = json.loads(request_data)
        if actual != case["request"]:
            raise ValueError("Saved request differs from the campaign: " + run_id)
        canonical = hashlib.sha256(json.dumps(actual, sort_keys=True, allow_nan=False).encode()).hexdigest()
        if canonical != case["preflight"]["request_sha256"]:
            raise ValueError("Request/preflight fingerprint mismatch: " + run_id)
        metadata = detail.get("metadata", {})
        quality = metadata.get("geometry_quality", {})
        result = case.get("result") or {}
        rows.append({"iteration": case["index"] + 1, "run_id": run_id, "name": case["name"],
                     "status": case["status"], "request": actual, "request_sha256": canonical,
                     "mesh": {"node_count": quality.get("node_count"), "triangle_count": quality.get("triangle_count")},
                     "geometry_quality": quality, "metrics": result.get("metrics", {}), "checks": result.get("checks", []),
                     "numerical_status": result.get("numerical_status"), "execution": result.get("execution", {}),
                     "worker_seconds": case.get("active_seconds"), "error": case.get("error"),
                     "decision": {k: case.get("decision", {}).get(k) for k in ("source", "changes", "rationale", "expected_outcome")},
                     "departures": case.get("setting_departures", [])})
    candidates = [r for r in rows if r["status"] == "completed" and
                  r["metrics"].get("maximum_compression_mm", float("inf")) <= 2.5 and
                  r["metrics"].get("specimen_mass_kg", float("inf")) <= .050 and
                  not any(c["status"] == "failed" for c in r["checks"])]
    if not rows or not candidates:
        raise ValueError("Publication requires a baseline and a completed candidate meeting the stated constraints")
    best = min(candidates, key=lambda r: r["metrics"]["peak_contact_force_n"])
    baseline = rows[0]
    histories = {}
    for row in (baseline, best):
        prefix = "run-" + str(row["iteration"]).zfill(2)
        data = read(f"/api/runs/{row['run_id']}/artifacts/history.csv")
        save(prefix + "-history.csv", data)
        histories[row["run_id"]] = list(csv.DictReader(io.StringIO(data.decode("utf-8-sig"))))
        for name in ("engine.log", "summary.json", "request.json"):
            save(prefix + "-" + name, read(f"/api/runs/{row['run_id']}/artifacts/{name}"))
    palette = ["#176f73", "#a97024"]
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10, "svg.fonttype": "none"})
    for field, scale, xlabel, name in (("time_s", 1000, "Physical time (ms)", "force-time.svg"),
                                        ("platen_displacement_mm", 1, "Gap-corrected platen compression (mm)", "force-compression.svg")):
        fig, ax = plt.subplots(figsize=(8.5, 4.4), layout="constrained")
        for row, color in zip((baseline, best), palette):
            history = histories[row["run_id"]]
            ax.plot([float(p[field]) * scale for p in history], [float(p["contact_force_n"]) for p in history],
                    color=color, linewidth=1.5, label=f"Run {row['iteration']} · {row['request']['specimen']['topology'].title()}")
        ax.set(xlabel=xlabel, ylabel="Moving-impactor contact force (N)")
        ax.grid(alpha=.2); ax.legend(frameon=False); ax.spines[["top", "right"]].set_visible(False)
        ax.set_title("Experiment 1 · recorded baseline and Run " + str(best["iteration"]), loc="left", pad=14)
        target = destination / name
        fig.savefig(target, metadata={"Date": None, "Description": "Original saved solver histories; no resampling, smoothing or fitted response."})
        plt.close(fig)
        evidence_files[name] = hashlib.sha256(target.read_bytes()).hexdigest()
    save("campaign-record.json", raw)
    snapshot = {"schema_version": 1, "experiment": 1, "title": "PLA TPMS impact cushion — autonomous geometry investigation",
                "snapshot_utc": datetime.now(timezone.utc).isoformat(), "campaign_id": campaign_id,
                "session_id": campaign.get("session_id"), "study_status": campaign["status"],
                "stop_reason": campaign.get("reason"), "started_at": campaign["created_at"], "last_updated": campaign["updated_at"],
                "requested_attempts": campaign["budgets"]["max_cases"], "submitted_attempts": len(rows),
                "completed_solver_runs": sum(r["status"] == "completed" for r in rows),
                "elapsed_seconds": campaign["elapsed_seconds"], "approved_budgets": campaign["budgets"],
                "remaining_attempts": campaign["budgets"]["max_cases"] - len(rows),
                "validation_failures": [{"geometry": v.get("geometry"), "diagnostic": v.get("diagnostic")}
                                        for v in campaign.get("mesh_validations", {}).values() if not v.get("passed")],
                "baseline_iteration": baseline["iteration"], "preferred_tested_iteration": best["iteration"],
                "selection_scope": "Lowest recorded peak force among completed runs satisfying compression <= 2.5 mm, mass <= .050 kg and no failed available checks. Missing convergence remains a limitation; not a controller decision or global optimum.",
                "force_reduction_percent": 100 * (baseline["metrics"]["peak_contact_force_n"] - best["metrics"]["peak_contact_force_n"]) / baseline["metrics"]["peak_contact_force_n"],
                "rows": rows, "evidence_sha256": evidence_files,
                "scope": "Frozen research record. This publication does not launch, resume, cancel or modify any study."}
    (destination / "snapshot.json").write_text(json.dumps(snapshot, indent=2, allow_nan=False) + "\n", encoding="utf8")
    print(json.dumps({"published": str(destination), "completed": snapshot["completed_solver_runs"],
                      "requested": snapshot["requested_attempts"], "status": snapshot["study_status"], "preferred_tested_iteration": best["iteration"]}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:8876")
    parser.add_argument("--campaign-id", default="4cf3d7f4a412")
    parser.add_argument("--output", type=Path, default=Path(__file__).resolve().parents[1] / "web/guides/experiment-1")
    args = parser.parse_args()
    publish(args.base_url, args.campaign_id, args.output)
