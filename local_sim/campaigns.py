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
from .agent_analysis import run_evidence, read_history
from .study_journal import review_context, controller_review, decision_for, trial_name, changes
from .optimisation import design_key
from .agent_study import canonical_request, material_fingerprint, check_request, departures, disk_boundary, StudyBoundary

DEFAULT_BUDGETS = {"max_cases": 10, "per_case_seconds": 900, "total_seconds": 3600,
                   "max_nodes": 20000, "max_triangles": 40000, "max_animation_frames": 121,
                   "max_disk_mb": 10240, "min_free_disk_mb": 1024}
BOUNDS = {"max_cases": (1, None), "per_case_seconds": (0, 14400), "total_seconds": (0, 86400),
          "max_nodes": (1, 200000), "max_triangles": (1, 400000), "max_animation_frames": (0, 1001),
          "max_disk_mb": (0, 1048576), "min_free_disk_mb": (0, 1048576)}
FINAL_CASES = {"completed", "prepared", "failed", "cancelled", "timed_out", "rejected_limits", "skipped_budget"}
ACTIVE = {"running", "waiting", "cancelling", "pausing"}


def budgets(value):
    if not isinstance(value, dict) or set(value) - set(BOUNDS):
        raise ValueError("Unknown or invalid campaign budget fields")
    result = {**DEFAULT_BUDGETS, **value}
    for key, (minimum, maximum) in BOUNDS.items():
        number = result[key]
        if (isinstance(number, bool) or not isinstance(number, (int, float))
                or isinstance(number, float) and not math.isfinite(number)
                or number != int(number) or number < minimum
                or maximum is not None and number > maximum):
            requirement = f"at least {minimum}" if maximum is None else f"between {minimum} and {maximum}"
            raise ValueError(f"{key}: use an integer {requirement}")
        result[key] = int(number)
    return result


def revision(record):
    if record.get("mode") == "agent":
        return digest({key: record[key] for key in ("title", "objective", "action", "budgets", "mode", "agent_study")})
    if record.get("mode") == "optimisation":
        return digest({key: record[key] for key in ("title", "objective", "action", "budgets", "mode", "optimisation")})
    return digest({key: record[key] for key in ("title", "objective", "action", "budgets")} | {
        "requests": [candidate["request"] for candidate in record["cases"]]})


def summary(record):
    return {key: record.get(key) for key in ("id", "title", "objective", "action", "status", "created_at", "updated_at",
                                             "elapsed_seconds", "active_run_id", "reason")} | {
        "mode": record.get("mode", "batch"), "case_count": record["budgets"]["max_cases"] if record.get("mode") in ("optimisation", "agent") else len(record["cases"]),
        "best_run_id": (record.get("search") or {}).get("best_run_id"),
        "finished_count": sum(case["status"] in FINAL_CASES for case in record["cases"])}


class CampaignManager:
    def __init__(self, app, store):
        self.app, self.store = app, store
        self.lock = threading.RLock()
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="agent-campaign")
        self.futures = {}
        self.shutdown_event = threading.Event()
        self.reviewer = None
        self.researcher = None
        for record in store.list("campaigns"):
            if record["status"] in ACTIVE:
                record.update(status="interrupted", reason="Server restarted. Review the recorded run before resuming the remaining queue.", updated_at=now())
                store.save("campaigns", record)

    def close(self):
        self.shutdown_event.set()
        self.executor.shutdown(wait=True)

    def create(self, requests, *, title="Imported experiment campaign", objective="", action="run", limits=None, source_ids=None):
        if not isinstance(requests, list) or not requests:
            raise ValueError("Create a campaign with at least one configuration")
        if action not in ("prepare", "run"):
            raise ValueError("Campaign action must be prepare or run")
        if not isinstance(title, str) or not title.strip() or len(title) > 120 or not isinstance(objective, str) or len(objective) > 2000:
            raise ValueError("Provide a title of 1–120 characters and an objective up to 2000 characters")
        limit = budgets(limits if limits is not None else {})
        if len(requests) > limit["max_cases"]:
            raise ValueError("Candidate count exceeds max_cases; review the budget")
        cases = []
        campaign_id = identifier()
        for index, request in enumerate(requests):
            request = deepcopy(request)
            source_name = request.get("name", "case")
            request["name"] = trial_name({"id": campaign_id, "title": title}, index, source_name)
            try:
                resolved = resolve_case(request)
            except (ValueError, TypeError, KeyError) as error:
                raise ValueError(f"Candidate {index + 1}: {error}") from None
            cases.append({"index": index, "name": resolved["name"], "request": deepcopy(request), "resolved": resolved,
                          "status": "pending", "run_id": None, "preflight": None, "source_name": source_name,
                          "decision": {"source": "approved_batch", "rationale": "Run the user-approved batch configuration in its supplied order.",
                                       "changes": changes(requests[max(0, index - 1)], request) if index else [], "created_at": now()}})
        record = {"id": campaign_id, "title": title.strip(), "objective": objective, "action": action, "budgets": limit,
                  "cases": cases, "source_ids": source_ids or [], "status": "draft", "created_at": now(), "updated_at": now(),
                  "elapsed_seconds": 0, "active_run_id": None, "reason": "Review inputs and workload; execution requires approval", "events": []}
        record["revision"] = revision(record)
        return self.store.save("campaigns", record)

    def _limits(self, preview, limit):
        fields = {"max_nodes": preview["mesh"]["node_count"], "max_triangles": preview["mesh"]["triangle_count"],
                  "max_animation_frames": preview["outputs"]["requested_frames"]}
        return [f"{key}: {value:,} exceeds approved limit {limit[key]:,}" for key, value in fields.items() if limit[key] and value > limit[key]]

    def create_optimisation(self, specification, *, title="Bounded design optimisation", limits=None, source_ids=None):
        spec = validate_spec(specification)
        record = self.create([spec["baseline"]], title=title, objective="Bounded search over explicitly approved design values", limits=limits, source_ids=source_ids)
        record.update(mode="optimisation", optimisation=spec, reason="Review the baseline, permitted design values, objective, constraints, quality policy and budgets")
        record["cases"][0]["decision"].update(source="approved_baseline", rationale="Measure the approved baseline before selecting any design change.")
        record["revision"] = revision(record)
        update_search(record)
        return self.store.save("campaigns", record)

    def create_agent_study(self, request, *, title, objective, instructions="", rationale="Agent-selected baseline", limits=None, source_ids=None):
        if not isinstance(instructions, str) or len(instructions) > 12000:
            raise ValueError("Study instructions must be text within 12000 characters")
        baseline = canonical_request(request)
        record = self.create([baseline], title=title, objective=objective, limits=limits, source_ids=source_ids)
        record.update(mode="agent", agent_study={"baseline": baseline, "material_sha256": material_fingerprint(baseline),
                      "instructions": instructions, "policy": "agent chooses; resource and material supervision only"},
                      notebook="", agent_steps=[], reason="Agent-led study; review the exact baseline and resource limits")
        record["cases"][0]["decision"].update(source="llm", rationale=rationale,
                    request_sha256=digest(record["cases"][0]["request"]))
        record["revision"] = revision(record)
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
            if record.get("mode") == "agent":
                check_request(record, case["request"], launching=True)
            preview = self.app.preflight.evaluate(case["request"], solver=self.app.solver_status())
            violations = self._limits(preview, record["budgets"])
            if record.get("mode") == "agent":
                problem = disk_boundary(record, self.app, preview)
                if problem:
                    violations.append(problem)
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
            if latest.get("mode") in ("optimisation", "agent"):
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
                if (record["budgets"]["total_seconds"] > 0 and record["elapsed_seconds"] >= record["budgets"]["total_seconds"]):
                    raise RuntimeError("The approved time budget is exhausted; create a new campaign")
                record.update(status="running", reason="Resuming the remaining approved queue", updated_at=now())
                self._save_event(record, "Study explicitly resumed; resource and material limits unchanged")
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
        record["events"] = record["events"] + [{"time": now(), "message": message}]
        return self.store.save("campaigns", record)

    def _review_pending(self, key, last_tick):
        """Review outside the coordinator lock, so cancel/pause/read stay live."""
        if self.store.read("campaigns", key).get("mode") == "agent":
            return self._review_agent(key, last_tick)
        with self.lock:
            record = self.store.read("campaigns", key)
            if (record["status"] not in ("running", "waiting") or revision(record) != record["approved_revision"] or
                    (record["budgets"]["total_seconds"] > 0 and record["elapsed_seconds"] + time.monotonic() - last_tick >= record["budgets"]["total_seconds"])):
                return False
            case = next((c for c in record["cases"] if c["status"] in FINAL_CASES and c.get("review", {}).get("status") != "completed"), None)
            if case is None:
                return False
            if record.get("mode") == "optimisation":
                update_search(record)
            context = review_context(record, case)
            index = case["index"]
            case["review"] = {"status": "reviewing", "started_at": now(), "public_text": "", "input_snapshot": context}
            record.update(phase="reviewing", review_case_index=index, active_run_id=None,
                          reason=f"Reviewing trial {index + 1}: measured results, eligibility and next approved design")
            self._save_event(record, record["reason"])
        def cancelled():
            latest = self.store.read("campaigns", key)
            return (self.shutdown_event.is_set() or latest["status"] in ("pausing", "cancelling") or
                    revision(latest) != latest["approved_revision"] or
                    (latest["budgets"]["total_seconds"] > 0 and latest["elapsed_seconds"] + time.monotonic() - last_tick >= latest["budgets"]["total_seconds"]))
        last_write = 0
        public = []
        def on_text(text):
            nonlocal last_write
            public.append(text)
            if time.monotonic() - last_write < .4:
                return
            with self.lock:
                latest = self.store.read("campaigns", key)
                latest["cases"][index]["review"]["public_text"] = "".join(public)[:6000]
                self.store.save("campaigns", latest)
            last_write = time.monotonic()
        try:
            if self.reviewer is not None and record.get("llm"):
                review = self.reviewer(context, record["llm"], cancelled=cancelled, on_text=on_text)
            else:
                review = controller_review(context)
            decision = decision_for(context, review)
        except Exception as error:
            review = controller_review(context, error)
            decision = decision_for(context, review)
        with self.lock:
            latest = self.store.read("campaigns", key)
            started = latest["cases"][index]["review"]["started_at"]
            latest["cases"][index]["review"] = {**review, "started_at": started, "input_snapshot": context,
                                                "public_text": "".join(public)[:6000], "decision": decision}
            if latest.get("mode") != "optimisation":
                pending = next((c for c in latest["cases"] if c["status"] == "pending"), None)
                if pending is not None:
                    pending["decision"] = deepcopy(decision)
            latest.update(phase="reviewed", review_case_index=None)
            source = "LLM" if review["source"] == "llm" else "Controller fallback" if review.get("error") else "Controller"
            self._save_event(latest, f"Trial {index + 1} review saved ({source}); " + ("next design selected within approved values" if decision["next_request"] else "no next design: " + str(context["controller_stop_reason"])))
        return True

    def _review_agent(self, key, last_tick):
        with self.lock:
            record = self.store.read("campaigns", key)
            if record["status"] not in ("running", "waiting") or revision(record) != record["approved_revision"]:
                return False
            if (record["budgets"]["total_seconds"] > 0 and record["elapsed_seconds"] + time.monotonic() - last_tick >= record["budgets"]["total_seconds"]):
                return False
            case = next((c for c in record["cases"] if c["status"] in FINAL_CASES and c.get("review", {}).get("status") != "completed"), None)
            if case is None:
                return False
            index = case["index"]
            case["review"] = {"status": "reviewing", "source": "llm", "started_at": now()}
            record.update(phase="reviewing", review_case_index=index, active_run_id=None,
                          reason=f"Agent investigating trial {index + 1} and choosing its own next action")
            self._save_event(record, record["reason"])
        def cancelled():
            latest = self.store.read("campaigns", key)
            return (self.shutdown_event.is_set() or latest["status"] not in ("running", "waiting") or
                    revision(latest) != latest["approved_revision"] or
                    (latest["budgets"]["total_seconds"] > 0 and latest["elapsed_seconds"] + time.monotonic() - last_tick >= latest["budgets"]["total_seconds"]))
        def on_step(step):
            with self.lock:
                latest = self.store.read("campaigns", key)
                latest.setdefault("agent_steps", []).append({"time": now(), **deepcopy(step)})
                if step.get("message"):
                    latest["cases"][index]["review"]["public_text"] = step["message"]
                    latest["reason"] = step["message"]
                self.store.save("campaigns", latest)
        try:
            if self.researcher is None or not record.get("llm"):
                raise RuntimeError("Agent research model is unavailable; no automatic search fallback exists")
            review = self.researcher(record, deepcopy(case), cancelled=cancelled, on_step=on_step)
            if cancelled():
                return False
            if review.get("source") != "llm" or not isinstance(review.get("decision"), dict):
                raise ValueError("Agent must author its own study decision")
            proposed = review["decision"].get("next_request")
            if proposed:
                check_request(record, proposed, launching=True)
        except Exception as error:
            with self.lock:
                latest = self.store.read("campaigns", key)
                latest["cases"][index]["review"].update(status="blocked" if isinstance(error, StudyBoundary) else "failed", error=str(error))
                # Preserve cancellation/shutdown/time-budget handling in the worker.
                if not cancelled():
                    latest.update(status="paused", phase="blocked" if isinstance(error, StudyBoundary) else "agent_error",
                                  reason=str(error) + "; no replacement experiment was selected")
                self._save_event(latest, latest["reason"])
            return False
        with self.lock:
            latest = self.store.read("campaigns", key)
            review["started_at"] = latest["cases"][index]["review"]["started_at"]
            latest["cases"][index]["review"] = review
            if review.get("notebook"):
                latest["notebook"] = review["notebook"]
            if review.get("best_run_id"):
                best = next(c for c in latest["cases"] if c.get("run_id") == review["best_run_id"])
                latest["search"] = {"best_run_id": best["run_id"], "best_index": best["index"], "source": "llm",
                                    "scope": "Agent-selected measured result; no automatic ranking or certification"}
            latest.update(phase="reviewed", review_case_index=None)
            self._save_event(latest, "Agent decision saved: " + review["rationale"])
        return True

    def _run(self, key):
        last_tick = time.monotonic()
        last_disk_check = 0
        cancel_reason = None
        try:
            while True:
                if self._review_pending(key, last_tick):
                    continue
                with self.lock:
                    record = self.store.read("campaigns", key)
                    if record["status"] in ("paused", "interrupted"):
                        record["elapsed_seconds"] += max(0, time.monotonic() - last_tick)
                        self.store.save("campaigns", record)
                        return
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
                    exhausted = (record["budgets"]["total_seconds"] > 0 and record["elapsed_seconds"] >= record["budgets"]["total_seconds"])
                    if record.get("mode") == "agent" and tick - last_disk_check >= 2:
                        last_disk_check = tick
                        disk_problem = disk_boundary(record, self.app)
                        if disk_problem:
                            cancel_reason = disk_problem
                            record["status"] = "cancelling"
                    if exhausted:
                        cancel_reason = "Campaign active-time budget exhausted"
                        record["status"] = "cancelling"
                    if record["status"] == "cancelling" and cancel_reason is None:
                        cancel_reason = "Campaign cancelled by the user"
                    case = next((candidate for candidate in record["cases"] if candidate["status"] not in FINAL_CASES), None)
                    if case is None and record.get("mode") == "agent":
                        if record["status"] == "pausing":
                            record.update(status="paused", active_run_id=None, reason="Paused before the next agent decision")
                            self.store.save("campaigns", record)
                            return
                        if record["status"] != "cancelling":
                            decision = deepcopy(record["cases"][-1].get("review", {}).get("decision") or {})
                            proposed = decision.get("next_request")
                            if proposed:
                                check_request(record, proposed, launching=True)
                                proposed["name"] = trial_name(record, len(record["cases"]), proposed["name"])
                                decision["request_sha256"] = digest(proposed)
                                case = {"index": len(record["cases"]), "name": proposed["name"], "request": proposed,
                                        "resolved": resolve_case(proposed), "status": "pending", "run_id": None, "preflight": None,
                                        "decision": decision, "setting_departures": departures(record["agent_study"]["baseline"], proposed)}
                                record["cases"].append(case)
                                self._save_event(record, "Agent-proposed experiment queued: " + decision["rationale"])
                            else:
                                record["stop_reason"] = decision.get("controller_stop_reason") or "Agent finished the investigation"
                    if case is None and record.get("mode") == "optimisation":
                        update_search(record)
                        if record["status"] == "pausing" and not exhausted:
                            record.update(status="paused", active_run_id=None, reason="Paused before proposing another design", updated_at=now())
                            self.store.save("campaigns", record)
                            return
                        if record["status"] != "cancelling":
                            proposed, reason = next_candidate(record)
                            if proposed is not None:
                                previous = record["cases"][-1] if record["cases"] else None
                                decision = deepcopy((previous or {}).get("review", {}).get("decision") or {})
                                selected = decision.get("next_request")
                                if selected:
                                    valid_candidate(selected, record["optimisation"])
                                    tried = {design_key(c["request"], record["optimisation"]) for c in record["cases"]}
                                    if design_key(selected, record["optimisation"]) in tried:
                                        raise ValueError("Reviewer attempted to repeat an evaluated design")
                                    proposed = deepcopy(selected)
                                    reason = decision["rationale"]
                                proposed["name"] = trial_name(record, len(record["cases"]), proposed["name"])
                                case = {"index": len(record["cases"]), "name": proposed["name"], "request": proposed, "resolved": resolve_case(proposed),
                                        "status": "pending", "run_id": None, "preflight": None, "proposal_reason": reason, "decision": decision}
                                record["cases"].append(case)
                                self._save_event(record, reason)
                            else:
                                record["stop_reason"] = reason
                    if case is None:
                        status = "budget_exhausted" if exhausted else "cancelled" if record["status"] == "cancelling" else "completed_with_failures" if any(item["status"] not in ("completed", "prepared") for item in record["cases"]) else "completed"
                        reason = cancel_reason or record.get("stop_reason") or "Campaign finished; saved case evidence remains available"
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
                        if record.get("mode") == "agent":
                            check_request(record, case["request"], launching=True)
                        preview = self.app.preflight.evaluate(case["request"], solver=self.app.solver_status())
                        violations = self._limits(preview, record["budgets"])
                        if record.get("mode") == "agent":
                            disk = disk_boundary(record, self.app, preview)
                            if disk:
                                violations.append(disk)
                            if violations:
                                raise StudyBoundary("Resource boundary: " + "; ".join(violations))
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
                            if (record["budgets"]["total_seconds"] > 0 and record["elapsed_seconds"] + time.monotonic() - last_tick >= record["budgets"]["total_seconds"]):
                                continue
                            if record.get("mode") == "agent":
                                check_request(record, case["request"], launching=True)
                            result = self.app.submit(case["request"], record["action"], submission_key=f"campaign:{key}:{case['index']}")
                            candidate = record["cases"][case["index"]]
                            candidate["preflight"] = {"mesh": preview["mesh"], "outputs": preview["outputs"], "risk": preview["risk"],
                                                       "warnings": preview["warnings"], "limit_violations": [], "request_sha256": digest(case["request"])}
                            candidate.update(status="running", run_id=result["id"], started_at=now(), active_seconds=0)
                            record.update(status="running", phase="simulating", active_run_id=result["id"], reason=f"Running trial {case['index'] + 1} of at most {record['budgets']['max_cases']}")
                            self._save_event(record, record["reason"])
                    except StudyBoundary as error:
                        with self.lock:
                            record = self.store.read("campaigns", key)
                            record.update(status="paused", phase="blocked", reason=str(error))
                            self._save_event(record, str(error))
                        return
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
                    per_case_timeout = (record["budgets"]["per_case_seconds"] > 0 and candidate["active_seconds"] >= record["budgets"]["per_case_seconds"])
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
                        if outcome == "completed":
                            try:
                                candidate["history_preview"] = read_history(self.app, run_id, ["time_s", "contact_force_n"], max_points=80)
                            except (OSError, ValueError, KeyError):
                                candidate["history_preview"] = None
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
