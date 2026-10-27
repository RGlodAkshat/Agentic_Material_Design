"""Agent authority, exact execution, and resource-only supervision contracts."""
from copy import deepcopy
import json
from pathlib import Path
from unittest.mock import patch
import unittest

from local_sim.agent import AgentService, LEGACY_SEARCH_TOOLS
from local_sim.agent_study import AgentResearcher, StudyBoundary, canonical_request, check_request, departures, disk_boundary, reference, decode_action_arguments
from local_sim.campaigns import CampaignManager, revision
from local_sim.agent_storage import digest
from tests.test_agent import FakeProvider, function_reply, request
from tests import test_agent_stage34 as fixtures


def action(tool, args):
    return {"structured": {"tool": tool, "arguments_json": json.dumps(args), "message": "Use recorded evidence for the next experiment."}, "tokens": 40}


class ResearchProvider(FakeProvider):
    def __init__(self, actions, replies=None):
        super().__init__(replies)
        self.actions = list(actions)
        self.research_calls = []

    def generate_structured(self, messages, system, schema, **kwargs):
        self.research_calls.append(deepcopy(messages))
        item = self.actions.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def review_args(request=None):
    result = {"summary": "The recorded response informed this experiment.", "rationale": "Explore a different physical geometry.",
              "observations": ["Use genuine recorded force and compression."], "uncertainties": ["No experimental validation."]}
    if request:
        result.update(request=request, expected_outcome="A hypothesis to be checked by the next solver result.")
        def flatten(value, prefix=""):
            fields = {}
            for key, item in value.items():
                path = prefix + key
                if key == "material" or key == "name" or key == "schema_version":
                    continue
                if isinstance(item, dict):
                    fields.update(flatten(item, path + "."))
                elif path in ("specimen.dimensions_mm", "specimen.cells_per_axis"):
                    fields.update({path + "." + str(i): v for i, v in enumerate(item)})
                else:
                    fields[path] = item
            return fields
        result["declared_values"] = flatten(request)
    return result


class AgentStudyTests(unittest.TestCase):
    setUp = fixtures.Stage34Tests.setUp
    worker = fixtures.Stage34Tests.worker
    wait = fixtures.Stage34Tests.wait

    def start(self, actions, *, count=3, baseline=None):
        provider = ResearchProvider(actions)
        service = AgentService(self.app, self.app.jobs / "_agent", provider=provider)
        self.addCleanup(service.close)
        record = service.campaigns.create_agent_study(baseline or request(), title="Agent-led geometry study", objective="Minimise measured peak force",
                    limits={"max_cases": count, "total_seconds": 60, "min_free_disk_mb": 0})
        record["llm"] = {"model": "qwen3.5:35b", "effort": "auto"}
        record["user_task"] = "Keep material and sampling fixed. Choose the geometry yourself."
        self.store.save("campaigns", record)
        service.campaigns.preview(record["id"])
        service.campaigns.approve(record["id"], record["revision"])
        return service, record["id"], provider

    def final(self, key, status="completed"):
        return self.wait(lambda: self.store.read("campaigns", key), lambda r: r["status"] == status, timeout=12)

    def test_three_model_authored_experiments_no_grid_and_exact_native_requests(self):
        a = request(); a["specimen"].update(shell_wall_thickness_mm=.43, dimensions_mm=[19, 20, 21], phase_radians=[.2, .4, 1.0])
        b = deepcopy(a); b["specimen"].update(shell_wall_thickness_mm=.37, cells_per_axis=[2, 1, 1], topology="diamond")
        service, key, provider = self.start([action("propose_experiment", review_args(a)), action("propose_experiment", review_args(b)),
                                           action("finish_study", review_args())])
        record = self.final(key)
        self.assertEqual(len(self.tracked), 3)
        self.assertNotIn("optimisation", record)
        self.assertTrue(all(c["decision"]["source"] == "llm" for c in record["cases"]))
        for c, expected in zip(record["cases"][1:], (a, b)):
            canonical = canonical_request(expected)
            canonical["name"] = c["name"]
            self.assertEqual(c["request"], canonical)
            self.assertEqual(c["preflight"]["request_sha256"], digest(c["request"]))
            actual = json.loads((self.app.directory(c["run_id"]) / "request.json").read_text())
            self.assertEqual(actual, c["request"])
        self.assertFalse(record.get("search"))  # No controller ranking.
        self.assertEqual(len(provider.research_calls), 3)
        context = json.loads(provider.research_calls[1][0]["parts"][0]["text"])
        self.assertEqual(len(context["trial_table"]), 2)
        self.assertEqual(context["current_result"]["metrics"]["peak_contact_force_n"], 43)

    def test_material_label_cannot_hide_changed_properties(self):
        changed = canonical_request(request()); changed["material"]["youngs_modulus_mpa"] = 7000
        service, key, _ = self.start([action("propose_experiment", review_args(changed))])
        record = self.final(key, "paused")
        self.assertEqual(len(self.tracked), 1)
        self.assertIn("Material boundary", record["reason"])
        self.assertNotIn("controller", record["cases"][0]["review"].get("source", ""))

    def test_fourth_launch_is_blocked_even_if_model_asks_for_it(self):
        a = request(); a["specimen"]["shell_wall_thickness_mm"] = .43
        b = request(); b["specimen"]["shell_wall_thickness_mm"] = .37
        service, key, _ = self.start([action("propose_experiment", review_args(a)), action("propose_experiment", review_args(b)),
                                      action("propose_experiment", review_args(request()))])
        record = self.final(key, "paused")
        self.assertEqual(len(self.tracked), 3)
        self.assertEqual(len(record["cases"]), 3)
        self.assertIn("Maximum simulation count", record["reason"])

    def test_resume_supplies_blocked_request_feedback_and_model_chooses_replacement(self):
        huge = request(); huge["specimen"]["cells_per_axis"] = [20, 20, 20]
        good = request(); good["specimen"]["shell_wall_thickness_mm"] = .39
        service, key, provider = self.start([action("propose_experiment", review_args(huge)),
             action("propose_experiment", review_args(good)), action("finish_study", review_args())], count=2)
        self.final(key, "paused")
        self.wait(lambda: service.campaigns.futures[key].done(), bool)
        service.campaigns.control(key, "resume")
        record = self.final(key)
        self.assertEqual(len(self.tracked), 2)
        ctx = json.loads(provider.research_calls[1][0]["parts"][0]["text"])
        self.assertIn("Resource boundary", ctx["rejected_attempts"][-1]["error"])
        self.assertEqual(record["cases"][1]["request"]["specimen"]["shell_wall_thickness_mm"], .39)
        self.assertTrue(any("explicitly resumed" in event["message"] for event in record["events"]))

    def test_repeated_model_failure_pauses_without_any_fallback(self):
        service, key, provider = self.start([RuntimeError("output limit"), RuntimeError("output limit")])
        record = self.final(key, "paused")
        self.assertEqual(len(self.tracked), 1)
        self.assertEqual(len(provider.research_calls), 2)
        self.assertIn("without fallback", record["reason"])
        self.assertNotIn("decision", record["cases"][0]["review"])
        self.assertGreater(record["elapsed_seconds"], 0)

    def test_sampling_and_loading_departures_are_advisory_and_not_corrected(self):
        a = request(); a["specimen"]["samples_per_cell"] = 7; a["impact"] = {"drop_height_mm": 80}
        service, key, _ = self.start([action("propose_experiment", review_args(a)), action("finish_study", review_args())], count=2)
        record = self.final(key)
        self.assertEqual(record["cases"][1]["request"]["specimen"]["samples_per_cell"], 7)
        self.assertTrue(record["cases"][1]["setting_departures"])
        self.assertEqual(len(self.tracked), 2)

    def test_node_cap_stops_model_proposal_before_native_launch(self):
        a = request(); a["specimen"]["cells_per_axis"] = [20, 20, 20]
        service, key, _ = self.start([action("propose_experiment", review_args(a))])
        record = self.final(key, "paused")
        self.assertEqual(len(self.tracked), 1)
        self.assertIn("Resource boundary", record["reason"])

    def test_read_only_preview_returns_counts_and_model_can_revise_without_launch(self):
        huge = request(); huge["specimen"]["cells_per_axis"] = [20, 20, 20]
        good = request(); good["specimen"]["shell_wall_thickness_mm"] = .41
        service, key, provider = self.start([action("preview_configuration", {"request": huge}),
                action("propose_experiment", review_args(good)), action("finish_study", review_args())], count=2)
        record = self.final(key)
        self.assertEqual(len(self.tracked), 2)
        preview = next(s for s in record["agent_steps"] if s.get("tool") == "preview_configuration" and s.get("status") == "completed")
        self.assertFalse(preview["result"]["within_limits"])
        self.assertTrue(preview["result"]["limit_violations"])
        self.assertEqual(record["cases"][1]["request"]["specimen"]["shell_wall_thickness_mm"], .41)

    def test_invalid_request_feedback_returns_to_model_instead_of_choosing_inputs(self):
        bad = request(); bad["specimen"]["shell_wall_thickness_mm"] = -1
        good = request(); good["specimen"]["shell_wall_thickness_mm"] = .41
        service, key, provider = self.start([action("propose_experiment", review_args(bad)), action("propose_experiment", review_args(good)),
                                            action("finish_study", review_args())], count=2)
        record = self.final(key)
        self.assertEqual(len(self.tracked), 2)
        self.assertEqual(record["cases"][1]["request"]["specimen"]["shell_wall_thickness_mm"], .41)
        self.assertIn("outside allowed range", json.dumps(provider.research_calls[1]))

    def test_notebook_persists_in_markdown_and_next_decision_context(self):
        a = request(); a["specimen"]["shell_wall_thickness_mm"] = .42
        service, key, provider = self.start([action("write_notebook", {"text": "# Findings\nA hypothesis, not a material certificate."}),
                   action("propose_experiment", review_args(a)), action("finish_study", review_args())], count=2)
        record = self.final(key)
        self.assertIn("# Findings", record["notebook"])
        self.assertEqual((service.store.root / "notebooks" / (key + ".md")).read_text(), record["notebook"])
        self.assertIn("# Findings", provider.research_calls[-1][0]["parts"][0]["text"])

    def test_revision_tracks_authority_not_agent_generated_history(self):
        manager = CampaignManager(self.app, self.store); self.addCleanup(manager.close)
        record = manager.create_agent_study(request(), title="Test", objective="Explore")
        original = revision(record)
        record["notebook"] = "New note"; record["cases"].append(deepcopy(record["cases"][0]))
        self.assertEqual(revision(record), original)
        record["budgets"]["max_cases"] += 1
        self.assertNotEqual(revision(record), original)

    def test_geometry_changes_do_not_count_as_sampling_departures(self):
        a = request(); b = deepcopy(a)
        b["specimen"].update(topology="diamond", cells_per_axis=[2, 1, 1], dimensions_mm=[21, 21, 21])
        self.assertEqual(departures(a, b), [])

    def test_disk_cap_and_free_reserve_are_independent(self):
        record = {"budgets": {"max_disk_mb": 1, "min_free_disk_mb": 2}, "cases": []}
        with patch("local_sim.agent_study.disk_usage", return_value=(2 * 1024**2, 10 * 1024**2)):
            self.assertIn("disk budget", disk_boundary(record, self.app))
        with patch("local_sim.agent_study.disk_usage", return_value=(0, 1024**2)):
            self.assertIn("reserve", disk_boundary(record, self.app))

    def test_disabled_disk_budgets_do_not_scan_or_block(self):
        record = {"budgets": {"max_disk_mb": 0, "min_free_disk_mb": 0}, "cases": []}
        with patch("local_sim.agent_study.disk_usage", side_effect=AssertionError("No disk budget requested")):
            self.assertIsNone(disk_boundary(record, self.app, {"outputs": {"animation_numeric_bytes": 10**15}}))

    def test_reference_topics_are_allowlisted_not_arbitrary_paths(self):
        with self.assertRaises(ValueError): reference(self.root, "../.env")
        self.assertIn("geometry", reference(self.root)["topics"])

    def test_chat_entry_preserves_requested_settings_and_review_permission(self):
        baseline = request(); baseline["specimen"]["samples_per_cell"] = 8
        baseline["impact"] = {"duration_s": .006, "drop_height_mm": 50}
        args = {"title": "Exact requested baseline", "objective": "Explore impact geometry", "max_simulations": 1,
                "rationale": "Use all the requested settings", "request_json": json.dumps(baseline)}
        provider = ResearchProvider([action("finish_study", review_args())], [function_reply("run_agent_study", args), {"text": "Review the study card.", "calls": [], "tokens": 5}])
        service = AgentService(self.app, self.app.jobs / "_agent", provider=provider); self.addCleanup(service.close)
        turn = service.new_turn("Run with 8 samples and 6 ms", llm={"model": "qwen3.5:35b", "effort": "auto"}, execution={"policy": "review"})
        done = self.wait(lambda: service.store.read("turns", turn["id"]), lambda t: t["worker_stopped"])
        key = done["artifacts"][0]["campaign_id"]
        record = self.store.read("campaigns", key)
        self.assertEqual(record["status"], "draft")
        self.assertEqual(len(self.tracked), 0)
        self.assertEqual(record["agent_study"]["baseline"]["impact"]["duration_s"], .006)
        self.assertEqual(record["agent_study"]["baseline"]["specimen"]["samples_per_cell"], 8)
        checked = service.campaigns.preview(key)
        service.campaigns.approve(key, checked["revision"])
        record = self.final(key)
        actual = json.loads((self.app.directory(record["cases"][0]["run_id"]) / "request.json").read_text())
        self.assertEqual(actual, record["cases"][0]["request"])
        self.assertEqual(record["user_task"], "Run with 8 samples and 6 ms")

    def test_started_study_ends_admission_reply_before_model_polls_or_invents_tools(self):
        args = {"title": "Clean handoff", "objective": "Explore geometry", "max_simulations": 1,
                "rationale": "Measure the selected baseline", "request_json": json.dumps(request())}
        provider = ResearchProvider([action("finish_study", review_args())], [function_reply("run_agent_study", args)])
        service = AgentService(self.app, self.app.jobs / "_agent", provider=provider); self.addCleanup(service.close)
        turn = service.new_turn("Start this investigation", llm={"model": "qwen3.5:35b", "effort": "auto"}, execution={"policy": "run"})
        done = self.wait(lambda: service.store.read("turns", turn["id"]), lambda t: t["worker_stopped"])
        self.assertEqual(done["status"], "completed")
        self.assertIn("continues independently", done["text"])
        self.assertEqual(len(provider.messages), 1)
        record = self.final(done["artifacts"][0]["campaign_id"])
        self.assertEqual(len(self.tracked), 1)

    def test_literal_markdown_line_breaks_finish_without_retry_or_extra_experiment(self):
        final_args = review_args(); final_args["notebook"] = "# Findings\n\nMeasured result retained.\tA hypothesis remains uncertain."
        malformed = action("finish_study", final_args)
        malformed["structured"]["arguments_json"] = malformed["structured"]["arguments_json"].replace("\\n", "\n").replace("\\t", "\t")
        service, key, provider = self.start([malformed], count=1)
        record = self.final(key)
        self.assertEqual(len(self.tracked), 1)
        self.assertEqual(record["notebook"], final_args["notebook"])
        self.assertEqual(len(provider.research_calls), 1)
        self.assertTrue(any(s.get("argument_normalisation") for s in record["agent_steps"]))

    def test_line_break_tolerance_cannot_complete_truncated_json_or_allow_nul(self):
        for text in ('{"notebook":"# Findings\n', '{"notebook":"text\x00more"}'):
            with self.subTest(text=text), self.assertRaises((ValueError, json.JSONDecodeError)):
                decode_action_arguments(text)


if __name__ == "__main__":
    unittest.main()
