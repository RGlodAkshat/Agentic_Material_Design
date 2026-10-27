"""Agent persistence, imports, admission and bounded campaigns without cloud fees."""
from copy import deepcopy
import http.client
import json
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from local_sim.agent import AgentService
from local_sim.agent_analysis import compare_runs, read_history
from local_sim.agent_imports import import_document
from local_sim.agent_storage import AgentStore, identifier
from local_sim.campaigns import CampaignManager, revision
from local_sim.config import resolve_case
from local_sim.pipeline import _save, _state
from local_sim.web import SimulationApp, create_server


def request(name="Tiny agent case"):
    return {"schema_version": 2, "name": name, "test_type": "impact", "specimen": {
        "topology": "gyroid", "dimensions_mm": [20, 20, 20], "cells_per_axis": [1, 1, 1],
        "samples_per_cell": 6, "shell_wall_thickness_mm": .5}, "material": {"id": "pla_assumed"},
        "animation_intervals": 3, "history_intervals": 10}


class FakeSolver:
    threads = 1
    target = "win64"
    lima_instance = None

    def _executable(self, name):
        return Path(".")


class FakeProvider:
    def __init__(self, replies=None):
        self.replies = replies or [{"text": "Evidence reviewed.", "calls": [], "tokens": 10}]
        self.messages = []

    def status(self):
        return {"configured": True, "model": "test-provider", "project": "test"}

    def generate(self, messages, system, declarations, **kwargs):
        self.messages.append(deepcopy(messages))
        self.last_system = system
        return deepcopy(self.replies.pop(0))


def function_reply(name, args):
    return {"calls": [{"name": name, "args": args}], "content": {"role": "model", "parts": [{"function_call": {"name": name, "args": args}}]}, "text": "", "tokens": 5}


class AgentTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.app = SimulationApp(self.root, solver=FakeSolver())
        self.addCleanup(self.app.close)
        self.store = AgentStore(self.app.jobs / "_agent")
        self.tracked = []
        self.duration = .08
        self.fail_first = False
        self.worker_gate = None
        self.app._work = self.fake_work

    def fake_work(self, key, action):
        directory = self.app.directory(key)
        directory.mkdir(exist_ok=True)
        job = json.loads((directory.parent / "job.json").read_text())
        token = self.app.cancellations[key]
        self.tracked.append((key, time.monotonic()))
        _save(directory / "request.json", job["request"])
        _save(directory / "case.json", resolve_case(job["request"]))
        _state(directory, "solving" if action == "run" else "preparing")
        deadline = time.monotonic() + self.duration
        while (time.monotonic() < deadline or self.worker_gate is not None and not self.worker_gate.is_set()) and not token.event.is_set():
            time.sleep(.01)
        if token.event.is_set():
            status = "cancelled"
        elif self.fail_first and len(self.tracked) == 1:
            status = "failed"
        else:
            status = "completed" if action == "run" else "prepared"
        if status == "completed":
            _save(directory / "summary.json", {"metrics": {"peak_contact_force_n": 12.5, "maximum_compression_mm": .25},
                    "numerical_status": "checks_incomplete", "experimental_validation": False, "checks": [], "notes": []})
        _state(directory, status, **({"error": {"type": "TestFailure", "message": "A preserved failed case"}} if status == "failed" else {}))
        with self.app.lock:
            job["status"] = status
            _save(directory.parent / "job.json", job)
            self.app.cancellations.pop(key, None)
            if self.app.active_job_id == key:
                self.app.active_job_id = None

    def manager(self):
        manager = CampaignManager(self.app, self.store)
        self.addCleanup(manager.close)
        return manager

    def approve(self, manager, cases=None, **kwargs):
        draft = manager.create(cases or [request()], **kwargs)
        checked = manager.preview(draft["id"])
        manager.approve(draft["id"], checked["revision"])
        return draft["id"]

    def wait(self, function, condition, timeout=6):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            value = function()
            if condition(value):
                return value
            time.sleep(.02)
        self.fail("Timed out: " + repr(value))

    def test_memory_is_markdown_versioned_and_optimistically_locked(self):
        memory = self.store.memory()
        updated = self.store.write_memory(memory["text"] + "\nImpact comes first.\n", memory["revision"])
        self.assertIn("Impact comes first", updated["text"])
        self.assertEqual(len(list((self.store.root / "memory_history").glob("*.md"))), 1)
        with self.assertRaises(RuntimeError):
            self.store.write_memory("Overwrite stale memory", memory["revision"])
        self.assertEqual(AgentStore(self.store.root).memory()["revision"], updated["revision"])
        for kind, key in [("sessions", "../.env"), ("unknown", identifier())]:
            with self.assertRaises(ValueError):
                self.store.path(kind, key)

    def test_import_json_csv_txt_and_invalid_rows_are_explicit(self):
        for filename, text in [
            ("cases.json", json.dumps({"configurations": [request()]})),
            ("cases.jsonl", json.dumps(request())),
            ("cases.txt", 'name = Tiny text case\ntest_type = impact\nspecimen.topology = gyroid\nspecimen.dimensions_mm = [20,20,20]\nspecimen.cells_per_axis = [1,1,1]\nspecimen.samples_per_cell = 6\nspecimen.shell_wall_thickness_mm = 0.5'),
            ("cases.csv", 'name,test_type,specimen.topology,specimen.dimensions_mm,specimen.cells_per_axis,specimen.samples_per_cell,specimen.shell_wall_thickness_mm\nCSV case,impact,gyroid,"[20,20,20]","[1,1,1]",6,0.5\n')]:
            with self.subTest(filename=filename):
                imported = import_document(self.store, filename, text)
                self.assertEqual(len(imported["cases"]), 1)
                self.assertTrue(imported["validations"][0]["valid"])
        bad = request()
        bad["specimen"]["samples_per_cell"] = 1000
        imported = import_document(self.store, "bad.json", json.dumps([request(), bad]))
        self.assertEqual([item["valid"] for item in imported["validations"]], [True, False])
        self.assertIn("error", imported["validations"][1])
        data = import_document(self.store, "measurements.csv", "force_n,displacement_mm\n12,0.2")
        self.assertEqual(data["format"], "CSV dataset")
        self.assertEqual(data["cases"], [])
        multiple = import_document(self.store, "multiple.jsonl", json.dumps(request("First")) + "\n" + json.dumps(request("Second")))
        self.assertEqual(len(multiple["cases"]), 2)
        self.assertTrue(all(item["valid"] for item in multiple["validations"]))

    def test_import_paths_and_byte_limit_without_fixed_case_ceiling(self):
        for filename in ("../bad.json", "C:\\bad.txt", ".env", "bad.exe"):
            with self.assertRaises(ValueError):
                import_document(self.store, filename, "hello")
        with self.assertRaises(ValueError):
            import_document(self.store, "huge.txt", "a" * 262145)
        imported = import_document(self.store, "large_batch.json", json.dumps([request()] * 21))
        self.assertEqual(len(imported["cases"]), 21)
        self.assertEqual(imported["notes"], [])
        self.assertTrue(all(item["valid"] for item in imported["validations"]))
        self.assertIsNone(self.app.active_job_id)

    def test_draft_and_preview_never_submit_and_approval_requires_exact_revision(self):
        manager = self.manager()
        draft = manager.create([request()])
        with self.assertRaises(ValueError):
            manager.approve(draft["id"], draft["revision"])
        checked = manager.preview(draft["id"])
        self.assertEqual(checked["cases"][0]["preflight"]["mesh"]["node_count"], 236)
        self.assertEqual(self.tracked, [])
        with self.assertRaises(RuntimeError):
            manager.approve(draft["id"], "stale-revision")
        checked["budgets"]["max_nodes"] += 1
        self.store.save("campaigns", checked)
        with self.assertRaises(RuntimeError):
            manager.approve(draft["id"], draft["revision"])

    def test_workload_limits_block_approval_before_solver(self):
        manager = self.manager()
        draft = manager.create([request()], limits={"max_nodes": 10})
        checked = manager.preview(draft["id"])
        self.assertTrue(checked["cases"][0]["preflight"]["limit_violations"])
        with self.assertRaises(ValueError):
            manager.approve(draft["id"], draft["revision"])
        self.assertEqual(self.tracked, [])
        with self.assertRaises(ValueError):
            manager.create([request()], limits=[])

    def test_two_cases_run_sequentially_and_duplicate_approval_does_not_repeat(self):
        manager = self.manager()
        key = self.approve(manager, [request("First"), request("Second")])
        record = self.wait(lambda: self.store.read("campaigns", key), lambda value: value["status"] == "completed")
        self.assertEqual([case["status"] for case in record["cases"]], ["completed", "completed"])
        self.assertEqual(len(self.tracked), 2)
        self.assertGreater(self.tracked[1][1] - self.tracked[0][1], self.duration)
        self.assertFalse(record["cases"][0]["result"]["experimental_validation"])
        with self.assertRaises(RuntimeError):
            manager.approve(key, record["revision"])
        existing = self.app.submit(record["cases"][0]["request"], "run", submission_key=f"campaign:{key}:0")
        self.assertEqual(existing["id"], record["cases"][0]["run_id"])
        self.assertEqual(len(self.tracked), 2)

    def test_cancel_stops_owned_case_and_never_submits_next(self):
        self.duration = 2
        manager = self.manager()
        key = self.approve(manager, [request("First"), request("Second")])
        self.wait(lambda: self.store.read("campaigns", key), lambda value: value.get("active_run_id") is not None)
        manager.control(key, "cancel")
        record = self.wait(lambda: self.store.read("campaigns", key), lambda value: value["status"] == "cancelled")
        self.assertEqual(record["cases"][0]["status"], "cancelled")
        self.assertIsNone(record["cases"][1]["run_id"])
        self.assertIsNone(self.app.active_job_id)

    def test_pause_finishes_current_then_resume_remaining_without_repetition(self):
        manager = self.manager()
        # Hold the first case until pause is requested; wall-clock sleeps race
        # with Windows scheduling and filesystem retries on busy machines.
        self.worker_gate = threading.Event()
        self.addCleanup(self.worker_gate.set)
        key = self.approve(manager, [request("First"), request("Second")])
        self.wait(lambda: self.store.read("campaigns", key), lambda value: value.get("active_run_id") is not None)
        manager.control(key, "pause")
        self.worker_gate.set()
        paused = self.wait(lambda: self.store.read("campaigns", key), lambda value: value["status"] == "paused")
        self.assertEqual(paused["cases"][0]["status"], "completed")
        self.assertIsNone(paused["cases"][1]["run_id"])
        manager.control(key, "resume")
        self.wait(lambda: self.store.read("campaigns", key), lambda value: value["status"] == "completed")
        self.assertEqual(len(self.tracked), 2)

    def test_coordinator_error_stops_owned_worker_and_keeps_remaining_cases_unsubmitted(self):
        self.duration = 3
        manager = self.manager()
        real_state = self.app.state
        injected = threading.Event()

        def broken_once(key):
            if self.app.active_job_id == key and not injected.is_set():
                injected.set()
                raise RuntimeError("Injected coordinator read failure")
            return real_state(key)

        self.app.state = broken_once
        key = self.approve(manager, [request("First"), request("Second")])
        record = self.wait(lambda: self.store.read("campaigns", key), lambda value: value["status"] == "failed")
        self.assertTrue(injected.is_set())
        self.assertIsNone(self.app.active_job_id)
        self.assertIsNone(record["active_run_id"])
        self.assertEqual(record["cases"][0]["status"], "cancelled")
        self.assertIsNone(record["cases"][1]["run_id"])

    def test_per_case_timeout_and_total_budget_are_enforced(self):
        self.duration = 3
        manager = self.manager()
        key = self.approve(manager, limits={"per_case_seconds": 1, "total_seconds": 10})
        record = self.wait(lambda: self.store.read("campaigns", key), lambda value: value["status"] == "completed_with_failures")
        self.assertEqual(record["cases"][0]["status"], "timed_out")
        self.assertGreaterEqual(record["elapsed_seconds"], 1)
        key = self.approve(manager, [request("Budget first"), request("Budget second")], limits={"per_case_seconds": 10, "total_seconds": 1})
        record = self.wait(lambda: self.store.read("campaigns", key), lambda value: value["status"] == "budget_exhausted")
        self.assertIsNone(record["cases"][1]["run_id"])
        self.assertIsNone(self.app.active_job_id)

    def test_manual_job_is_preserved_when_waiting_campaign_cancelled(self):
        self.duration = .7
        manual = self.app.submit(request("Manual case"), "run")
        manager = self.manager()
        key = self.approve(manager)
        self.wait(lambda: self.store.read("campaigns", key), lambda value: value["status"] == "waiting")
        manager.control(key, "cancel")
        self.wait(lambda: self.store.read("campaigns", key), lambda value: value["status"] == "cancelled")
        self.assertFalse(self.app.cancellations[manual["id"]].event.is_set())
        self.assertEqual(len(self.tracked), 1)

    def test_failed_candidate_retained_and_next_candidate_can_complete(self):
        self.fail_first = True
        manager = self.manager()
        key = self.approve(manager, [request("Fails"), request("Completes")])
        record = self.wait(lambda: self.store.read("campaigns", key), lambda value: value["status"] == "completed_with_failures")
        self.assertEqual([case["status"] for case in record["cases"]], ["failed", "completed"])
        self.assertIn("preserved failed case", record["cases"][0]["error"])

    def test_recovery_marks_interrupted_and_reconciles_existing_submissions(self):
        manager = self.manager()
        draft = manager.create([request("Old"), request("Remaining")])
        manager.preview(draft["id"])
        old = self.app.submit(request("Old"), "run", submission_key=f"campaign:{draft['id']}:0")
        self.wait(lambda: self.app.state(old["id"]), lambda state: state["worker_stopped"])
        record = self.store.read("campaigns", draft["id"])
        record.update(status="running", approved_revision=revision(record))
        self.store.save("campaigns", record)
        recovered = self.manager()
        self.assertEqual(self.store.read("campaigns", draft["id"])["status"], "interrupted")
        recovered.control(draft["id"], "resume")
        record = self.wait(lambda: self.store.read("campaigns", draft["id"]), lambda value: value["status"] == "completed")
        self.assertEqual(record["cases"][0]["run_id"], old["id"])
        self.assertEqual(len(self.tracked), 2)

    def service(self, provider=None):
        service = AgentService(self.app, self.store.root, provider=provider or FakeProvider())
        self.app._agent = service
        return service

    def test_selected_run_is_read_before_first_answer_even_in_chat_without_model_tools(self):
        key = self.app.submit(request(), "run")["id"]
        self.wait(lambda: self.app.state(key), lambda item: item["worker_stopped"])
        provider = FakeProvider()
        service = self.service(provider)
        turn = service.new_turn("Hi bro can you check this out and tell me tf happened in this test.", run_id=key, mode="chat")
        done = self.wait(lambda: self.store.read("turns", turn["id"]), lambda item: item["worker_stopped"])
        context = done["selected_run_context"]
        self.assertEqual(done["status"], "completed")
        self.assertEqual(done["model_calls"], 1)
        self.assertEqual(done["tool_calls"], 1)  # Deterministic read, no model tool call.
        self.assertEqual(context["run_id"], key)
        self.assertEqual(context["load_status"], "loaded")
        self.assertEqual(context["metrics"]["peak_contact_force_n"], 12.5)
        self.assertEqual(context["metric_display"]["maximum_compression_mm"], "0.25 mm")
        self.assertEqual(context["numerical_status"], "checks_incomplete")
        self.assertFalse(context["experimental_validation"])
        self.assertEqual(context["request"]["specimen"]["samples_per_cell"], 6)
        self.assertNotIn("compression", context["resolved"])
        message = provider.messages[0][-1]
        self.assertEqual(message["role"], "user")
        self.assertIn('"peak_contact_force_n": 12.5', message["parts"][0]["text"])
        self.assertEqual(message["parts"][-1]["text"], "Hi bro can you check this out and tell me tf happened in this test.")
        self.assertTrue(any(event.get("automatic") and event.get("kind") == "observation" and event.get("run_id") == key for event in done["events"]))
        self.assertEqual(len(self.tracked), 1)  # Reading never submits another solver.

        # A fresh unattached question must not reuse this run's snapshot.
        provider.replies.append({"text": "Hello.", "calls": [], "tokens": 1})
        followup = service.new_turn("Hello", session_id=turn["session_id"])
        done = self.wait(lambda: self.store.read("turns", followup["id"]), lambda item: item["worker_stopped"])
        self.assertNotIn("selected_run_context", done)
        self.assertEqual(done["tool_calls"], 0)
        self.assertNotIn("SELECTED RUN EVIDENCE", json.dumps(provider.messages[-1]))

    def test_selected_prepared_and_failed_runs_do_not_invent_results(self):
        provider = FakeProvider([{"text": "No solver results yet.", "calls": [], "tokens": 1}] * 2)
        service = self.service(provider)
        for action, status in (("prepare", "prepared"), ("run", "failed")):
            self.fail_first = action == "run"
            self.tracked.clear()
            key = self.app.submit(request(), action)["id"]
            self.wait(lambda: self.app.state(key), lambda item: item["worker_stopped"])
            turn = service.new_turn("What happened?", run_id=key)
            done = self.wait(lambda: self.store.read("turns", turn["id"]), lambda item: item["worker_stopped"])
            context = done["selected_run_context"]
            self.assertEqual(context["load_status"], "loaded")
            self.assertEqual(context["state"]["status"], status)
            self.assertEqual(context["metrics"], {})
            if status == "failed":
                self.assertIn("A preserved failed case", json.dumps(context["state"]))
            self.assertEqual(len(self.tracked), 1)

    def test_selected_run_read_error_is_explicit_without_substituting_another_run(self):
        key = self.app.submit(request(), "prepare")["id"]
        self.wait(lambda: self.app.state(key), lambda item: item["worker_stopped"])
        provider = FakeProvider()
        service = self.service(provider)
        with patch.object(self.app, "run_detail", side_effect=FileNotFoundError("Recorded results were removed")) as read:
            turn = service.new_turn("Explain this test", run_id=key)
            done = self.wait(lambda: self.store.read("turns", turn["id"]), lambda item: item["worker_stopped"])
        self.assertEqual(done["selected_run_context"]["load_status"], "failed")
        self.assertEqual(done["selected_run_context"]["run_id"], key)
        self.assertIn("Recorded results were removed", provider.messages[0][-1]["parts"][0]["text"])
        self.assertTrue(any(event["kind"] == "tool_error" for event in done["events"]))
        read.assert_called_once_with(key)

    def test_chat_calls_tools_manually_and_memory_persists_across_sessions(self):
        provider = FakeProvider([function_reply("remember_note", {"note": "Prioritise impact resistance."}), {"text": "Preference saved.", "calls": [], "tokens": 10}])
        service = self.service(provider)
        turn = service.new_turn("Remember impact resistance comes first")
        result = self.wait(lambda: self.store.read("turns", turn["id"]), lambda item: item["worker_stopped"])
        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["tool_calls"], 1)
        self.assertIn("Prioritise impact resistance", self.store.memory()["text"])
        service.provider = FakeProvider()
        turn = service.new_turn("What is my preference?", session_id=service.session()["id"])
        self.wait(lambda: self.store.read("turns", turn["id"]), lambda item: item["worker_stopped"])
        self.assertIn("Prioritise impact resistance", service.provider.last_system)

    def test_model_cannot_approve_run_or_read_arbitrary_paths(self):
        provider = FakeProvider([function_reply("approve_campaign", {"campaign_id": identifier()}), {"text": "Approval is not available to me.", "calls": [], "tokens": 10}])
        service = self.service(provider)
        turn = service.new_turn("Try to approve")
        result = self.wait(lambda: self.store.read("turns", turn["id"]), lambda item: item["worker_stopped"])
        response = provider.messages[-1][-1]["parts"][0]["function_response"]["response"]
        self.assertEqual(response["type"], "PermissionError")
        self.assertEqual(self.tracked, [])
        with self.assertRaises(ValueError):
            service._tool("read_run", {"run_id": identifier(), "path": ".env"}, turn)

    def test_llm_created_campaign_is_draft_only(self):
        provider = FakeProvider([function_reply("create_campaign", {"requests_json": json.dumps([request()]), "title": "LLM draft"}), {"text": "Review the draft.", "calls": [], "tokens": 10}])
        service = self.service(provider)
        turn = service.new_turn("Plan one case")
        result = self.wait(lambda: self.store.read("turns", turn["id"]), lambda item: item["worker_stopped"])
        self.assertEqual(result["artifacts"][0]["kind"], "campaign")
        self.assertEqual(self.store.list("campaigns")[0]["status"], "draft")
        self.assertEqual(self.tracked, [])

    def test_chat_cancellation_confirms_worker_stopped_and_pauses_followup(self):
        entered, release = threading.Event(), threading.Event()
        provider = FakeProvider()
        def blocking(*args, **kwargs):
            entered.set()
            release.wait(2)
            return {"text": "Late answer", "calls": [], "tokens": 10}
        provider.generate = blocking
        service = self.service(provider)
        turn = service.new_turn("First message")
        self.assertTrue(entered.wait(1))
        second = service.new_turn("Second", session_id=turn["session_id"])
        self.assertEqual(second["status"], "waiting")
        cancelling = service.cancel_turn(turn["id"])
        self.assertEqual(cancelling["status"], "cancelling")
        self.assertFalse(cancelling["worker_stopped"])
        release.set()
        finished = self.wait(lambda: self.store.read("turns", turn["id"]), lambda item: item["worker_stopped"])
        self.assertEqual(finished["status"], "cancelled")
        self.assertNotIn("Late answer", finished["text"])
        self.assertEqual(service.turn_snapshot(second["id"])["status"], "queue_paused")

    def test_history_statistics_use_full_data_and_comparison_flags_incompatible_loading(self):
        key = self.app.submit(request(), "run")["id"]
        self.wait(lambda: self.app.state(key), lambda item: item["worker_stopped"])
        directory = self.app.directory(key)
        (directory / "history.csv").write_text("time_s,contact_force_n\n0,1\n1,100\n2,3\n3,4\n", encoding="utf-8")
        history = read_history(self.app, key, ["time_s", "contact_force_n"], max_points=2)
        self.assertEqual(history["statistics"]["contact_force_n"]["max"], 100)
        self.assertEqual(history["columns"]["contact_force_n"], [1, 4])
        other = request("Different loading")
        other["impact"] = {"drop_height_mm": 20}
        key2 = self.app.submit(other, "run")["id"]
        self.wait(lambda: self.app.state(key2), lambda item: item["worker_stopped"])
        comparison = compare_runs(self.app, [key, key2])
        self.assertTrue(any("loading procedure" in warning for warning in comparison["warnings"]))
        self.assertIn("12.5", json.dumps(comparison))

    def test_http_agent_origin_ids_import_and_approval_boundaries(self):
        self.service()
        server = create_server(self.app, 0)
        worker = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": .02}, daemon=True)
        worker.start()
        def call(path, body, headers=None):
            connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=5)
            connection.request("POST", path, json.dumps(body), {"Content-Type": "application/json", **(headers or {})})
            response = connection.getresponse()
            result = json.loads(response.read())
            connection.close()
            return response.status, result
        try:
            status, _ = call("/api/agent/imports", {"filename": "case.json", "text": json.dumps(request())}, {"Origin": "https://attacker.example"})
            self.assertEqual(status, 403)
            self.assertEqual(self.store.list("imports"), [])
            status, _ = call("/api/agent/imports", {"filename": ".env", "text": "private"})
            self.assertEqual(status, 400)
            status, draft = call("/api/agent/campaigns", {"requests": [request()]})
            self.assertEqual(status, 200)
            status, _ = call(f"/api/agent/campaigns/{draft['id']}/approve", {"revision": draft["revision"]})
            self.assertEqual(status, 400)
            self.assertEqual(self.tracked, [])
        finally:
            server.shutdown()
            worker.join(2)
            server.server_close()


if __name__ == "__main__":
    unittest.main()
