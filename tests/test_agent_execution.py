"""Chat-to-worker execution, approval boundaries and real adaptive admission."""
import json
import threading
import unittest

from local_sim.agent import AgentService, MAX_MODEL_CALLS
from local_sim.agent_execution import CHAT_BUDGETS, execution_settings
from local_sim.optimisation import validate_spec
from tests import test_agent as fixtures
from tests.test_agent import FakeProvider, function_reply, request
from tests import test_agent_stage34 as adaptive_fixtures


class ExecutionTests(unittest.TestCase):
    setUp = fixtures.AgentTests.setUp
    fake_work = fixtures.AgentTests.fake_work
    service = fixtures.AgentTests.service
    wait = fixtures.AgentTests.wait

    def finished(self, turn):
        return self.wait(lambda: self.store.read("turns", turn["id"]), lambda item: item["worker_stopped"])

    def run_command(self, *, policy="run", cases=None):
        provider = FakeProvider([function_reply("run_simulations", {"title": "Chat simulation", "requests_json": json.dumps(cases or [request()])}),
                                 {"text": "Follow the study card.", "calls": [], "tokens": 10}])
        service = self.service(provider)
        turn = service.new_turn("Simulate this now", execution={"policy": policy})
        return service, turn, self.finished(turn)

    def test_new_chat_has_only_count_and_mesh_caps(self):
        limits = execution_settings()["budgets"]
        self.assertEqual({k: v for k, v in limits.items() if v},
                         {"max_cases": 20, "max_nodes": 100000, "max_triangles": 200000})
        service = self.service()
        record = service.campaigns.create([request()], limits=limits)
        self.assertEqual(service.campaigns._limits({"mesh": {"node_count": 20, "triangle_count": 30},
                         "outputs": {"requested_frames": 1001}}, record["budgets"]), [])
        record["elapsed_seconds"] = 10000000
        self.store.save("campaigns", record)
        checked = service.campaigns.preview(record["id"])
        service.campaigns.approve(record["id"], checked["revision"])
        done = self.wait(lambda: self.store.read("campaigns", record["id"]), lambda c: c["status"] == "completed")
        self.assertEqual(len(self.tracked), 1)
        self.assertGreater(done["elapsed_seconds"], 10000000)

    def test_review_never_launches_and_explicit_inline_approval_does(self):
        service, turn, result = self.run_command(policy="review")
        campaign = self.store.read("campaigns", result["artifacts"][0]["campaign_id"])
        self.assertEqual(campaign["status"], "draft")
        self.assertEqual(self.tracked, [])
        self.assertEqual(campaign["session_id"], turn["session_id"])
        self.assertEqual(service.store.read("sessions", turn["session_id"])["messages"][0]["execution"]["policy"], "review")
        checked = service.post(f"campaigns/{campaign['id']}/preview", {})
        service.post(f"campaigns/{campaign['id']}/approve", {"revision": checked["revision"]})
        self.wait(lambda: self.store.read("campaigns", campaign["id"]), lambda c: c["status"] == "completed")
        self.assertEqual(len(self.tracked), 1)

    def test_authorised_command_runs_and_retries_are_idempotent(self):
        service, turn, result = self.run_command()
        key = result["artifacts"][0]["campaign_id"]
        record = self.wait(lambda: self.store.read("campaigns", key), lambda c: c["status"] == "completed")
        self.assertTrue(record["cases"][0]["run_id"])
        self.assertEqual(record["budgets"], CHAT_BUDGETS)
        self.assertEqual(len(self.tracked), 1)
        same = service._tool("run_simulations", {"title": "Chat simulation", "requests_json": json.dumps([request()])}, turn)
        self.assertEqual(same["id"], key)
        self.assertEqual(len(self.store.list("campaigns")), 1)
        self.assertEqual(len(self.tracked), 1)

    def test_one_campaign_per_message_not_one_per_model_tool_call(self):
        service, turn, result = self.run_command()
        with self.assertRaisesRegex(PermissionError, "one campaign"):
            service._tool("run_simulations", {"title": "Another attempt", "requests_json": json.dumps([request()])}, turn)
        self.assertEqual(len(self.tracked), 1)

    def test_model_cannot_raise_execution_caps_or_run_large_mesh(self):
        service = self.service()
        turn = service.new_turn("Run one", execution={"policy": "run", "budgets": {"max_nodes": 1}})
        self.finished(turn)
        with self.assertRaisesRegex(ValueError, "Workload exceeds"):
            service._tool("run_simulations", {"title": "Too large", "requests_json": json.dumps(request())}, turn)
        self.assertEqual(self.tracked, [])

    def test_oversized_campaign_caps_refused_before_start(self):
        service = self.service()
        turn = service.new_turn("Run within limits", execution={"policy": "run"})
        self.finished(turn)
        big = service.campaigns.create([request()], limits={"max_nodes": 200000})
        with self.assertRaisesRegex(PermissionError, "exceeds"):
            service._tool("start_campaign", {"campaign_id": big["id"]}, turn)
        self.assertEqual(self.tracked, [])

    def test_cancel_active_study_stops_worker_and_remaining_queue(self):
        self.worker_gate = threading.Event()
        service, turn, result = self.run_command(cases=[request("First"), request("Second")])
        key = result["artifacts"][0]["campaign_id"]
        self.wait(lambda: self.store.read("campaigns", key), lambda c: bool(c["active_run_id"]))
        service._tool("cancel_campaign", {"campaign_id": key}, turn)
        done = self.wait(lambda: self.store.read("campaigns", key), lambda c: c["status"] == "cancelled")
        self.assertEqual(len(self.tracked), 1)
        self.assertFalse(self.app.active_job_id)
        self.assertEqual(done["cases"][1]["status"], "cancelled")
        self.assertEqual(self.app.state(done["cases"][0]["run_id"])["status"], "cancelled")

    def test_cancel_cannot_target_another_chat(self):
        service, turn, result = self.run_command(policy="review")
        service.provider = FakeProvider()
        other = service.new_turn("Another conversation")
        self.finished(other)
        with self.assertRaises(PermissionError):
            service._tool("cancel_campaign", {"campaign_id": result["artifacts"][0]["campaign_id"]}, other)

    def test_legacy_study_in_this_chat_can_still_be_cancelled(self):
        service, turn, result = self.run_command(policy="review")
        key = result["artifacts"][0]["campaign_id"]
        legacy = self.store.read("campaigns", key)
        legacy.pop("session_id")
        legacy.pop("turn_id")
        self.store.save("campaigns", legacy)
        service._tool("cancel_campaign", {"campaign_id": key}, turn)
        self.assertEqual(self.store.read("campaigns", key)["status"], "cancelled")
        self.assertEqual(self.store.read("campaigns", key)["session_id"], turn["session_id"])

    def test_response_cancel_during_preflight_prevents_admission(self):
        entered, release = threading.Event(), threading.Event()
        provider = FakeProvider([function_reply("run_simulations", {"title": "Cancelled before launch", "requests_json": json.dumps(request())})])
        service = self.service(provider)
        evaluate = self.app.preflight.evaluate
        def blocking(*args, **kwargs):
            entered.set()
            release.wait(4)
            return evaluate(*args, **kwargs)
        self.app.preflight.evaluate = blocking
        turn = service.new_turn("Run this", execution={"policy": "run"})
        self.assertTrue(entered.wait(2))
        service.cancel_turn(turn["id"])
        release.set()
        self.finished(turn)
        self.assertEqual(self.tracked, [])
        self.assertEqual(self.store.list("campaigns")[0]["status"], "draft")

    def test_execution_arguments_validated_and_research_stays_read_only(self):
        service = self.service()
        for value in ({"policy": "yes"}, {"policy": "run", "budgets": {"max_cases": True}}, {"policy": "run", "budgets": {"surprise": 10}}):
            with self.assertRaises(ValueError):
                execution_settings(value)
        with self.assertRaises(ValueError):
            service.new_turn("Search and launch", mode="research", execution={"policy": "run"})
        self.assertEqual(execution_settings()["policy"], "review")

    def test_public_action_updates_persist_without_private_thoughts(self):
        reply = function_reply("list_runs", {})
        reply["text"] = "I will inspect the saved run list first."
        reply["content"]["parts"].insert(0, {"thought": True, "text": "PRIVATE PROVIDER DATA"})
        service = self.service(FakeProvider([reply, {"text": "Evidence reviewed.", "calls": [], "tokens": 1}]))
        turn = service.new_turn("What runs exist?")
        result = self.finished(turn)
        self.assertTrue(any(e["kind"] == "update" for e in result["events"]))
        saved = service.session(turn["session_id"])["messages"][-1]
        self.assertIn("I will inspect", json.dumps(saved["events"]))
        self.assertNotIn("PRIVATE PROVIDER DATA", json.dumps(saved))

    def test_budget_limit_reports_actual_error_instead_of_generic_reasoning(self):
        provider = FakeProvider([function_reply("wrong_tool_name", {}) for _ in range(MAX_MODEL_CALLS)])
        service = self.service(provider)
        result = self.finished(service.new_turn("Run something"))
        self.assertIn("This tool is not available", result["text"])
        self.assertIn("No simulation was started", result["text"])


# Use the existing adaptive-worker fixture, without inheriting its test methods.
class ChatOptimisationTests(unittest.TestCase):
    setUp = adaptive_fixtures.Stage34Tests.setUp
    worker = adaptive_fixtures.Stage34Tests.worker
    wait = adaptive_fixtures.Stage34Tests.wait

    def setup_turn(self, policy="run", **changes):
        self.service = AgentService(self.app, self.store.root, provider=FakeProvider())
        self.app._agent = self.service
        turn = self.service.new_turn("Minimise peak contact force; run max three cases", execution={"policy": policy})
        self.wait(lambda: self.store.read("turns", turn["id"]), lambda t: t["worker_stopped"])
        args = {"title": "Chat adaptive study", "requests_json": json.dumps(request()), "design_field": "specimen.shell_wall_thickness_mm",
                "values_json": "[0.4,0.5,0.6]", "objective_metric": "peak_contact_force_n", "goal": "min", "max_evaluations": 3,
                "quality_policy": "allow_incomplete", **changes}
        return turn, args

    def test_target_stops_real_iteration_early(self):
        turn, args = self.setup_turn(target_value=45, max_compression_mm=.5, values_json="[0.5,0.4,0.3]")
        record = self.service._tool("plan_optimisation", args, turn)
        self.service._tool("start_campaign", {"campaign_id": record["id"]}, turn)
        done = self.wait(lambda: self.store.read("campaigns", record["id"]), lambda c: c["status"] == "completed")
        self.assertEqual(len(self.tracked), 2)
        self.assertIn("target reached", done["reason"])
        self.assertEqual(done["search"]["best_score"], 40)
        self.assertTrue(done["cases"][1]["evaluation"]["provisional"])

    def test_user_max_evaluations_is_enforced_even_below_composer_cap(self):
        turn, args = self.setup_turn(max_evaluations=2)
        record = self.service._tool("plan_optimisation", args, turn)
        self.service._tool("start_campaign", {"campaign_id": record["id"]}, turn)
        done = self.wait(lambda: self.store.read("campaigns", record["id"]), lambda c: c["status"] == "completed")
        self.assertEqual(len(self.tracked), 2)
        self.assertIn("evaluation count", done["reason"])

    def test_one_step_optimisation_starts_with_caps_and_retries_do_not_duplicate(self):
        turn, args = self.setup_turn(max_evaluations=2)
        record = self.service._tool("run_optimisation", args, turn)
        done = self.wait(lambda: self.store.read("campaigns", record["id"]), lambda c: c["status"] == "completed")
        repeated = self.service._tool("run_optimisation", args, turn)
        self.assertEqual(repeated["id"], done["id"])
        self.assertEqual(len(self.tracked), 2)
        self.assertEqual(len(self.store.list("campaigns")), 1)

    def test_one_step_optimisation_still_requires_review_when_execution_not_granted(self):
        turn, args = self.setup_turn(policy="review", max_evaluations=2)
        record = self.service._tool("run_optimisation", args, turn)
        self.assertEqual(record["execution"], "review_required")
        self.assertEqual(self.store.read("campaigns", record["id"])["status"], "draft")
        self.assertEqual(self.tracked, [])

    def test_maximisation_target_uses_metric_units_with_correct_sign(self):
        turn, args = self.setup_turn(goal="max", target_value=45)
        record = self.service._tool("plan_optimisation", args, turn)
        self.service._tool("start_campaign", {"campaign_id": record["id"]}, turn)
        done = self.wait(lambda: self.store.read("campaigns", record["id"]), lambda c: c["status"] == "completed")
        self.assertEqual(len(self.tracked), 1)
        self.assertIn("target reached", done["reason"])
        self.assertEqual(done["optimisation"]["target_score"], -45)

    def test_strict_quality_never_claims_target_for_incomplete_results(self):
        turn, args = self.setup_turn(target_value=1000, quality_policy="require_passed")
        record = self.service._tool("plan_optimisation", args, turn)
        self.service._tool("start_campaign", {"campaign_id": record["id"]}, turn)
        done = self.wait(lambda: self.store.read("campaigns", record["id"]), lambda c: c["status"] == "completed")
        self.assertEqual(len(self.tracked), 3)
        self.assertEqual(done["search"]["feasible_count"], 0)
        self.assertIsNone(done["search"]["best_score"])

    def test_invalid_metric_and_design_fields_are_actionable(self):
        turn, args = self.setup_turn(policy="review", objective_metric="peak_force_n")
        with self.assertRaisesRegex(ValueError, "peak_contact_force_n"):
            self.service._tool("plan_optimisation", args, turn)
        args["objective_metric"] = "peak_contact_force_n"
        args["design_field"] = "wall_thickness_mm"
        with self.assertRaisesRegex(ValueError, "specimen.shell_wall_thickness_mm"):
            self.service._tool("plan_optimisation", args, turn)
        with self.assertRaisesRegex(ValueError, "Accepted fields"):
            validate_spec({"pool_size": 3})
        self.assertEqual(self.tracked, [])
