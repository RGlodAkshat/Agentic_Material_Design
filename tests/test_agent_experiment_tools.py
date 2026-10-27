"""Real preparation/audits, persistent reuse, exact proposals and failure memory."""
from copy import deepcopy
import json
from unittest.mock import patch
import unittest

from local_sim.agent import AgentService
from local_sim.agent_experiments import (MeshValidation, configuration_comparison, configuration_key,
                                        surface_key, ledger, report, report_markdown)
from local_sim.cancellation import CancelledError
from local_sim.pipeline import prepare_case
from tests.test_agent import FakeProvider, request
from tests.test_agent_study import review_args
from tests import test_agent_stage34 as fixtures


class ExperimentToolTests(unittest.TestCase):
    setUp = fixtures.Stage34Tests.setUp
    worker = fixtures.Stage34Tests.worker
    fixture = fixtures.Stage34Tests.fixture
    wait = fixtures.Stage34Tests.wait

    def service(self):
        service = AgentService(self.app, self.store.root, provider=FakeProvider())
        self.addCleanup(service.close)
        return service

    def draft(self, service):
        return service.campaigns.create_agent_study(request(), title="Evidence", objective="Explore geometry", limits={"max_disk_mb": 0, "min_free_disk_mb": 0})

    def test_real_projection_failure_is_preparation_not_solver_and_is_remembered(self):
        service = self.service(); record = self.draft(service)
        bad = request(); bad["specimen"].update(topology="primitive", phase_radians=[.2, .4, 1.0])
        value = service.campaigns.researcher.execute("validate_mesh", {"request": bad}, record, record["cases"][0])
        self.assertFalse(value["passed"])
        self.assertIn("projection", value["diagnostic"]["message"].lower())
        self.assertIn("Changing only wall thickness", " ".join(value["diagnostic"]["facts"]))
        self.assertEqual(self.app.list_runs(), [])
        latest = self.store.read("campaigns", record["id"])
        self.assertEqual(len(latest["mesh_validations"]), 1)
        context = service.campaigns.researcher.context(latest, latest["cases"][0])
        self.assertFalse(context["mesh_validation_ledger"][0]["passed"])
        self.assertEqual(context["simulations_launched"], 0)
        changed = deepcopy(bad); changed["specimen"]["shell_wall_thickness_mm"] = .8
        comparison = configuration_comparison(latest, bad, changed)
        self.assertEqual(surface_key(bad), surface_key(changed))
        self.assertTrue(comparison["same_surface_validation_failures"])

    def test_good_mesh_reused_for_renamed_exact_request_and_survives_reload(self):
        service = self.service(); req = request()
        value = service.mesh_validation.validate(req)
        self.assertTrue(value["passed"])
        self.assertFalse(value["counts_as_simulation_attempt"])
        req["name"] = "Actual named experiment"
        reloaded = MeshValidation(self.app, self.store)
        cached = reloaded.cached_mesh(req)
        with patch("local_sim.pipeline.generate_tpms", side_effect=AssertionError("Must reuse validated geometry")):
            destination = self.root / "exact-reused"
            prepare_case(req, destination, validated_mesh=cached)
        metadata = json.loads((destination / "metadata.json").read_text())
        self.assertEqual(metadata["mesh_validation_reuse"]["validation_id"], value["validation_id"])
        self.assertEqual(json.loads((destination / "request.json").read_text())["name"], req["name"])
        self.assertEqual(json.loads((destination / "mesh.json").read_text()), cached["mesh"])
        req["specimen"]["shell_wall_thickness_mm"] = .7
        self.assertIsNone(reloaded.cached_mesh(req))

    def test_cache_tampering_is_not_reused(self):
        service = self.service(); req = request()
        result = service.mesh_validation.validate(req)
        path = service.mesh_validation.root / result["validation_id"] / result["prepared_directory"] / "mesh.json"
        path.write_text("{}")
        with self.assertRaisesRegex(ValueError, "hash changed"):
            service.mesh_validation.cached_mesh(req)
        self.assertFalse(service.mesh_validation.validate(req)["passed"])

    def test_cancelled_preparation_can_retry_without_stale_cache(self):
        service = self.service()
        with self.assertRaises(CancelledError):
            service.mesh_validation.validate(request(), cancelled=lambda: True)
        self.assertTrue(service.mesh_validation.validate(request())["passed"])

    def test_count_preview_explicitly_does_not_certify_a_mesh(self):
        service = self.service(); record = self.draft(service)
        value = service.campaigns.researcher.execute("preview_configuration", {"request": request()}, record, record["cases"][0])
        self.assertTrue(value["within_limits"])
        self.assertFalse(value["mesh_validated"])
        self.assertEqual(value["validation_level"], "counts_only")

    def test_bad_mesh_proposal_does_not_submit_or_consume_run_budget(self):
        service = self.service(); record = self.draft(service)
        bad = request(); bad["specimen"].update(topology="primitive", phase_radians=[.2, .4, 1.0])
        with self.assertRaisesRegex(ValueError, "Mesh validation failed"):
            service.campaigns.researcher.execute("propose_experiment", review_args(bad), record, record["cases"][0])
        self.assertFalse(self.app.active_job_id)
        self.assertFalse(any(c.get("run_id") for c in self.store.read("campaigns", record["id"])["cases"]))

    def test_declared_value_mismatch_returns_to_model(self):
        service = self.service(); record = self.draft(service)
        proposed = request(); proposed["specimen"]["shell_wall_thickness_mm"] = .8
        args = review_args(proposed); args["declared_values"]["specimen.shell_wall_thickness_mm"] = .6
        with self.assertRaisesRegex(ValueError, "disagrees with actual submitted input"):
            service.campaigns.researcher.execute("propose_experiment", args, record, record["cases"][0])
        self.assertFalse(self.app.active_job_id)

    def test_duplicate_is_explicit_and_intentional_repeat_stays_agent_choice(self):
        service = self.service(); record = self.draft(service)
        record["cases"][0].update(status="completed", run_id="123456789abc")
        args = review_args(request())
        with self.assertRaisesRegex(ValueError, "repeat_reason"):
            service.campaigns.researcher.execute("propose_experiment", args, record, record["cases"][0])
        args["repeat_reason"] = "A deliberate repeat to inspect reproducibility"
        result = service.campaigns.researcher.execute("propose_experiment", args, record, record["cases"][0])
        self.assertEqual(result["source"], "llm")
        self.assertTrue(result["decision"]["input_comparison"]["duplicate_experiments"])

    def test_search_ledger_includes_failures_exact_inputs_and_measured_facts(self):
        service = self.service(); record = self.draft(service)
        record["cases"][0].update(status="failed", error="Mesh projection residual is too large: .1", run_id="123456789abc")
        tool = service.campaigns.researcher
        rows = tool.execute("list_experiments", {"query": "projection", "status": "failed"}, record, record["cases"][0])["experiments"]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["failure"]["stage"], "surface_projection_or_quality")
        full = tool.execute("read_experiment", {"iteration": 1}, record, record["cases"][0])
        self.assertEqual(full["experiment"]["request"], record["cases"][0]["request"])
        record["cases"][0].update(status="completed", error=None, active_seconds=12,
            result={"metrics": {"peak_contact_force_n": 100}, "execution": {"engine_seconds": 10, "threads": 16}, "checks": [{"name": "convergence", "status": "unavailable"}]})
        candidate = deepcopy(record["cases"][0]); candidate.update(index=1, run_id="abcdef123456")
        candidate["result"]["metrics"]["peak_contact_force_n"] = 80
        record["cases"].append(candidate)
        result = report(record)
        self.assertEqual(result["rows"][1]["baseline_peak_force_reduction_percent"], 20)
        self.assertEqual(result["rows"][0]["engine_seconds"], 10)
        self.assertNotIn("best_run_id", result)
        self.assertIn("100", report_markdown(record))

    def test_comparison_excludes_derived_grid_and_inactive_loading_defaults(self):
        a = request(); b = deepcopy(a)
        b["specimen"].update(dimensions_mm=[19,20,21], samples_per_cell=8)
        fields = [c["path"] for c in configuration_comparison({"cases": []}, a, b)["actual_changes"]]
        self.assertNotIn("specimen.sampling_grid_points", fields)
        self.assertFalse(any(p.startswith("compression.") for p in fields))
        self.assertIn("specimen.dimensions_mm.0", fields)

    def test_seven_run_history_comparison_preserves_all_recorded_series(self):
        from local_sim.agent_analysis import plot_bundle
        ids = [self.fixture("Experiment " + str(i)) for i in range(7)]
        plot = plot_bundle(self.app, ids)
        self.assertEqual(len(plot["series"]), 7)
        self.assertEqual([s["run_id"] for s in plot["series"]], ids)
        with self.assertRaises(ValueError):
            plot_bundle(self.app, ids, y_fields=["contact_force_n", "internal_energy_j"])


if __name__ == "__main__":
    unittest.main()
