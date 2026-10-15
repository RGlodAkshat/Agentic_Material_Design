"""Analytic mechanics checks, accounting failures, and honest field presentation."""

import json
import base64
import gzip
import math
import re
import tempfile
import unittest
from pathlib import Path

import numpy as np

from local_sim.report import write_report
from local_sim.results import analyze_history, normalize_history


class ResultsTests(unittest.TestCase):
    def impact(self):
        # Undamped mass-spring collision: m=1 kg, k=1000 N/m, v0=1 m/s.
        omega = math.sqrt(1000)
        t = np.linspace(0, math.pi / omega, 501)
        x = np.sin(omega * t) / omega
        v = np.cos(omega * t)
        history = {"time_s": t, "contact_force_n": 1000 * x,
                   "platen_displacement_mm": x * 1000,
                   "platen_velocity_mm_s": v * 1000,
                   "kinetic_energy_j": v ** 2 / 2,
                   "internal_energy_j": 1000 * x ** 2 / 2,
                   "external_work_j": np.zeros_like(t),
                   "artificial_energy_j": np.zeros_like(t)}
        metadata = {"test_type": "impact", "impactor_mass_kg": 1,
                    "initial_energy_j": 0.5, "solver_completed": True,
                    "geometry_quality": {"passed": True}, "convergence": {"passed": True}}
        return history, metadata

    def test_elastic_collision_impulse_rebound_and_balance(self):
        history, meta = self.impact()
        result = analyze_history(history, meta)
        self.assertEqual(result["numerical_status"], "checks_passed")
        self.assertAlmostEqual(result["metrics"]["peak_contact_force_n"], math.sqrt(1000), places=8)
        self.assertAlmostEqual(result["metrics"]["contact_impulse_ns"], 2, places=4)
        self.assertAlmostEqual(result["metrics"]["net_contact_work_j"], 0, places=10)
        self.assertAlmostEqual(result["metrics"]["restitution_coefficient_at_end"], 1, places=10)
        self.assertIsNone(result["energies"]["plastic_energy_j"])
        self.assertIn("not established", result["experimental_validation"])

    def test_linear_compression_modulus_work_and_specific_work(self):
        t = np.linspace(0, 1, 1001)
        d = 30 * t  # Overshoots 50%; metric must interpolate to 25 mm.
        f = 200 * d  # E=100 MPa, A=100 mm², H=50 mm.
        ie = 200 * d ** 2 / 2000
        history = {"time_s": t, "platen_displacement_mm": d, "contact_force_n": f,
                   "kinetic_energy_j": np.zeros_like(t), "internal_energy_j": ie,
                   "external_work_j": ie, "artificial_energy_j": np.zeros_like(t)}
        result = analyze_history(history, {"test_type": "compression", "specimen_height_mm": 50,
                                           "specimen_area_mm2": 100, "mass_kg": 0.01})
        self.assertAlmostEqual(result["metrics"]["compressive_modulus_mpa_2_to_5_percent"], 100, places=8)
        self.assertAlmostEqual(result["metrics"]["work_to_50_percent_j"], 62.5, places=4)
        self.assertAlmostEqual(result["metrics"]["work_to_50_percent_per_mass_j_kg"], 6250, places=2)
        self.assertAlmostEqual(result["metrics"]["work_to_50_percent_per_volume_j_mm3"], .0125, places=7)
        self.assertAlmostEqual(result["metrics"]["terminal_engineering_strain"], .6)
        self.assertAlmostEqual(result["metrics"]["initial_stiffness_n_mm_2_to_5_percent"], 200)
        self.assertAlmostEqual(result["metrics"]["peak_engineering_stress_mpa"], 60)
        self.assertAlmostEqual(result["metrics"]["work_to_current_strain_limit_j"], 90)

    def test_time_matched_quasi_static_screen_catches_early_inertia(self):
        history = {"time_s": [0, 1, 2, 3], "contact_force_n": [0, 1, 2, 3],
                   "platen_displacement_mm": [0, 1, 2, 3],
                   "internal_energy_j": [0, .2, 1, 10],
                   "kinetic_energy_j": [0, .1, 0, 0],
                   "external_work_j": [0, .3, 1, 10]}
        result = analyze_history(history, {"test_type": "compression"})
        check = next(c for c in result["checks"] if c["name"] == "quasi_static_max_kinetic_internal_ratio")
        self.assertEqual(check["status"], "failed")
        self.assertAlmostEqual(check["value"], .5)

    def test_missing_work_is_unavailable_and_energy_drift_is_failed(self):
        history, meta = self.impact()
        del history["external_work_j"]
        result = analyze_history(history, meta)
        check = next(c for c in result["checks"] if c["name"] == "energy_balance_relative_error")
        self.assertEqual(check["status"], "unavailable")
        history["external_work_j"] = np.zeros_like(history["time_s"])
        history["internal_energy_j"] = history["internal_energy_j"] + np.linspace(0, .1, 501)
        result = analyze_history(history, meta)
        self.assertEqual(result["numerical_status"], "checks_failed")

    def test_source_aggregate_is_not_added_to_internal_twice(self):
        history, meta = self.impact()
        history["accounted_balance_energy_j"] = history["kinetic_energy_j"] + history["internal_energy_j"]
        history["internal_energy_j"] *= 5  # Deliberately proves aggregate is used alone.
        result = analyze_history(history, meta)
        check = next(c for c in result["checks"] if c["name"] == "energy_balance_relative_error")
        self.assertEqual(check["status"], "passed")
        self.assertAlmostEqual(check["value"], 0, places=10)

    def test_history_validation_and_no_unreached_half_strain_metric(self):
        with self.assertRaisesRegex(ValueError, "strictly"):
            normalize_history({"time_s": [0, 0], "contact_force_n": [0, 1], "platen_displacement_mm": [0, 1]})
        history, _ = self.impact()
        result = analyze_history(history, {"test_type": "compression", "specimen_height_mm": 100,
                                           "specimen_area_mm2": 100, "mass_kg": .01})
        self.assertIsNone(result["metrics"]["work_to_50_percent_j"])

    def test_report_embeds_only_actual_frames_and_escapes_provenance(self):
        history, meta = self.impact()
        meta["structure"] = "</script><script>bad()</script>"
        result = analyze_history(history, meta)
        vertices = [[0, 0, 0], [1, 0, 0], [0, 1, 1]]
        frames = {"time_s": [0, .1], "displacement_mm": np.zeros((2, 3, 3)),
                  "fixture_vertices_mm": [[[0, 0, 2], [1, 0, 2], [0, 1, 2]], [[0, 0, 1], [1, 0, 1], [0, 1, 1]]],
                  "fixture_triangles": [[0, 1, 2]], "fixture_part_ids": [2]}
        with tempfile.TemporaryDirectory() as directory:
            report = write_report(Path(directory) / "report.html", history, result, vertices, [[0, 1, 2]], frames, meta)
            text = report.read_text(encoding="utf-8")
            self.assertNotIn("<script>bad()", text)
            payload = re.search(r'<script type="application/json" id="payload">(.*?)</script>', text, re.S).group(1)
            encoded = json.loads(payload)
            self.assertEqual(encoded["encoding"], "gzip-base64")
            decoded = json.loads(gzip.decompress(base64.b64decode(encoded["data"])))
            self.assertEqual(decoded["animation"]["displacement_mm"], frames["displacement_mm"].tolist())
            self.assertEqual(decoded["animation"]["fixture_vertices_mm"], frames["fixture_vertices_mm"])
            self.assertNotIn("nodal_stress_mpa", decoded["animation"])
            self.assertIn("Unavailable", text)
            self.assertNotIn("https://", text)
            self.assertNotRegex(text, r"__[A-Z]+__")

    def test_part_hourglass_cannot_be_concealed_by_zero_global_hourglass(self):
        history, meta = self.impact()
        history["part_artificial_energy_j"] = np.full(len(history["time_s"]), .05)
        result = analyze_history(history, meta)
        check = next(c for c in result["checks"] if c["name"] == "artificial_to_peak_internal_energy")
        self.assertEqual(check["status"], "failed")
        self.assertAlmostEqual(check["value"], .1)
        self.assertEqual(result["energies"]["artificial_energy_j"]["maximum"], 0)
        self.assertEqual(result["energies"]["part_artificial_energy_j"]["maximum"], .05)

    def test_prescribed_platen_kinetic_energy_is_not_specimen_inertia(self):
        t = np.linspace(0, 1, 101)
        d = 2.5 * t
        ie = d ** 2 / 10
        history = {"time_s": t, "contact_force_n": 200 * d, "platen_displacement_mm": d,
                   "internal_energy_j": ie, "kinetic_energy_j": ie * .001 + 1,
                   "part_kinetic_energy_j": ie * .001, "rotation_energy_j": ie * .001,
                   "external_work_j": ie * 1.002}
        result = analyze_history(history, {"test_type": "compression", "specimen_height_mm": 50, "specimen_area_mm2": 100, "mass_kg": .01})
        check = next(c for c in result["checks"] if c["name"] == "quasi_static_max_kinetic_internal_ratio")
        self.assertEqual(check["status"], "passed")
        self.assertAlmostEqual(check["value"], .002)
        self.assertIn("platen translational KE excluded", check["detail"])
        self.assertIsNone(result["metrics"]["work_to_50_percent_j"])
        self.assertAlmostEqual(result["metrics"]["work_to_current_strain_limit_j"], .625)
        self.assertAlmostEqual(result["metrics"]["work_to_current_strain_limit_per_mass_j_kg"], 62.5)
        self.assertAlmostEqual(result["metrics"]["compressive_modulus_mpa_2_to_5_percent"], 100)

    def test_incomplete_modulus_fit_window_stays_unavailable(self):
        t = np.linspace(0, 1, 101)
        h = {"time_s": t, "contact_force_n": 200 * t, "platen_displacement_mm": t}
        result = analyze_history(h, {"test_type": "compression", "specimen_height_mm": 50, "specimen_area_mm2": 100})
        self.assertIsNone(result["metrics"]["compressive_modulus_mpa_2_to_5_percent"])

    def test_report_preserves_scoped_comparison_and_only_curated_local_links(self):
        history, meta = self.impact()
        meta["convergence"] = {"passed": True, "scope": "Two captured runs only",
                               "comparisons": [{"kind": "time_step", "status": "passed", "comparison_end_s": .1,
                                                "reference_directory": "/private/run_a", "candidate_directory": "/private/run_b",
                                                "reference_report": "reference.html", "candidate_report": "https://unrelated.example/report.html",
                                                "metrics": {"peak_force_n": {"reference": 100, "candidate": 101, "relative_difference": .01}},
                                                "checks": [{"name": "same_physical_model", "passed": True},
                                                           {"name": "peak_force_n", "passed": True, "relative_difference": .01, "limit": .05}]}]}
        with tempfile.TemporaryDirectory() as directory:
            Path(directory, "reference.html").write_text("curated reference")
            path = write_report(Path(directory, "report.html"), history, analyze_history(history, meta), metadata=meta)
            text = path.read_text(encoding="utf-8")
        self.assertIn("Two captured runs only", text)
        self.assertIn("asymptotic mesh convergence", text)
        self.assertIn('<a href="reference.html">run_a</a>', text)
        self.assertNotIn('<a href="https://unrelated.example', text)
        self.assertIn("1%", text)

    def test_rectangular_geometry_selects_axis_height_and_loaded_footprint(self):
        dimensions = np.array([20., 30., 40.])
        for index, axis in enumerate("xyz"):
            with self.subTest(axis=axis):
                height = dimensions[index]
                area = np.prod(np.delete(dimensions, index))
                t = np.linspace(0, 1, 101)
                d = .05 * height * t
                force = 100 * area / height * d
                history = {"time_s": t, "contact_force_n": force, "platen_displacement_mm": d}
                meta = {"test_type": "compression", "geometry": {"dimensions_mm": dimensions.tolist(), "loading_axis": axis}}
                result = analyze_history(history, meta)
                self.assertAlmostEqual(result["metrics"]["compressive_modulus_mpa_2_to_5_percent"], 100)
                self.assertAlmostEqual(result["metrics"]["initial_stiffness_n_mm_2_to_5_percent"], 100 * area / height)
                self.assertAlmostEqual(result["metrics"]["peak_engineering_stress_mpa"], 5)
                self.assertAlmostEqual(result["metrics"]["work_to_current_strain_limit_j"], 3)
        result = analyze_history(history, {"test_type": "compression", "height_mm": 40, "footprint_area_mm2": 600})
        self.assertAlmostEqual(result["metrics"]["compressive_modulus_mpa_2_to_5_percent"], 100)

    def test_report_uses_actual_topology_axis_dimensions_and_material_status(self):
        history, _ = self.impact()
        meta = {"geometry": {"topology": "diamond", "dimensions_mm": [20, 30, 40], "loading_axis": "y"},
                "material": {"name": "Example steel", "model": "linear_elastic", "calibration_status": "LAB_CALIBRATED"}}
        with tempfile.TemporaryDirectory() as directory:
            text = write_report(Path(directory) / "report.html", history, analyze_history(history, meta), metadata=meta).read_text(encoding="utf-8")
        self.assertIn("Diamond · Impact", text)
        self.assertIn("Loading axis Y", text)
        self.assertIn("Dimensions X × Y × Z: 20 × 30 × 40 mm", text)
        self.assertIn("Example steel", text)
        self.assertIn("Material calibration: LAB CALIBRATED", text)
        self.assertIn("Derived recoverable energy (linear-elastic IE)", text)

    def test_invalid_loading_axis_is_rejected(self):
        history, _ = self.impact()
        with self.assertRaisesRegex(ValueError, "loading_axis"):
            analyze_history(history, {"loading_axis": "vertical"})


if __name__ == "__main__":
    unittest.main()
