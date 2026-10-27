"""User-selected iteration counts replace the former fixed twenty-run ceiling."""
from copy import deepcopy
import json
from pathlib import Path
import unittest

from local_sim.agent import AgentService, TOOLS
from local_sim.agent_execution import execution_settings
from local_sim.agent_imports import import_document
from local_sim.agent_study import StudyBoundary, check_request
from local_sim.campaigns import budgets
from tests import test_agent_stage34 as fixtures
from tests import test_agent_study as study
from tests.test_agent import request


class IterationLimitTests(unittest.TestCase):
    setUp = fixtures.Stage34Tests.setUp
    worker = fixtures.Stage34Tests.worker
    wait = fixtures.Stage34Tests.wait

    def service(self, provider=None):
        service = AgentService(self.app, self.app.jobs / "_agent", provider=provider or study.ResearchProvider([]))
        self.addCleanup(service.close)
        return service

    def test_arbitrary_positive_counts_and_existing_resource_bounds(self):
        for count in (21, 50, 100, 1000000):
            self.assertEqual(execution_settings({"budgets": {"max_cases": count}})["budgets"]["max_cases"], count)
        for bad in (0, -1, True, 1.5, "50", float("inf"), float("nan")):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                budgets({"max_cases": bad})
        with self.assertRaises(ValueError):
            budgets({"max_cases": 50, "max_nodes": 200001})
        with self.assertRaises(ValueError):
            budgets({"max_cases": 50, "max_triangles": 400001})

    def test_chat_tool_accepts_fifty_but_cannot_raise_message_permission(self):
        service = self.service()
        turn = service.new_turn("Draft fifty experiments", execution={"budgets": {"max_cases": 50}})
        self.wait(lambda: service.store.read("turns", turn["id"]), lambda t: t["worker_stopped"])
        args = {"title": "Fifty-run draft", "objective": "Explore impact geometry", "max_simulations": 50,
                "request_json": json.dumps(request()), "rationale": "Use the selected baseline."}
        draft = service._tool("plan_agent_study", args, turn)
        self.assertEqual(draft["case_count"], 50)
        self.assertFalse(self.tracked)
        with self.assertRaisesRegex(ValueError, "resource budget"):
            service._tool("plan_agent_study", {**args, "max_simulations": 51}, turn)
        self.assertEqual(len(service.store.list("campaigns")), 1)
        for name, field in (("plan_agent_study", "max_simulations"), ("run_agent_study", "max_simulations"),
                            ("plan_optimisation", "max_evaluations"), ("run_optimisation", "max_evaluations")):
            schema = next(t for t in TOOLS if t["name"] == name)["parameters_json_schema"]["properties"][field]
            self.assertNotIn("maximum", schema)

    def test_import_and_batch_above_twenty_still_require_approved_count(self):
        service = self.service()
        requests = [request(f"Configuration {i}") for i in range(25)]
        imported = import_document(service.store, "batch.json", json.dumps(requests))
        self.assertEqual(len(imported["cases"]), 25)
        self.assertEqual(imported["notes"], [])
        self.assertTrue(all(v["valid"] for v in imported["validations"]))
        record = service.campaigns.create(requests, limits={"max_cases": 25})
        self.assertEqual(len(record["cases"]), 25)
        with self.assertRaisesRegex(ValueError, "exceeds max_cases"):
            service.campaigns.create(requests, limits={"max_cases": 24})

    def test_agent_worker_crosses_twenty_and_stops_at_approved_twenty_two(self):
        actions = []
        for i in range(1, 22):
            candidate = deepcopy(request())
            candidate["specimen"]["shell_wall_thickness_mm"] = .4 + i * .001
            actions.append(study.action("propose_experiment", study.review_args(candidate)))
        actions.append(study.action("finish_study", study.review_args()))
        provider = study.ResearchProvider(actions)
        service = self.service(provider)
        record = service.campaigns.create_agent_study(request(), title="Twenty-two-run worker regression",
                    objective="Exercise sequential agent-authored iterations beyond twenty",
                    limits=execution_settings({"budgets": {"max_cases": 22}})["budgets"])
        record["llm"] = {"model": "qwen3.5:35b", "effort": "auto"}
        service.store.save("campaigns", record)
        checked = service.campaigns.preview(record["id"])
        service.campaigns.approve(record["id"], checked["revision"])
        done = self.wait(lambda: service.store.read("campaigns", record["id"]),
                         lambda c: c["status"] == "completed", timeout=35)
        self.assertEqual(len(self.tracked), 22)
        self.assertEqual(len(provider.research_calls), 22)
        self.assertEqual(len({c["run_id"] for c in done["cases"]}), 22)
        self.assertTrue(all(c["status"] == "completed" for c in done["cases"]))
        self.assertAlmostEqual(done["cases"][20]["request"]["specimen"]["shell_wall_thickness_mm"], .420)
        with self.assertRaisesRegex(StudyBoundary, "Maximum simulation count"):
            check_request(done, request(), launching=True)

    def test_ui_iteration_fields_have_no_fixed_maximum(self):
        import re
        html = (Path(__file__).resolve().parents[1] / "web" / "agent.html").read_text(encoding="utf-8")
        for name in ("exec-max_cases", "budget-max-cases", "opt-max-cases"):
            field = re.search(r'<input\b[^>]*\bid="' + name + r'"[^>]*>', html).group()
            self.assertNotRegex(field, r'\bmax=')
            self.assertIn('min="1"', field)
            self.assertIn('step="1"', field)


if __name__ == "__main__":
    unittest.main()
