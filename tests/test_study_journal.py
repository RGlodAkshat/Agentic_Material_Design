"""Trial order, real decision boundaries, cancellation and durable presentation history."""
from copy import deepcopy
import json
import threading
import time
import unittest

from local_sim.agent import AgentService
from local_sim.campaigns import CampaignManager
from local_sim.study_journal import StudyReviewer, controller_review, journal_markdown, review_context
from tests.test_agent import FakeProvider
from tests import test_agent_stage34 as fixtures
from tests.test_agent_stage34 import specification


class JournalTests(unittest.TestCase):
    setUp = fixtures.Stage34Tests.setUp
    worker = fixtures.Stage34Tests.worker
    wait = fixtures.Stage34Tests.wait

    def start(self, reviewer=None, *, count=3, spec=None, total=60):
        manager = CampaignManager(self.app, self.store)
        self.addCleanup(manager.close)
        manager.reviewer = reviewer
        record = manager.create_optimisation(spec or specification(), title="Journal demo", limits={"max_cases": count, "total_seconds": total})
        record["llm"] = {"model": "qwen3.5:35b", "effort": "auto"}
        self.store.save("campaigns", record)
        manager.preview(record["id"])
        manager.approve(record["id"], record["revision"])
        return manager, record["id"]

    def finish(self, key, status="completed", timeout=10):
        return self.wait(lambda: self.store.read("campaigns", key), lambda c: c["status"] == status, timeout=timeout)

    @staticmethod
    def review(context, selection, **kwargs):
        result = controller_review(context)
        result.update(source="llm", model=selection, summary="Measured trial reviewed; next outcome remains a hypothesis.",
                      rationale="Compare the selected approved design with the measured incumbent.")
        if context["options"]:
            result["next_option_id"] = context["options"][-1]["id"]
        return result

    def test_model_reviews_each_result_and_actually_selects_next_approved_design(self):
        seen = []
        def reviewer(context, selection, **kwargs):
            self.assertEqual(len(self.tracked), context["iteration"])
            self.assertTrue(context["metrics"])
            self.assertIsNone(self.app.active_job_id)
            seen.append(deepcopy(context))
            return self.review(context, selection, **kwargs)
        manager, key = self.start(reviewer)
        record = self.finish(key)
        self.assertEqual(len(seen), 3)
        chosen = seen[0]["options"][-1]["design_values"]["specimen.shell_wall_thickness_mm"]
        self.assertEqual(record["cases"][1]["request"]["specimen"]["shell_wall_thickness_mm"], chosen)
        self.assertEqual(record["cases"][1]["decision"]["based_on_run_id"], record["cases"][0]["run_id"])
        self.assertEqual(record["cases"][1]["decision"]["source"], "llm")
        self.assertEqual(len({c["name"] for c in record["cases"]}), 3)
        self.assertTrue(all(c["review"]["source"] == "llm" for c in record["cases"]))
        self.assertEqual(record["cases"][-1]["review"]["decision"]["next_request"], None)
        self.assertIn("count", record["reason"])
        saved = self.app.list_runs()
        for case in record["cases"]:
            self.assertTrue(any(r["id"] == case["run_id"] and r["name"] == case["name"] for r in saved))
        reopened = CampaignManager(self.app, self.store)
        self.addCleanup(reopened.close)
        self.assertEqual(self.store.read("campaigns", key)["cases"], record["cases"])
        text = journal_markdown(record)
        self.assertIn(record["cases"][1]["name"], text)
        self.assertIn(record["cases"][0]["run_id"], text)
        self.assertIn("Compare the selected approved design", text)

    def test_twenty_trials_keep_twenty_decisions_without_duplicates_or_lost_history(self):
        spec = specification()
        spec["variables"][0]["values"] = [round(.5 + i*.01, 2) for i in range(20)]
        spec["patience"] = 20
        manager, key = self.start(self.review, count=20, spec=spec)
        record = self.finish(key, timeout=40)
        self.assertEqual(len(self.tracked), 20)
        self.assertEqual(len(record["cases"]), 20)
        self.assertEqual(len({c["run_id"] for c in record["cases"]}), 20)
        self.assertEqual(len({c["request"]["specimen"]["shell_wall_thickness_mm"] for c in record["cases"]}), 20)
        self.assertTrue(all(c["review"]["status"] == "completed" for c in record["cases"]))
        self.assertIn("## Trial 20", journal_markdown(record))
        self.assertEqual(len(record["search"]["trajectory"]), 20)

    def test_invalid_model_option_is_labelled_and_controller_stays_in_bounds(self):
        def invalid(context, selection, **kwargs):
            result = self.review(context, selection, **kwargs)
            result["next_option_id"] = "unapproved-design"
            return result
        manager, key = self.start(invalid, count=2)
        record = self.finish(key)
        self.assertEqual(record["cases"][0]["review"]["source"], "controller")
        self.assertIn("selected", record["cases"][0]["review"]["error"])
        self.assertTrue(all(c["request"]["specimen"]["shell_wall_thickness_mm"] in [.4, .5, .6] for c in record["cases"]))

    def test_cancel_during_model_review_starts_no_further_solver(self):
        entered = threading.Event()
        def reviewer(context, selection, *, cancelled, on_text):
            on_text("Reviewing the recorded result.")
            entered.set()
            while not cancelled():
                time.sleep(.01)
            raise RuntimeError("Review cancelled")
        manager, key = self.start(reviewer)
        self.assertTrue(entered.wait(4))
        live = self.store.read("campaigns", key)
        self.assertEqual(live["phase"], "reviewing")
        self.assertIn("Reviewing", live["cases"][0]["review"]["public_text"])
        manager.control(key, "cancel")
        done = self.finish(key, "cancelled")
        self.assertEqual(len(self.tracked), 1)
        self.assertTrue(done["cases"][0]["result"]["metrics"])

    def test_time_budget_includes_model_review_and_prevents_next_trial(self):
        def reviewer(context, selection, *, cancelled, on_text):
            while not cancelled():
                time.sleep(.01)
            raise RuntimeError("Review budget exhausted")
        manager, key = self.start(reviewer, total=1)
        done = self.finish(key, "budget_exhausted")
        self.assertEqual(len(self.tracked), 1)
        self.assertGreaterEqual(done["elapsed_seconds"], 1)

    def test_target_stops_even_when_reviewer_tries_to_select_another_trial(self):
        spec = specification();spec["target_score"] = .6
        manager, key = self.start(self.review, spec=spec)
        record = self.finish(key)
        self.assertEqual(len(self.tracked), 1)
        self.assertEqual(record["cases"][0]["review"]["input_snapshot"]["options"], [])
        self.assertIn("target", record["reason"])

    def test_journal_endpoint_includes_original_conversation_and_recorded_evidence(self):
        manager, key = self.start(self.review, count=1)
        record = self.finish(key)
        service = AgentService(self.app, self.store.root, provider=FakeProvider())
        self.addCleanup(service.close)
        chat = service.session()
        chat["messages"] = [{"role": "user", "text": "Minimise force and keep every trial for my professor."}]
        self.store.save("sessions", chat)
        record["session_id"] = chat["id"];self.store.save("campaigns", record)
        journal = service.get("campaigns/"+key+"/journal")
        self.assertEqual(journal["campaign"]["cases"][0]["result"]["metrics"]["peak_contact_force_n"], 50)
        self.assertIn("keep every trial for my professor", journal["markdown"])
        self.assertEqual(journal["conversation"]["id"], chat["id"])


class ReviewContractTests(unittest.TestCase):
    def test_review_is_one_structured_call_with_real_evidence_and_no_private_thoughts(self):
        context = {"options": [{"id": "option_1"}], "metrics": {"peak_contact_force_n": 100.25}}
        args = {"summary": "Measured 100.25 N.", "observations": ["Recorded value"], "rationale": "Test the approved alternative.",
                "expected_outcome": "A hypothesis only.", "uncertainties": ["No experimental validation."], "next_option_id": "option_1"}
        class Provider:
            def generate(self, messages, system, tools, **kwargs):
                self.messages, self.tools, self.kwargs = messages, tools, kwargs
                return {"calls": [{"name": "record_trial_review", "args": args}], "tokens": 100, "thinking": "PRIVATE_INTERNAL_THOUGHT"}
        provider = Provider()
        reviewer = StudyReviewer(provider, lambda: {"available": False})
        result = reviewer(context, {"model": "qwen3.5:35b", "effort": "auto"}, cancelled=lambda: False, on_text=lambda _: None)
        self.assertIn("100.25", provider.messages[0]["parts"][0]["text"])
        self.assertEqual(provider.kwargs["timeout_seconds"], 60)
        self.assertNotIn("PRIVATE_INTERNAL_THOUGHT", json.dumps(result))
        args["next_option_id"] = "invented"
        with self.assertRaisesRegex(ValueError, "unapproved"):
            reviewer(context, {}, cancelled=lambda: False, on_text=lambda _: None)


if __name__ == "__main__":
    unittest.main()
