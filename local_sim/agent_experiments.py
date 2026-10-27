"""Measured preparation, diagnostics and experiment retrieval; never design selection."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import threading
import time

from .agent_storage import digest, now
from .config import resolve_case
from .pipeline import prepare_case, _save


def configuration_key(request):
    resolved = resolve_case(request)
    resolved.pop("name", None)
    return digest(resolved)


def surface_key(request):
    s = resolve_case(request)["specimen"]
    return digest({k: s[k] for k in ("topology", "dimensions_mm", "cells_per_axis", "phase_radians", "samples_per_cell")})


def failure_details(error):
    text = str(error)
    lower = text.lower()
    projection = any(x in lower for x in ("projection", "stationary point", "mesh normal", "disconnected", "component"))
    return {"stage": "surface_projection_or_quality" if projection else "preparation_or_execution",
            "message": text, "signature": digest(text)[:16],
            "surface_parameters": ["topology", "dimensions_mm", "cells_per_axis", "phase_radians", "samples_per_cell"],
            "facts": (["The sampled midsurface is generated/projected before physical shell thickness is applied.",
                       "Changing only wall thickness, material, impact loading or damping cannot repair this midsurface projection failure.",
                       "Passing a count preview does not establish mesh quality. No force or displacement result exists for failed preparation."] if projection else
                      ["Inspect the recorded stage and logs. No missing measurement should be treated as zero."]),
            "investigation_options": (["Inspect the geometry reference and previous failures sharing the same surface key.",
                                       "Investigate phase offsets or another permitted geometric configuration, or return to a working topology.",
                                       "Respect fixed sampling instructions; any refinement requires the scientific brief to permit it."] if projection else
                                      ["Read the exact request, numerical checks and logs before choosing a correction."]),
            "scope": "Diagnostic facts and avenues to investigate; no replacement configuration selected"}


class MeshValidation:
    """Persistent, hash-checked full preparation cache, outside the solver run budget."""
    def __init__(self, app, store):
        self.app, self.store = app, store
        self.root = store.root / "mesh_validations"
        self.root.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        # Invalidate prepared meshes if their implementation changes on redeploy.
        self.implementation = digest({name: hashlib.sha256((Path(__file__).parent / name).read_bytes()).hexdigest()
                                      for name in ("geometry.py", "pipeline.py", "deck.py", "config.py")})

    def key(self, request):
        return digest({"configuration": configuration_key(request), "implementation": self.implementation})

    def validate(self, request, cancelled=None):
        key = self.key(request)
        with self.lock:
            directory = self.root / key
            result_path = directory / "validation.json"
            if result_path.exists():
                result = json.loads(result_path.read_text(encoding="utf8"))
                if result["passed"]:
                    try:
                        if self.cached_mesh(request) is None:
                            raise ValueError("Validated mesh cache is unavailable or changed")
                    except (ValueError, OSError, json.JSONDecodeError):
                        return {"passed": False, "validation_id": key, "cache_corrupt": True,
                                "diagnostic": failure_details("Validated mesh cache changed; inspect or revalidate in a fresh cache"),
                                "solver_executed": False}
                return {**result, "cache_hit": True}
            directory.mkdir(exist_ok=True)
            start = time.monotonic()
            result = {"validation_id": key, "configuration_key": configuration_key(request),
                      "surface_key": surface_key(request), "created_at": now(), "solver_executed": False,
                      "counts_as_simulation_attempt": False, "scope": "Full preparation, projection, mesh quality and deck generation; not FEM convergence or experimental validation"}
            # An interrupted preparation is retained. A fresh attempt gets a new directory.
            attempts = list(directory.glob("prepare-*"))
            prepared = directory / ("prepare-" + str(len(attempts) + 1))
            from .cancellation import CancellationToken, CancelledError, cancellation_scope
            class ValidationToken(CancellationToken):
                def check(self):
                    if cancelled and cancelled():
                        self.request()
                    super().check()
            try:
                with cancellation_scope(ValidationToken()):
                    prepare_case(request, prepared)
                mesh = json.loads((prepared / "mesh.json").read_text(encoding="utf8"))
                metadata = json.loads((prepared / "metadata.json").read_text(encoding="utf8"))
                result.update(passed=True, prepared_directory=prepared.name,
                              mesh_sha256=hashlib.sha256((prepared / "mesh.json").read_bytes()).hexdigest(),
                              quality=mesh["quality"], node_count=len(mesh["vertices_mm"]), triangle_count=len(mesh["triangles"]),
                              warnings=metadata.get("warnings", []), diagnostic=None)
            except CancelledError:
                raise
            except (ValueError, RuntimeError, OSError) as error:
                result.update(passed=False, prepared_directory=prepared.name, diagnostic=failure_details(error))
            result.update(elapsed_seconds=time.monotonic() - start, cache_hit=False)
            _save(result_path, result)
            return result

    def cached_mesh(self, request):
        directory = self.root / self.key(request)
        path = directory / "validation.json"
        if not path.exists():
            return None
        result = json.loads(path.read_text(encoding="utf8"))
        if not result.get("passed"):
            return None
        mesh_path = directory / result["prepared_directory"] / "mesh.json"
        data = mesh_path.read_bytes()
        if hashlib.sha256(data).hexdigest() != result["mesh_sha256"]:
            raise ValueError("Validated mesh hash changed; refusing cached mesh reuse")
        return {"mesh": json.loads(data), "validation_id": result["validation_id"], "mesh_sha256": result["mesh_sha256"]}


def ledger(record):
    rows = []
    for case in record["cases"]:
        evidence = case.get("result") or {}
        preview = case.get("preflight") or {}
        execution = evidence.get("execution") or {}
        rows.append({"iteration": case["index"] + 1, "run_id": case.get("run_id"), "name": case["name"],
                     "status": case["status"], "configuration_key": configuration_key(case["request"]),
                     "surface_key": surface_key(case["request"]), "geometry": case["request"]["specimen"],
                     "metrics": {k: v for k, v in evidence.get("metrics", {}).items() if k in
                                  ("peak_contact_force_n", "maximum_compression_mm", "specimen_mass_kg", "restitution_coefficient_at_end")},
                     "checks": [{"name": c.get("name"), "status": c.get("status")} for c in evidence.get("checks", [])],
                     "numerical_status": evidence.get("numerical_status"), "mesh": {k: preview.get("mesh", {}).get(k) for k in ("node_count", "triangle_count")},
                     "worker_seconds": case.get("active_seconds"), "engine_seconds": execution.get("engine_seconds"),
                     "threads": execution.get("threads"), "error": case.get("error"),
                     "failure": failure_details(case["error"]) if case.get("error") else None,
                     "hypothesis": case.get("decision", {}).get("expected_outcome"),
                     "actual_changes": case.get("decision", {}).get("changes", []),
                     "departures": case.get("setting_departures", [])})
    return rows


def validation_ledger(record):
    return [{"validation_id": key, **{k: v for k, v in value.items() if k != "quality"}}
            for key, value in list(record.get("mesh_validations", {}).items())[-20:]]


def configuration_comparison(record, previous, proposed):
    from .study_journal import changes
    from .web import replay_request
    left, right = replay_request(resolve_case(previous)), replay_request(resolve_case(proposed))
    left.pop("name", None); right.pop("name", None)
    if left["test_type"] == right["test_type"]:
        inactive = "compression" if right["test_type"] == "impact" else "impact"
        left.pop(inactive, None); right.pop(inactive, None)
    duplicate = [r for r in ledger(record) if r["configuration_key"] == configuration_key(proposed)]
    failed_surface = [r for r in ledger(record) if r["surface_key"] == surface_key(proposed) and r["failure"]]
    validation_failures = [r for r in validation_ledger(record) if not r.get("passed") and r.get("surface_key") == surface_key(proposed)]
    return {"actual_changes": changes(left, right), "configuration_key": configuration_key(proposed), "surface_key": surface_key(proposed),
            "duplicate_experiments": [{k: r[k] for k in ("iteration", "run_id", "status", "error")} for r in duplicate],
            "same_surface_failures": [{k: r[k] for k in ("iteration", "run_id", "failure")} for r in failed_surface],
            "same_surface_validation_failures": validation_failures,
            "scope": "Exact resolved input differences; duplicates are warnings, not automatic design rejection"}


def persist_validation(service, record, result, request):
    compact = {k: result.get(k) for k in ("passed", "surface_key", "configuration_key", "diagnostic", "quality", "node_count", "triangle_count", "elapsed_seconds", "created_at")}
    compact["geometry"] = deepcopy(resolve_case(request)["specimen"])
    with service.campaigns.lock:
        latest = service.store.read("campaigns", record["id"])
        latest.setdefault("mesh_validations", {})[result["validation_id"]] = compact
        service.store.save("campaigns", latest)
    record.setdefault("mesh_validations", {})[result["validation_id"]] = compact


def report(record):
    rows = ledger(record)
    finished = [r for r in rows if r["status"] == "completed"]
    base = next((r for r in finished if r["iteration"] == 1), None)
    for row in rows:
        f = row["metrics"].get("peak_contact_force_n")
        b = base and base["metrics"].get("peak_contact_force_n")
        row["baseline_peak_force_reduction_percent"] = 100 * (b-f)/b if b and f is not None else None
    return {"study_id": record["id"], "rows": rows, "attempts": sum(bool(r["run_id"]) for r in rows),
            "completed_solver_runs": len(finished), "failed_attempts": sum(r["status"] == "failed" for r in rows),
            "mesh_validations": validation_ledger(record), "agent_selected_run": (record.get("search") or {}).get("best_run_id"),
            "scope": "Recorded facts and arithmetic only; no automatic ranking, eligibility judgement or experimental validation"}


def report_markdown(record):
    data = report(record)
    lines = ["## Recorded experiment ledger", "", "This table is generated from saved inputs and measurements; interpretation belongs to the agent.", "",
             "| Attempt | Run ID | State | Topology | Nodes / triangles | Peak force (N) | Compression (mm) | Mass (kg) | Worker / engine (s) | Checks |",
             "|---|---|---|---|---|---|---|---|---|---|"]
    for r in data["rows"]:
        m, mesh = r["metrics"], r["mesh"]
        lines.append(f"| {r['iteration']} | {r['run_id']} | {r['status']} | {r['geometry']['topology']} | {mesh['node_count']} / {mesh['triangle_count']} | {m.get('peak_contact_force_n', 'unavailable')} | {m.get('maximum_compression_mm', 'unavailable')} | {m.get('specimen_mass_kg', 'unavailable')} | {r['worker_seconds']} / {r['engine_seconds']} | {r['numerical_status']} |")
    return "\n".join(lines)
