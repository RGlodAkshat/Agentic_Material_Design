"""Analytical oracle checks and fail-closed benchmark accounting."""
import unittest

import numpy as np

from local_sim.benchmarks import SPECIFICATION, analyze_elastic_benchmark


class ElasticBenchmarkTests(unittest.TestCase):
    def history(self):
        p = SPECIFICATION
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


class ImpactBenchmarkTests(unittest.TestCase):
    def history(self):
        from local_sim.benchmarks import IMPACT_SPECIFICATION
        p = IMPACT_SPECIFICATION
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


if __name__ == "__main__":
    unittest.main()
