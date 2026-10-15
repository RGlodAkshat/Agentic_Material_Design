"""Read-only preflight counts, bounds, resource assumptions and HTTP contract."""
from copy import deepcopy
import http.client
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from local_sim.config import MAX_GRID_POINTS, resolve_case
from local_sim.geometry import generate_tpms, sample_mesh_stats
from local_sim.preflight import PreflightBusy, PreflightService, canonical_fingerprint, heuristic_warnings, memory_status
from local_sim.web import SimulationApp, create_server


def request():
    return {"schema_version": 2, "name": "Read-only review", "test_type": "impact",
            "specimen": {"topology": "gyroid", "dimensions_mm": [20, 20, 20], "cells_per_axis": [1, 1, 1],
                         "samples_per_cell": 6, "shell_wall_thickness_mm": .3},
            "animation_intervals": 30, "history_intervals": 2000}


READY_SOLVER = {"available": True, "threads": 4, "target": "win64"}


class PreflightTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.jobs = self.root / "runs/web"
        self.service = PreflightService(self.root, self.jobs)

    def test_exact_counts_match_prepared_mesh_for_all_topologies_and_rectangular_sampling(self):
        for family in ("gyroid", "diamond", "primitive"):
            with self.subTest(family=family):
                case = request()
                case["specimen"]["topology"] = family
                case["specimen"]["cells_per_axis"] = [3, 3, 3]
                preview = self.service.evaluate(case, solver=READY_SOLVER)
                s = preview["resolved"]["specimen"]
                mesh = generate_tpms(topology=s["topology"], dimensions_mm=s["dimensions_mm"],
                                     cells_per_axis=s["cells_per_axis"], samples_per_cell=s["samples_per_cell"], phase_radians=s["phase_radians"])
                self.assertEqual(preview["mesh"]["node_count"], len(mesh["vertices_mm"]))
                self.assertEqual(preview["mesh"]["triangle_count"], len(mesh["triangles"]))
                self.assertTrue(preview["mesh"]["quality_audit_pending"])
        case = request()
        case["specimen"].update(dimensions_mm=[20, 30, 40], cells_per_axis=[1, 2, 3])
        preview = self.service.evaluate(case, solver=READY_SOLVER)
        self.assertEqual(preview["mesh"]["grid_shape"], [7, 13, 19])
        self.assertEqual(preview["mesh"]["grid_points"], 7 * 13 * 19)
        self.assertAlmostEqual(preview["mesh"]["sampling_spacing_mm"][1], 30 / 12)

    def test_no_smoothing_auditing_jobs_or_solver_execution_and_numeric_formula(self):
        with patch("local_sim.geometry._smooth_on_surface", side_effect=AssertionError("Heavy smoothing forbidden in preview")), \
             patch("local_sim.geometry.audit_mesh", side_effect=AssertionError("Audit belongs to Prepare")), \
             patch("local_sim.solver.Solver.solve", side_effect=AssertionError("No solver in preview")):
            result = self.service.evaluate(request(), solver=READY_SOLVER)
        n, t = result["mesh"]["node_count"], result["mesh"]["triangle_count"]
        self.assertEqual(result["mesh"]["approximate_shell_dofs"], 6 * n)
        self.assertEqual(result["mesh"]["through_thickness_integration_points"], 5 * t)
        self.assertEqual(result["outputs"]["requested_frames"], 31)
        self.assertEqual(result["outputs"]["requested_history_records"], 2001)
        self.assertEqual(result["outputs"]["animation_numeric_bytes"], 8 * (31 * (4 * n + t) + 3 * n + 3 * t))
        self.assertFalse(self.jobs.exists())
        self.assertEqual(list(self.root.iterdir()), [])
        self.assertEqual(result["resources"]["solver_threads"], 4)
        self.assertIn("not a", result["risk"]["label"])
        json.dumps(result, allow_nan=False)

    def test_grid_guard_and_invalid_inputs_run_before_sampling_allocation(self):
        bad = request()
        bad["specimen"]["cells_per_axis"] = [100, 100, 100]
        with patch("local_sim.preflight.sample_mesh_stats") as sample:
            with self.assertRaisesRegex(ValueError, "memory guard"):
                self.service.evaluate(bad)
            sample.assert_not_called()
        self.assertFalse(self.jobs.exists())

    def test_geometry_cache_is_bounded_and_does_not_cache_resource_snapshots(self):
        service = PreflightService(self.root, self.jobs, cache_size=2)
        first = service.evaluate(request(), solver=READY_SOLVER)
        renamed = request()
        renamed["name"] = "Different label"
        second = service.evaluate(renamed, solver=READY_SOLVER)
        self.assertTrue(second["mesh"]["sampling_cache_hit"])
        self.assertEqual(first["request_fingerprint"], second["request_fingerprint"])
        changed = request()
        changed["animation_intervals"] = 40
        third = service.evaluate(changed, solver=READY_SOLVER)
        self.assertTrue(third["mesh"]["sampling_cache_hit"])
        self.assertNotEqual(first["request_fingerprint"], third["request_fingerprint"])
        for size in (21, 22):
            changed["specimen"]["dimensions_mm"] = [size] * 3
            service.evaluate(changed, solver=READY_SOLVER)
        self.assertEqual(len(service.cache), 2)
        repeated = service.evaluate(request(), solver=READY_SOLVER)
        self.assertFalse(repeated["mesh"]["sampling_cache_hit"])
        second["mesh"]["node_count"] = 1
        self.assertGreater(service.evaluate(request(), solver=READY_SOLVER)["mesh"]["node_count"], 1)

    def test_only_one_concurrent_sampling_and_gate_releases_after_errors(self):
        entered, release = threading.Event(), threading.Event()
        results = []

        def sample(s):
            entered.set()
            release.wait(timeout=5)
            return {"node_count": 100, "triangle_count": 200, "grid_shape": [7, 7, 7], "sampling_spacing_mm": [1, 1, 1]}

        def work():
            results.append(self.service.evaluate(request(), solver=READY_SOLVER))

        with patch("local_sim.preflight.sample_mesh_stats", side_effect=sample):
            thread = threading.Thread(target=work)
            thread.start()
            try:
                self.assertTrue(entered.wait(timeout=5))
                other = PreflightService(self.root, self.jobs)
                with self.assertRaises(PreflightBusy):
                    other.evaluate(request(), solver=READY_SOLVER)
            finally:
                release.set()
                thread.join(timeout=5)
        self.assertEqual(len(results), 1)
        other = PreflightService(self.root, self.jobs)
        with patch("local_sim.preflight.sample_mesh_stats", side_effect=ValueError("Sampling error")):
            with self.assertRaisesRegex(ValueError, "Sampling error"):
                other.evaluate(request())
        self.assertGreater(other.evaluate(request(), solver=READY_SOLVER)["mesh"]["node_count"], 0)

    def test_previous_engine_time_requires_exact_settings_and_thread_count(self):
        case = resolve_case(request())
        case["name"] = "Historical display name"
        directory = self.jobs / "abc123" / "run"
        directory.mkdir(parents=True)
        (directory / "case.json").write_text(json.dumps(case))
        (directory / "execution.json").write_text(json.dumps({"threads": 4, "solver_completed": True,
            "runs": [{"tool": "engine", "exit_code": 0, "elapsed_s": 12.5}]}))
        (directory / "summary.json").write_text('{}')
        (directory / "status.json").write_text('{"status":"completed"}')
        measured = self.service.evaluate(request(), solver=READY_SOLVER)["previous_engine_measurement"]
        self.assertEqual(measured["engine_elapsed_s"], 12.5)
        self.assertIn("Not a prediction", measured["scope"])
        self.assertIsNone(self.service.evaluate(request(), solver={**READY_SOLVER, "threads": 2})["previous_engine_measurement"])
        for field, value in (("time_step_scale", .2), ("animation_intervals", 50), ("history_intervals", 3000)):
            changed = request()
            changed[field] = value
            self.assertIsNone(self.service.evaluate(changed, solver=READY_SOLVER)["previous_engine_measurement"])
        (directory / "status.json").write_text('{"status":"cancelled"}')
        self.assertIsNone(self.service.evaluate(request(), solver=READY_SOLVER)["previous_engine_measurement"])
        self.assertIsNone(PreflightService(self.root, self.jobs, saved_lookup_limit=0).evaluate(request(), solver=READY_SOLVER)["previous_engine_measurement"])
        self.assertEqual(canonical_fingerprint(case), canonical_fingerprint(resolve_case(request())))

    def test_resource_warnings_are_explicit_heuristics_and_offer_actions(self):
        mesh = {"grid_guard_fraction": .95, "reference_triangle_ratio": 9}
        outputs = {"requested_frames": 1201, "requested_history_records": 80001, "animation_numeric_bytes": 500}
        resources = {"memory_available_bytes": 1000, "free_disk_bytes": 1000, "solver_available": True, "solver_threads": 32, "logical_cores": 16}
        warnings = heuristic_warnings(mesh, outputs, resources)
        codes = {warning["code"] for warning in warnings}
        self.assertTrue({"sampling_budget", "mesh_size", "animation_count", "numeric_data_ram", "numeric_data_disk", "thread_oversubscription"}.issubset(codes))
        self.assertTrue(all(warning["recommendation"] for warning in warnings))
        self.assertNotIn("runtime_seconds", outputs)
        memory = memory_status()
        if memory["memory_total_bytes"] is not None:
            self.assertGreater(memory["memory_total_bytes"], 0)
        if memory["memory_available_bytes"] is not None:
            self.assertGreaterEqual(memory["memory_available_bytes"], 0)

    def test_recorded_pace_requires_exact_settings_verified_threads_and_sufficient_cycles(self):
        directory = self.jobs / "recorded" / "run"
        directory.mkdir(parents=True)
        case = resolve_case(request())
        (directory / "case.json").write_text(json.dumps(case))
        (directory / "status.json").write_text('{"status":"cancelled"}')
        log = ("NUMBER OF HMPP PROCESSES     4\n" + "header filler\n" * 6000 +
               "NC= 5000 T= 8.7609E-05 DT= 1.7522E-08 ERR=0\n"
               " ELAPSED TIME= 120.29 s REMAINING TIME=3998.75 s\n")
        log_path = directory / "engine.log"
        log_path.write_text(log)
        result = self.service.evaluate(request(), solver=READY_SOLVER)
        pace = result["previous_engine_progress"]
        self.assertEqual(pace["recorded_status"], "cancelled")
        self.assertEqual(pace["threads"], 4)
        self.assertEqual(pace["cycles"], 5000)
        self.assertAlmostEqual(pace["coverage_fraction"], 8.7609e-5 / .003)
        self.assertAlmostEqual(pace["projected_engine_total_s"], 120.29 * .003 / 8.7609e-5)
        self.assertIn("not a current ETA", pace["scope"])
        self.assertIsNone(self.service.evaluate(request(), solver={**READY_SOLVER, "threads": 2})["previous_engine_progress"])
        changed = request()
        changed["time_step_scale"] = .2
        self.assertIsNone(self.service.evaluate(changed, solver=READY_SOLVER)["previous_engine_progress"])
        for replacement in (log.replace("HMPP PROCESSES     4", "HMPP PROCESSES     2"),
                            log.replace("NC= 5000", "NC= 10"),
                            log.replace("120.29 s", "0 s"),
                            log + "NORMAL TERMINATION\n"):
            log_path.write_text(replacement)
            self.assertIsNone(self.service.evaluate(request(), solver=READY_SOLVER)["previous_engine_progress"])
        log_path.write_text(log)
        (directory / "status.json").write_text('{"status":"completed"}')
        self.assertIsNone(self.service.evaluate(request(), solver=READY_SOLVER)["previous_engine_progress"])

    def test_curated_engine_evidence_uses_existing_website_identifiers(self):
        for relative, expected in (
            ("results/local_v1/impact", "baseline-gyroid"),
            ("results/local_v1/comparisons/coarse_dt06", "comparison-coarse"),
            ("results/local_v1/comparisons/coarse_dt03", "comparison-smallstep"),
        ):
            with self.subTest(identifier=expected), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                directory = root / relative
                directory.mkdir(parents=True)
                (directory / "case.json").write_text(json.dumps(resolve_case(request())))
                (directory / "execution.json").write_text(json.dumps({"threads": 4, "solver_completed": True,
                    "runs": [{"tool": "engine", "exit_code": 0, "elapsed_s": 12.5}]}))
                (directory / "summary.json").write_text('{}')
                result = PreflightService(root, root / "runs/web").evaluate(request(), solver=READY_SOLVER)
                self.assertEqual(result["previous_engine_measurement"]["run_id"], expected)

    def test_profiles_have_measured_counts_and_finer_or_longer_runs_get_cautions(self):
        result = self.service.evaluate(request(), solver=READY_SOLVER)
        for profile in result["suggested_profiles"]:
            s = resolve_case({"schema_version": 2, "specimen": {
                key: profile[key] for key in ("topology", "dimensions_mm", "cells_per_axis", "samples_per_cell")}})["specimen"]
            actual = sample_mesh_stats(s)
            self.assertEqual(profile["node_count"], actual["node_count"])
            self.assertEqual(profile["triangle_count"], actual["triangle_count"])
        changed = request()
        changed["specimen"]["samples_per_cell"] = 10
        changed["impact"] = {"duration_s": .04}
        warnings = self.service.evaluate(changed, solver=READY_SOLVER)["warnings"]
        self.assertTrue({"fine_sampling", "long_simulation_window"}.issubset({warning["code"] for warning in warnings}))


class PreflightHTTPTests(unittest.TestCase):
    def test_http_preflight_origin_guard_busy_and_validation_create_no_jobs(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            app = SimulationApp(root)
            server = create_server(app, 0)
            thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": .02}, daemon=True)
            thread.start()

            def post(case, headers=None):
                connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=5)
                try:
                    connection.request("POST", "/api/preflight", json.dumps({"request": case}), {"Content-Type": "application/json", **(headers or {})})
                    response = connection.getresponse()
                    return response.status, json.loads(response.read())
                finally:
                    connection.close()

            try:
                code, result = post(request())
                self.assertEqual(code, 200)
                self.assertGreater(result["mesh"]["node_count"], 0)
                self.assertEqual(result["mesh"]["max_grid_points"], MAX_GRID_POINTS)
                code, _ = post(request(), {"Origin": "https://attacker.example"})
                self.assertEqual(code, 403)
                bad = request()
                bad["specimen"]["samples_per_cell"] = 1000
                code, _ = post(bad)
                self.assertEqual(code, 400)
                with patch.object(app.preflight, "evaluate", side_effect=PreflightBusy("Please retry")):
                    code, result = post(request())
                    self.assertEqual(code, 409)
                    self.assertEqual(result["error"]["type"], "PreflightBusy")
                self.assertFalse(app.jobs.exists())
                self.assertIsNone(app.active_job_id)
                self.assertEqual(list(root.iterdir()), [])
            finally:
                server.shutdown()
                thread.join(timeout=3)
                server.server_close()
                app.close()


if __name__ == "__main__":
    unittest.main()
