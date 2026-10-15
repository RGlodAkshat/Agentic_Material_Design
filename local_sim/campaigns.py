"""Approved, persistent, sequential experiments sharing the manual job worker."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import math
import threading
import time

from .agent_storage import digest, identifier, now
from .config import resolve_case
from .optimisation import validate_spec, next_candidate, update_search, valid_candidate
from .cancellation import CancellationConflict
from .agent_analysis import run_evidence

DEFAULT_BUDGETS = {"max_cases": 10, "per_case_seconds": 900, "total_seconds": 3600,
                   "max_nodes": 20000, "max_triangles": 40000, "max_animation_frames": 121}
BOUNDS = {"max_cases": (1, 20), "per_case_seconds": (1, 14400), "total_seconds": (1, 86400),
          "max_nodes": (1, 200000), "max_triangles": (1, 400000), "max_animation_frames": (2, 1001)}
FINAL_CASES = {"completed", "prepared", "failed", "cancelled", "timed_out", "rejected_limits", "skipped_budget"}
ACTIVE = {"running", "waiting", "cancelling", "pausing"}


def budgets(value):
    if not isinstance(value, dict) or set(value) - set(BOUNDS):
        raise ValueError("Unknown or invalid campaign budget fields")
    result = {**DEFAULT_BUDGETS, **value}
    for key, (minimum, maximum) in BOUNDS.items():
        number = result[key]
        if isinstance(number, bool) or not isinstance(number, (int, float)) or not math.isfinite(number) or number != int(number) or not minimum <= number <= maximum:
            raise ValueError(f"{key}: use an integer between {minimum} and {maximum}")
        result[key] = int(number)
    return result


def revision(record):
    if record.get("mode") == "optimisation":
        return digest({key: record[key] for key in ("title", "objective", "action", "budgets", "mode", "optimisation")})
    return digest({key: record[key] for key in ("title", "objective", "action", "budgets")} | {
        "requests": [candidate["request"] for candidate in record["cases"]]})


def summary(record):
    return {key: record.get(key) for key in ("id", "title", "objective", "action", "status", "created_at", "updated_at",
                                             "elapsed_seconds", "active_run_id", "reason")} | {
        "mode": record.get("mode", "batch"), "case_count": record["budgets"]["max_cases"] if record.get("mode") == "optimisation" else len(record["cases"]),
        "best_run_id": (record.get("search") or {}).get("best_run_id"),
        "finished_count": sum(case["status"] in FINAL_CASES for case in record["cases"])}


class CampaignManager:
    def __init__(self, app, store):
        self.app, self.store = app, store
        self.lock = threading.RLock()
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="agent-campaign")
        self.futures = {}
        self.shutdown_event = threading.Event()
        for record in store.list("campaigns"):
            if record["status"] in ACTIVE:
                record.update(status="interrupted", reason="Server restarted. Review the recorded run before resuming the remaining queue.", updated_at=now())
                store.save("campaigns", record)

    def close(self):
        self.shutdown_event.set()
        self.executor.shutdown(wait=True)

    def create(self, requests, *, title="Imported experiment campaign", objective="", action="run", limits=None, source_ids=None):
        if not isinstance(requests, list) or not 1 <= len(requests) <= 20:
            raise ValueError("Create a campaign with 1 to 20 configurations")
        if action not in ("prepare", "run"):
            raise ValueError("Campaign action must be prepare or run")
        if not isinstance(title, str) or not title.strip() or len(title) > 120 or not isinstance(objective, str) or len(objective) > 2000:
            raise ValueError("Provide a title of 1–120 characters and an objective up to 2000 characters")
        limit = budgets(limits if limits is not None else {})
        if len(requests) > limit["max_cases"]:
            raise ValueError("Candidate count exceeds max_cases; review the budget")
        cases = []
        for index, request in enumerate(requests):
            try:
                resolved = resolve_case(request)
            except (ValueError, TypeError, KeyError) as error:
                raise ValueError(f"Candidate {index + 1}: {error}") from None
            cases.append({"index": index, "name": resolved["name"], "request": deepcopy(request), "resolved": resolved,
                          "status": "pending", "run_id": None, "preflight": None})
        record = {"id": identifier(), "title": title.strip(), "objective": objective, "action": action, "budgets": limit,
                  "cases": cases, "source_ids": source_ids or [], "status": "draft", "created_at": now(), "updated_at": now(),
                  "elapsed_seconds": 0, "active_run_id": None, "reason": "Review inputs and workload; execution requires approval", "events": []}
        record["revision"] = revision(record)
        return self.store.save("campaigns", record)

    def _limits(self, preview, limit):
        fields = {"max_nodes": preview["mesh"]["node_count"], "max_triangles": preview["mesh"]["triangle_count"],
                  "max_animation_frames": preview["outputs"]["requested_frames"]}
        return [f"{key}: {value:,} exceeds approved limit {limit[key]:,}" for key, value in fields.items() if value > limit[key]]

    def create_optimisation(self, specification, *, title="Bounded design optimisation", limits=None, source_ids=None):
        spec = validate_spec(specification)
        record = self.create([spec["baseline"]], title=title, objective="Bounded search over explicitly approved design values", limits=limits, source_ids=source_ids)
        record.update(mode="optimisation", optimisation=spec, reason="Review the baseline, permitted design values, objective, constraints, quality policy and budgets")
        record["revision"] = revision(record)
        update_search(record)
        return self.store.save("campaigns", record)

    def preview(self, key):
        with self.lock:
            record = self.store.read("campaigns", key)
            if record["status"] != "draft":
                return record
            expected = revision(record)
        # Geometry sampling holds no campaign lock; chat/cancel/read stay responsive.
        computed = []
        for case in record["cases"]:
            preview = self.app.preflight.evaluate(case["request"], solver=self.app.solver_status())
            violations = self._limits(preview, record["budgets"])
            computed.append({"mesh": preview["mesh"], "outputs": preview["outputs"], "risk": preview["risk"],
                             "warnings": preview["warnings"], "resources": preview["resources"], "limit_violations": violations,
                             "previous_engine_measurement": preview.get("previous_engine_measurement"),
                             "previous_engine_progress": preview.get("previous_engine_progress")})
        with self.lock:
            latest = self.store.read("campaigns", key)
            if latest["status"] != "draft" or revision(latest) != expected:
                raise RuntimeError("Campaign changed while its workload was being checked")
            for case, preview in zip(latest["cases"], computed):
                case["preflight"] = preview
            latest.update(updated_at=now(), preview_ready=True)
            if latest.get("mode") == "optimisation":
                latest["preview_scope"] = "Baseline sampled exactly; future adaptive designs are separately checked against approved workload caps before admission"
            return self.store.save("campaigns", latest)

    def approve(self, key, expected_revision):
        with self.lock:
            record = self.store.read("campaigns", key)
            if record["status"] != "draft":
                raise RuntimeError("This campaign is already approved or closed; it will not be launched twice")
            if not expected_revision or expected_revision != revision(record):
                raise RuntimeError("The campaign definition changed. Review the current inputs and budgets")
            if not record.get("preview_ready") or any(case["preflight"] is None for case in record["cases"]):
                raise ValueError("Check the workload for every candidate before approval")
            violations = [item for case in record["cases"] for item in case["preflight"]["limit_violations"]]
            if violations:
                raise ValueError("Workload exceeds this campaign's budgets: " + "; ".join(violations))
            if record["action"] == "run" and not self.app.solver_status()["available"]:
                raise RuntimeError(self.app.solver_status()["message"])
            if any(not future.done() for future in self.futures.values()):
                raise RuntimeError("Another campaign is active. Pause or finish it first")
            record.update(status="running", approved_at=now(), approved_revision=expected_revision, updated_at=now(),
                          reason="Approved exact inputs and budgets; sequential execution started")
            record["events"].append({"time": now(), "message": "Campaign approved by the user"})
            self.store.save("campaigns", record)
            self.futures[key] = self.executor.submit(self._run, key)
            return record

    def control(self, key, action):
        if action not in ("pause", "resume", "cancel"):
            raise ValueError("Unknown campaign control")
        with self.lock:
            record = self.store.read("campaigns", key)
            if action == "resume":
                if record["status"] not in ("paused", "interrupted") or not record.get("approved_revision"):
                    raise RuntimeError("Only an approved paused/interrupted campaign can resume")
                if revision(record) != record["approved_revision"]:
                    raise RuntimeError("Approved inputs changed; create and approve a new campaign")
                if any(not future.done() for future in self.futures.values()):
                    raise RuntimeError("A campaign worker is still active; wait for it to stop")
                if record["elapsed_seconds"] >= record["budgets"]["total_seconds"]:
                    raise RuntimeError("The approved time budget is exhausted; create a new campaign")
                record.update(status="running", reason="Resuming the remaining approved queue", updated_at=now())
                self.store.save("campaigns", record)
                self.futures[key] = self.executor.submit(self._run, key)
                return record
            if action == "pause":
                if record["status"] not in ("running", "waiting", "pausing"):
                    raise RuntimeError("Only an active campaign can pause")
                record.update(status="pausing", reason="Current case may finish; no further cases will start", updated_at=now())
            else:
                if record["status"] == "cancelled":
                    return record
                if record["status"] not in ACTIVE | {"draft", "paused", "interrupted"}:
                    raise RuntimeError("This campaign already finished; its evidence is retained")
                active_worker = key in self.futures and not self.futures[key].done()
                record.update(status="cancelling" if active_worker else "cancelled", updated_at=now(),
                              reason="Stopping this campaign; other manual runs are unaffected")
                if not active_worker:
                    for case in record["cases"]:
                        if case["status"] not in FINAL_CASES:
                            case["status"] = "cancelled"
            record["events"].append({"time": now(), "message": record["reason"]})
            return self.store.save("campaigns", record)

    def _save_event(self, record, message):
        record["updated_at"] = now()
        record["events"] = (record["events"] + [{"time": now(), "message": message}])[-300:]
        return self.store.save("campaigns", record)

    def _run(self, key):
        last_tick = time.monotonic()
        cancel_reason = None
        try:
            while True:
                with self.lock:
                    record = self.store.read("campaigns", key)
                    tick = time.monotonic()
                    step_elapsed = max(0, tick - last_tick)
                    record["elapsed_seconds"] += step_elapsed
                    for active_case in record["cases"]:
                        if active_case["status"] == "running" and active_case.get("run_id"):
                            active_case["active_seconds"] = active_case.get("active_seconds", 0) + step_elapsed
                    last_tick = tick
                    if self.shutdown_event.is_set():
                        record.update(status="interrupted", reason="Server closing; no further candidates will be submitted", updated_at=now())
                        self.store.save("campaigns", record)
                        return
                    if revision(record) != record["approved_revision"]:
                        record.update(status="pausing", reason="Approved inputs were modified; no further submissions are permitted")
                    exhausted = record["elapsed_seconds"] >= record["budgets"]["total_seconds"]
                    if exhausted:
                        cancel_reason = "Campaign active-time budget exhausted"
                        record["status"] = "cancelling"
                    if record["status"] == "cancelling" and cancel_reason is None:
                        cancel_reason = "Campaign cancelled by the user"
                    case = next((candidate for candidate in record["cases"] if candidate["status"] not in FINAL_CASES), None)
                    if case is None and record.get("mode") == "optimisation":
                        update_search(record)
                        if record["status"] == "pausing" and not exhausted:
                            record.update(status="paused", active_run_id=None, reason="Paused before proposing another design", updated_at=now())
                            self.store.save("campaigns", record)
                            return
                        if record["status"] != "cancelling":
                            proposed, reason = next_candidate(record)
                            if proposed is not None:
                                case = {"index": len(record["cases"]), "name": proposed["name"], "request": proposed, "resolved": resolve_case(proposed),
                                        "status": "pending", "run_id": None, "preflight": None, "proposal_reason": reason}
                                record["cases"].append(case)
                                self._save_event(record, reason)
                            else:
                                record["stop_reason"] = reason
                    if case is None:
                        status = "budget_exhausted" if exhausted else "cancelled" if record["status"] == "cancelling" else "completed_with_failures" if any(item["status"] not in ("completed", "prepared") for item in record["cases"]) else "completed"
                        reason = record.get("stop_reason") or "Campaign finished; saved case evidence remains available"
                        if record.get("mode") == "optimisation" and not record["search"]["feasible_count"]:
                            reason += "; no evaluated case satisfied the approved quality/constraints"
                        record.update(status=status, active_run_id=None, reason=reason, updated_at=now())
                        self._save_event(record, record["reason"])
                        return
                    if not case.get("run_id"):
                        # Recover a submission committed before a campaign-state write.
                        submission_key = f"campaign:{key}:{case['index']}"
                        recovered = self.app.find_submission(submission_key)
                        if recovered:
                            case.update(run_id=recovered, status="running", started_at=now(), active_seconds=0)
                            record["active_run_id"] = recovered
                    if not case.get("run_id") and record["status"] == "pausing":
                        record.update(status="paused", active_run_id=None, updated_at=now())
                        self.store.save("campaigns", record)
                        return
                    if not case.get("run_id") and record["status"] == "cancelling":
                        for pending in record["cases"]:
                            if pending["status"] not in FINAL_CASES:
                                pending["status"] = "skipped_budget" if exhausted else "cancelled"
                        record.update(status="budget_exhausted" if exhausted else "cancelled", active_run_id=None, reason=cancel_reason, updated_at=now())
                        self.store.save("campaigns", record)
                        return
                    self.store.save("campaigns", record)
                if not case.get("run_id"):
                    # Recheck current machine/workload before spending native compute.
                    if self.app.active_job_id:
                        with self.lock:
                            record = self.store.read("campaigns", key)
                            if record["status"] == "running":
                                record.update(status="waiting", reason="Waiting for the shared solver worker; manual job is preserved")
                                self.store.save("campaigns", record)
                        time.sleep(.2)
                        continue
                    try:
                        if record.get("mode") == "optimisation":
                            valid_candidate(case["request"], record["optimisation"])
                        preview = self.app.preflight.evaluate(case["request"], solver=self.app.solver_status())
                        violations = self._limits(preview, record["budgets"])
                        if violations:
                            with self.lock:
                                record = self.store.read("campaigns", key)
                                record["cases"][case["index"]].update(status="rejected_limits", error="; ".join(violations), preflight={"mesh": preview["mesh"], "outputs": preview["outputs"], "risk": preview["risk"], "limit_violations": violations})
                                self._save_event(record, f"Candidate {case['index'] + 1} exceeds approved workload limits")
                            continue
                        with self.lock:
                            record = self.store.read("campaigns", key)
                            if record["status"] in ("pausing", "cancelling") or revision(record) != record["approved_revision"]:
                                continue
                            if record["elapsed_seconds"] + time.monotonic() - last_tick >= record["budgets"]["total_seconds"]:
                                continue
                            result = self.app.submit(case["request"], record["action"], submission_key=f"campaign:{key}:{case['index']}")
                            candidate = record["cases"][case["index"]]
                            candidate["preflight"] = {"mesh": preview["mesh"], "outputs": preview["outputs"], "risk": preview["risk"],
                                                       "warnings": preview["warnings"], "limit_violations": []}
                            candidate.update(status="running", run_id=result["id"], started_at=now(), active_seconds=0)
                            record.update(status="running", active_run_id=result["id"], reason=f"Running candidate {case['index'] + 1} of {len(record['cases'])}")
                            self._save_event(record, record["reason"])
                    except RuntimeError as error:
                        # Preflight busy or manual admission race is retried without a model call.
                        if "Another" in str(error):
                            time.sleep(.2)
                            continue
                        raise
                    except ValueError as error:
                        with self.lock:
                            record = self.store.read("campaigns", key)
                            record["cases"][case["index"]].update(status="failed", error="Preflight/input rejection: " + str(error))
                            self._save_event(record, f"Candidate {case['index'] + 1} rejected before native execution: {error}")
                        continue
                    continue
                run_id = case["run_id"]
                state = self.app.state(run_id)
                with self.lock:
                    record = self.store.read("campaigns", key)
                    candidate = record["cases"][case["index"]]
                    per_case_timeout = candidate["active_seconds"] >= record["budgets"]["per_case_seconds"]
                    should_cancel = record["status"] == "cancelling" or per_case_timeout
                    if per_case_timeout:
                        candidate["timeout_requested"] = True
                    if should_cancel and not state["worker_stopped"]:
                        try:
                            self.app.cancel(run_id)
                        except CancellationConflict:
                            # A completion race is reconciled from final state below.
                            pass
                    if state["worker_stopped"] and state["status"] in ("completed", "failed", "cancelled", "prepared"):
                        outcome = "timed_out" if candidate.get("timeout_requested") else state["status"]
                        candidate.update(status=outcome, finished_at=now(), result=run_evidence(self.app, run_id))
                        if state.get("error"):
                            candidate["error"] = state["error"]["message"]
                        if record.get("mode") == "optimisation":
                            update_search(record)
                        record["active_run_id"] = None
                        self._save_event(record, f"Candidate {case['index'] + 1}: {outcome}")
                    else:
                        self.store.save("campaigns", record)
                time.sleep(.2)
        except Exception as error:
            # A coordinator/evidence failure must not abandon its native worker.
            # Reconcile the committed submission key as well as the saved case ID.
            with self.lock:
                record = self.store.read("campaigns", key)
                owned_ids = {candidate.get("run_id") or self.app.find_submission(f"campaign:{key}:{candidate['index']}")
                             for candidate in record["cases"]}
                active_id = self.app.active_job_id
                if active_id and active_id in owned_ids:
                    record.update(status="cancelling", reason="Campaign coordinator failed; stopping its owned worker: " + str(error))
                    self._save_event(record, record["reason"])
            if active_id and active_id in owned_ids:
                try:
                    self.app.cancel(active_id)
                except CancellationConflict:
                    pass
                while not self.app.state(active_id)["worker_stopped"]:
                    time.sleep(.1)
            with self.lock:
                record = self.store.read("campaigns", key)
                for candidate in record["cases"]:
                    if candidate.get("run_id") == active_id and candidate["status"] not in FINAL_CASES:
                        candidate.update(status=self.app.state(active_id)["status"], finished_at=now(), error="Coordinator failed: " + str(error))
                record.update(status="failed", active_run_id=None, reason=str(error), updated_at=now())
                self._save_event(record, "Campaign worker stopped: " + str(error))
