"""Analytical oracle checks and fail-closed benchmark accounting."""
import unittest

import numpy as np

from local_sim.benchmarks import SPECIFICATION, analyze_elastic_benchmark


class ElasticBenchmarkTests(unittest.TestCase):
    def history(self, specification=None):
        p = {**SPECIFICATION, **(specification or {})}
        t = np.linspace(0, p["loading_duration_s"] + p["hold_duration_s"], 1001)
        s = np.minimum(t / p["loading_duration_s"], 1)
        displacement = p["compression_mm"] * (10 * s**3 - 15 * s**4 + 6 * s**5)
        stiffness = p["youngs_modulus_mpa"] * p["cube_length_mm"]
        force = stiffness * displacement
        energy = stiffness * displacement**2 / 2  # Solver Nmm units.
        return {"time": t, "Platen DZ": -displacement, "Top wall FNZ": force,
                "INTERNAL ENERGY": energy, "KINETIC ENERGY": np.zeros_like(t),
                "ROTATION ENERGY": np.zeros_like(t), "CONTACT ENERGY": np.zeros_like(t),
                "HOURGLASS ENERGY": np.zeros_like(t), "EXTERNAL WORK": energy.copy()}

    def test_analytical_force_work_and_units(self):
        result = analyze_elastic_benchmark(self.history())
        self.assertTrue(result["passed"])
        self.assertAlmostEqual(result["metrics"]["analytical_final_force_n"], 3000)
        self.assertAlmostEqual(result["metrics"]["measured_internal_energy_j"], 0.15)
        self.assertAlmostEqual(result["metrics"]["measured_stiffness_n_mm"], 30000)
        self.assertFalse(result["experimental_validation"])

    def test_bad_force_scale_and_doubled_energy_fail(self):
        history = self.history()
        history["Top wall FNZ"] *= 1.1
        result = analyze_elastic_benchmark(history)
        self.assertFalse(result["passed"])
        self.assertFalse(result["checks"]["force_relative_error"]["passed"])
        history = self.history()
        history["INTERNAL ENERGY"] *= 2
        result = analyze_elastic_benchmark(history)
        self.assertFalse(result["checks"]["energy_balance_relative_error"]["passed"])
        self.assertFalse(result["checks"]["internal_energy_relative_error"]["passed"])

    def test_windows_converter_control_suffix_cannot_be_silently_called_force(self):
        import csv
        import tempfile
        from pathlib import Path
        from local_sim.benchmarks import read_benchmark_csv
        history = self.history()
        for marker in ("\x04", "\x1e"):
            with self.subTest(marker=repr(marker)), tempfile.TemporaryDirectory() as directory:
                path = Path(directory) / "windows.thy.csv"
                with path.open("w", newline="") as stream:
                    writer = csv.writer(stream)
                    writer.writerow([key + " " + marker if key.endswith(("DZ", "FNZ")) else key for key in history])
                    writer.writerows(zip(*history.values()))
                raw_bytes = path.read_bytes()
                with self.assertRaisesRegex(ValueError, "Unnormalized EOT/RS"):
                    read_benchmark_csv(path)
                self.assertEqual(path.read_bytes(), raw_bytes)

    def test_missing_or_ambiguous_force_is_rejected(self):
        history = self.history()
        history["Other Top FNZ"] = history["Top wall FNZ"]
        with self.assertRaisesRegex(ValueError, "Expected one column"):
            analyze_elastic_benchmark(history)

    def test_independent_reference_uses_changed_material_size_and_displacement(self):
        p = {"youngs_modulus_mpa": 1100.0, "poissons_ratio": .30,
             "density_kg_m3": 1050.0, "cube_length_mm": 8.0, "compression_mm": .04}
        result = analyze_elastic_benchmark(self.history(p), p)
        self.assertTrue(result["passed"])
        self.assertAlmostEqual(result["metrics"]["analytical_final_force_n"], 352.0)
        self.assertAlmostEqual(result["metrics"]["analytical_work_j"], .00704)
        self.assertEqual(SPECIFICATION["youngs_modulus_mpa"], 3000)


class ImpactBenchmarkTests(unittest.TestCase):
    def history(self, specification=None):
        from local_sim.benchmarks import IMPACT_SPECIFICATION
        p = {**IMPACT_SPECIFICATION, **(specification or {})}
        t = np.linspace(0, p["duration_s"], 3001)
        k = p["youngs_modulus_mpa"] * p["cube_length_mm"]
        omega = np.sqrt(k / (p["platen_mass_kg"] / 1000))
        speed = p["initial_velocity_mm_s"]
        contact_start = p["initial_gap_mm"] / speed
        elapsed = t - contact_start
        duration = np.pi / omega
        active = (elapsed >= 0) & (elapsed <= duration)
        compression = np.where(elapsed < 0, speed * elapsed, -speed * (elapsed - duration))
        compression[active] = speed / omega * np.sin(omega * elapsed[active])
        velocity = np.where(elapsed < 0, speed, -speed)
        velocity[active] = speed * np.cos(omega * elapsed[active])
        force = np.where(active, k * compression, 0)
        internal = np.where(active, 0.5 * k * compression**2, 0)
        return {"time": t, "Platen DZ": -compression - p["initial_gap_mm"],
                "Platen VZ": -velocity, "Top wall FNZ": force,
                "INTERNAL ENERGY": internal, "KINETIC ENERGY": p["platen_mass_kg"] / 1000 * velocity**2 / 2,
                "ROTATION ENERGY": np.zeros_like(t), "CONTACT ENERGY": np.zeros_like(t),
                "HOURGLASS ENERGY": np.zeros_like(t), "EXTERNAL WORK": np.zeros_like(t)}

    def test_closed_form_collision_force_impulse_and_rebound(self):
        from local_sim.benchmarks import analyze_impact_benchmark
        result = analyze_impact_benchmark(self.history())
        self.assertTrue(result["passed"])
        self.assertAlmostEqual(result["metrics"]["analytical_peak_force_n"], 547.7225575, places=6)
        self.assertAlmostEqual(result["metrics"]["analytical_contact_impulse_ns"], 0.2)
        self.assertAlmostEqual(result["metrics"]["measured_restitution_coefficient"], 1)
        self.assertAlmostEqual(result["metrics"]["analytical_initial_energy_j"], 0.005)

    def test_incomplete_collision_and_wrong_mass_accounting_fail(self):
        from local_sim.benchmarks import analyze_impact_benchmark
        history = self.history()
        history["KINETIC ENERGY"] *= 2
        result = analyze_impact_benchmark(history)
        self.assertFalse(result["checks"]["energy_balance"]["passed"])
        self.assertFalse(result["checks"]["initial_global_kinetic_energy"]["passed"])
        history = {k: v[:501] for k, v in self.history().items()}
        result = analyze_impact_benchmark(history)
        self.assertFalse(result["checks"]["requested_end_time"]["passed"])
        self.assertFalse(result["checks"]["separated_rebound"]["passed"])

    def test_independent_collision_uses_changed_stiffness_mass_and_speed(self):
        from local_sim.benchmarks import analyze_impact_benchmark
        p = {"youngs_modulus_mpa": 1800.0, "poissons_ratio": .32, "density_kg_m3": 1150.0,
             "cube_length_mm": 6.0, "platen_mass_kg": .75, "initial_velocity_mm_s": 80.0,
             "initial_gap_mm": .003, "duration_s": .0016}
        result = analyze_impact_benchmark(self.history(p), p)
        self.assertTrue(result["passed"])
        self.assertAlmostEqual(result["metrics"]["analytical_contact_impulse_ns"], .12)
        self.assertAlmostEqual(result["metrics"]["analytical_initial_energy_j"], .0024)
        self.assertAlmostEqual(result["metrics"]["analytical_peak_force_n"], 227.68399153, places=7)


class ShellBenchmarkTests(unittest.TestCase):
    def test_cantilever_closed_form_and_reaction_summation(self):
        from local_sim.benchmarks import SHELL_SPECIFICATION, analyze_shell_benchmark
        p = SHELL_SPECIFICATION
        t = np.linspace(0, p["loading_duration_s"] + p["hold_duration_s"], 1501)
        s = np.minimum(t / p["loading_duration_s"], 1)
        d = p["tip_displacement_mm"] * (10*s**3 - 15*s**4 + 6*s**5)
        # Independent Euler-Bernoulli stiffness for this 20 x 1 x .25 mm strip.
        k = 0.00146484375
        energy = k * d**2 / 2
        h = {"time": t, "INTERNAL ENERGY": energy, "KINETIC ENERGY": np.zeros_like(t),
             "ROTATION ENERGY": np.zeros_like(t), "CONTACT ENERGY": np.zeros_like(t),
             "HOURGLASS ENERGY": np.zeros_like(t), "EXTERNAL WORK": energy.copy()}
        for i in range(3):
            h[f"Tip {i} DZ"] = -d
            h[f"Tip {i} REACZ"] = k * d / 3
        result = analyze_shell_benchmark(h)
        self.assertTrue(result["passed"])
        self.assertAlmostEqual(result["metrics"]["measured_final_force_n"], 0.000146484375)
        self.assertAlmostEqual(result["metrics"]["measured_internal_energy_j"], 7.32421875e-9)
        h["Tip 2 REACZ"] *= 2
        self.assertFalse(analyze_shell_benchmark(h)["passed"])


class ParameterValidationTests(unittest.TestCase):
    def test_coupon_exporters_forward_custom_material_and_loading_values(self):
        import tempfile
        from pathlib import Path
        from unittest.mock import patch
        from local_sim.benchmarks import write_elastic_benchmark, write_impact_benchmark, write_shell_benchmark
        cases = [(write_elastic_benchmark, "elastic_cube", {"youngs_modulus_mpa": 1100.0, "cube_length_mm": 8.0, "compression_mm": .04}),
                 (write_impact_benchmark, "elastic_impact", {"youngs_modulus_mpa": 1800.0, "platen_mass_kg": .75, "initial_velocity_mm_s": 80.0}),
                 (write_shell_benchmark, "shell_cantilever", {"youngs_modulus_mpa": 2200.0, "thickness_mm": .15, "tip_displacement_mm": .04})]
        for write, name, overrides in cases:
            with self.subTest(case=name), tempfile.TemporaryDirectory() as directory:
                with patch("local_sim.deck.write_material", return_value="/MAT/LAW1/1\nShared material card\n", create=True) as material:
                    p = write(directory, overrides)
                self.assertEqual(p["youngs_modulus_mpa"], overrides["youngs_modulus_mpa"])
                passed = material.call_args.args[0]
                self.assertEqual(passed["model"], "linear_elastic")
                self.assertEqual(passed["youngs_modulus_mpa"], overrides["youngs_modulus_mpa"])
                text = (Path(directory) / f"{name}_0000.rad").read_text()
                self.assertIn("Shared material card", text)
                if name == "elastic_impact":
                    wall = text.split("/RWALL/PLANE/2\n")[1].splitlines()
                    self.assertEqual(list(map(float, wall[3].split())), [.00075, 0, 0, -80])

    def test_invalid_parameters_and_out_of_scope_oracles_are_rejected(self):
        from local_sim.benchmarks import IMPACT_SPECIFICATION, SHELL_SPECIFICATION, _check_reference_scope, _specification
        for override in ({"unknown": 1}, {"youngs_modulus_mpa": float("nan")},
                         {"density_kg_m3": 0}, {"poissons_ratio": .5}, {"time_step_scale": .95}):
            with self.subTest(override=override), self.assertRaises(ValueError):
                _specification(SPECIFICATION, override)
        for kind, p in (("compression", {**SPECIFICATION, "compression_mm": 1}),
                        ("impact", {**IMPACT_SPECIFICATION, "platen_mass_kg": .001}),
                        ("shell", {**SHELL_SPECIFICATION, "thickness_mm": 1})):
            with self.subTest(kind=kind), self.assertRaises(ValueError):
                _check_reference_scope(p, kind)
        self.assertEqual(_specification(IMPACT_SPECIFICATION, {"initial_gap_mm": 0})["initial_gap_mm"], 0)


class ReferenceSuiteTests(unittest.TestCase):
    def test_exactly_four_jobs_use_distinct_parameters_and_preserve_results(self):
        import json
        import tempfile
        from pathlib import Path
        from unittest.mock import patch
        from local_sim.reference_suite import run_reference_suite
        output = {"passed": True, "metrics": {"reference_error": .001}}
        with tempfile.TemporaryDirectory() as directory:
            with patch("local_sim.reference_suite.run_elastic_benchmark", return_value=output) as compression, \
                 patch("local_sim.reference_suite.run_impact_benchmark", return_value=output) as impact, \
                 patch("local_sim.reference_suite.run_shell_benchmark", return_value=output) as shell:
                result = run_reference_suite(object(), directory)
            self.assertTrue(result["passed"])
            self.assertEqual((compression.call_count, impact.call_count, shell.call_count), (2, 1, 1))
            self.assertEqual(result["completed_solver_jobs"], 4)
            self.assertEqual(result["attempted_case_jobs"], 4)
            self.assertEqual(json.loads((Path(directory) / "suite.json").read_text()), result)
            cases = result["cases"]
            self.assertEqual(len({case["specification"]["youngs_modulus_mpa"] for case in cases}), 4)
            self.assertEqual(cases[2]["specification"]["platen_mass_kg"], .75)
            self.assertEqual(cases[3]["specification"]["thickness_mm"], .15)
            self.assertTrue(all(case["material_model"] == "linear_elastic" for case in cases))

    def test_failed_job_is_preserved_without_retries_and_remaining_jobs_run(self):
        import tempfile
        from unittest.mock import patch
        from local_sim.reference_suite import run_reference_suite
        with tempfile.TemporaryDirectory() as directory:
            with patch("local_sim.reference_suite.run_elastic_benchmark", side_effect=[RuntimeError("engine failure"), {"passed": False}]) as compression, \
                 patch("local_sim.reference_suite.run_impact_benchmark", return_value={"passed": True}) as impact, \
                 patch("local_sim.reference_suite.run_shell_benchmark", return_value={"passed": True}) as shell:
                result = run_reference_suite(object(), directory)
            self.assertFalse(result["passed"])
            self.assertEqual((compression.call_count, impact.call_count, shell.call_count), (2, 1, 1))
            self.assertEqual(result["completed_solver_jobs"], 3)
            self.assertEqual(result["cases"][0]["error"]["message"], "engine failure")
            self.assertEqual(result["cases"][1]["status"], "failed")


if __name__ == "__main__":
    unittest.main()
