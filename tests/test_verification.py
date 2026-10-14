"""Convergence screens preserve physics and cannot certify missing evidence."""
import csv
import json
import tempfile
import unittest
from pathlib import Path

import numpy as np

from local_sim.verification import compare_impact_runs


class VerificationTests(unittest.TestCase):
    def make_run(self, path, *, scale=0.3, resolution=6, force_scale=1.0, shift=0.0,
                 thickness=1.5, duration=0.002, failed_physics=False):
        path.mkdir()
        t = np.linspace(0, duration, 1001)
        phase = np.clip((t - shift) / 0.001, 0, 1)
        active = (t >= shift) & (t <= shift + 0.001)
        f = np.where(active, np.sin(np.pi * phase), 0) * 1000 * force_scale
        d = np.where(active, np.sin(np.pi * phase), -(t - shift - 0.001) * 1000)
        velocity = np.where(active, np.cos(np.pi * phase), -1) * 1000
        meta = {"solver_completed": True, "test_type": "impact", "gravity_enabled": False,
                "solver": "OpenCourant", "release": "latest-20261011"}
        mesh = {"topology": "gyroid", "size_mm": 50, "cells_per_axis": 3,
                "phase_radians": [0.2, 0.4, 1], "loading_axis": "z",
                "shell_wall_thickness_mm": thickness, "samples_per_cell": resolution,
                "vertices_mm": [[0, 0, 0], [1, 0, 0], [0, 0, 1]], "triangles": [[1, 2, 3]]}
        case = {"material": {"youngs_modulus_mpa": 3000}, "friction_coefficient": 0.2,
                "impact": {"impactor_mass_kg": 1, "drop_height_mm": 100,
                           "initial_gap_mm": 0.5, "duration_s": duration}, "time_step_scale": scale}
        summary = {"checks": [{"name": "solver_completed", "status": "passed"},
                              {"name": "geometry_quality", "status": "passed"},
                              {"name": "force_acceleration_nrmse", "status": "passed"},
                              {"name": "energy_balance_relative_error", "status": "failed" if failed_physics else "passed"},
                              {"name": "artificial_to_peak_internal_energy", "status": "passed"},
                              {"name": "convergence", "status": "unavailable"}]}
        for name, value in (("metadata", meta), ("mesh", mesh), ("case", case), ("summary", summary)):
            (path / f"{name}.json").write_text(json.dumps(value))
        with (path / "history.csv").open("w", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(["time_s", "contact_force_n", "platen_displacement_mm", "platen_velocity_mm_s"])
            writer.writerows(zip(t, f, d, velocity))

    def test_missing_runs_are_unavailable(self):
        with tempfile.TemporaryDirectory() as directory:
            result = compare_impact_runs(Path(directory) / "a", Path(directory) / "b", kind="mesh")
            self.assertEqual(result["status"], "unavailable")
            self.assertIsNone(result["passed"])

    def test_common_completed_event_can_have_different_job_duration(self):
        with tempfile.TemporaryDirectory() as directory:
            a, b = Path(directory) / "a", Path(directory) / "b"
            self.make_run(a, scale=0.3, duration=0.006)
            self.make_run(b, scale=0.6, force_scale=1.02)
            result = compare_impact_runs(a, b, kind="time_step", comparison_end_s=0.002)
            self.assertTrue(result["passed"])
            self.assertEqual(result["limit"], 0.05)
            self.assertEqual(result["comparison_end_s"], 0.002)

    def test_fixed_thickness_mesh_passes_and_recalibrated_thickness_fails(self):
        with tempfile.TemporaryDirectory() as directory:
            a, b, c = [Path(directory) / name for name in "abc"]
            self.make_run(a, resolution=6)
            self.make_run(b, resolution=8, force_scale=1.08)
            self.make_run(c, resolution=8, thickness=1.51)
            self.assertTrue(compare_impact_runs(a, b, kind="mesh")["passed"])
            result = compare_impact_runs(a, c, kind="mesh")
            self.assertFalse(result["passed"])
            physical = next(check for check in result["checks"] if check["name"] == "same_physical_model")
            self.assertIn("shell_wall_thickness_mm", physical["differing_fields"])

    def test_shifted_curve_and_incomplete_collision_cannot_pass_same_peak(self):
        with tempfile.TemporaryDirectory() as directory:
            a, b, c = [Path(directory) / name for name in "abc"]
            self.make_run(a)
            self.make_run(b, scale=0.6, shift=0.0001)
            self.make_run(c, scale=0.6, duration=0.0007)
            result = compare_impact_runs(a, b, kind="time_step")
            self.assertFalse(result["passed"])
            curve = next(check for check in result["checks"] if check["name"] == "force_curve_relative_l2_error")
            self.assertFalse(curve["passed"])
            incomplete = compare_impact_runs(a, c, kind="time_step")
            self.assertFalse(incomplete["passed"])
            self.assertFalse(next(check for check in incomplete["checks"] if check["name"] == "candidate_complete_collision")["passed"])

    def test_energy_failure_or_changing_two_discretizations_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            a, b, c = [Path(directory) / name for name in "abc"]
            self.make_run(a)
            self.make_run(b, scale=0.6, failed_physics=True)
            self.make_run(c, scale=0.6, resolution=8)
            self.assertFalse(compare_impact_runs(a, b, kind="time_step")["passed"])
            self.assertFalse(compare_impact_runs(a, c, kind="mesh")["passed"])

    def test_missing_mandatory_physics_check_is_not_a_pass(self):
        with tempfile.TemporaryDirectory() as directory:
            a, b = Path(directory) / "a", Path(directory) / "b"
            self.make_run(a)
            self.make_run(b, scale=0.6)
            summary = json.loads((b / "summary.json").read_text())
            summary["checks"] = [check for check in summary["checks"] if check["name"] != "force_acceleration_nrmse"]
            (b / "summary.json").write_text(json.dumps(summary))
            result = compare_impact_runs(a, b, kind="time_step")
            self.assertFalse(result["passed"])
            self.assertFalse(next(check for check in result["checks"] if check["name"] == "independent_physics_checks")["passed"])


if __name__ == "__main__":
    unittest.main()
