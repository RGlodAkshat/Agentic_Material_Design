"""Observed EOT/RS repairs require identities, preserve evidence, and run once."""
import csv
from io import StringIO
import tempfile
import unittest
from pathlib import Path

import numpy as np

from local_sim.benchmarks import analyze_elastic_benchmark, read_benchmark_csv
from local_sim.conversion import normalize_native_history


class ConversionTests(unittest.TestCase):
    def fixture(self, directory, *, eot=True, label="FNZ", kind=102, marker="\x04"):
        path = Path(directory) / "case_0001.thy.csv"
        marker = marker if eot else ""
        with path.open("w", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(["time", "INTERNAL ENERGY", f"Wall 2 {label:<10}{marker} ", f"Node 9 {'VZ':<10}{marker} "])
            writer.writerows([["0", "1.234567e-08", "0", "-100"],
                              ["0.1", "2.234567e-08", "10", "-50"],
                              ["0.3", "3.234567e-08", "40", "100"]])
        titles = Path(str(path)[:-4] + "_TITLES")
        titles.write_bytes(f"{kind:10d}\r\n{label:<10}\r\n{0:10d}\r\n{'VZ':<10}\r\n".encode())
        return path, titles

    def test_metadata_backed_irregular_time_derivative_and_raw_preservation(self):
        with tempfile.TemporaryDirectory() as directory:
            path, _ = self.fixture(directory)
            before = list(csv.reader(StringIO(path.read_text())))
            raw = path.read_bytes()
            with self.assertWarnsRegex(RuntimeWarning, "cumulative impulses"):
                provenance = normalize_native_history(path)
            after = list(csv.reader(StringIO(path.read_text())))
            self.assertEqual(Path(str(path) + ".raw").read_bytes(), raw)
            np.testing.assert_allclose([float(row[2]) for row in after[1:]], [100, 40 / 0.3, 150], rtol=1e-6)
            self.assertEqual([row[:2] + row[3:] for row in before[1:]],
                             [row[:2] + row[3:] for row in after[1:]])
            self.assertEqual(provenance["corrected_impulse_columns"][0]["output_type"], 102)
            self.assertNotIn("\x04", "".join(after[0]))
            normalized = path.read_bytes()
            self.assertEqual(normalize_native_history(path), provenance)
            self.assertEqual(path.read_bytes(), normalized)

    def test_native_corrected_force_csv_is_unchanged(self):
        with tempfile.TemporaryDirectory() as directory:
            path, _ = self.fixture(directory, eot=False)
            raw = path.read_bytes()
            result = normalize_native_history(path)
            self.assertEqual(result["status"], "unmodified_native_converter")
            self.assertEqual(result["corrected_impulse_columns"], [])
            self.assertEqual(path.read_bytes(), raw)
            self.assertFalse(Path(str(path) + ".raw").exists())

    def test_all_axis_force_reaction_selectors_preserve_identity_proof(self):
        for axis in "XYZ":
            for prefix, kind in (("FN", 102), ("FT", 101), ("REAC", 0)):
                with self.subTest(channel=prefix + axis), tempfile.TemporaryDirectory() as directory:
                    path, _ = self.fixture(directory, label=prefix + axis, kind=kind, marker="\x1e")
                    with self.assertWarns(RuntimeWarning):
                        normalized = normalize_native_history(path)
                    rows = list(csv.reader(StringIO(path.read_text())))
                    np.testing.assert_allclose([float(row[2]) for row in rows[1:]], [100, 40 / .3, 150], rtol=1e-6)
                    self.assertEqual(normalized["corrected_impulse_columns"][0]["variable"], prefix + axis)
        with tempfile.TemporaryDirectory() as directory:
            path, _ = self.fixture(directory, label="FNX", kind=0)
            raw = path.read_bytes()
            with self.assertRaisesRegex(ValueError, "Unsupported"):
                normalize_native_history(path)
            self.assertEqual(path.read_bytes(), raw)

    def test_axis_displacement_velocity_acceleration_are_never_differentiated(self):
        for axis in "XYZ":
            for prefix in "DVA":
                with self.subTest(channel=prefix + axis), tempfile.TemporaryDirectory() as directory:
                    path, _ = self.fixture(directory, label=prefix + axis, kind=0)
                    with self.assertWarns(RuntimeWarning):
                        normalized = normalize_native_history(path)
                    rows = list(csv.reader(StringIO(path.read_text())))
                    np.testing.assert_array_equal([float(row[2]) for row in rows[1:]], [0, 10, 40])
                    self.assertEqual(normalized["corrected_impulse_columns"], [])

    def test_record_separator_requires_same_metadata_backed_repair(self):
        with tempfile.TemporaryDirectory() as directory:
            path, _ = self.fixture(directory, marker="\x1e")
            raw = path.read_bytes()
            with self.assertRaisesRegex(ValueError, "Unnormalized EOT/RS"):
                read_benchmark_csv(path)
            with self.assertWarnsRegex(RuntimeWarning, "cumulative impulses"):
                provenance = normalize_native_history(path)
            self.assertEqual(provenance["observed_suffix_bytes"], [30])
            self.assertEqual(Path(str(path) + ".raw").read_bytes(), raw)
            data = read_benchmark_csv(path)
            np.testing.assert_allclose(data["Wall 2 FNZ"], [100, 40 / .3, 150], rtol=1e-6)
            np.testing.assert_array_equal(data["Node 9 VZ"], [-100, -50, 100])
            self.assertNotIn(b"\x1e", path.read_bytes())
            self.assertEqual(normalize_native_history(path), provenance)

    def test_unobserved_control_suffix_is_rejected_without_write(self):
        with tempfile.TemporaryDirectory() as directory:
            path, _ = self.fixture(directory, marker="\x1f")
            raw = path.read_bytes()
            with self.assertRaisesRegex(ValueError, "unknown suffix"):
                normalize_native_history(path)
            self.assertEqual(path.read_bytes(), raw)
            self.assertFalse(Path(str(path) + ".raw").exists())

    def test_windows_gyroid_peak_records_match_inertial_force_and_preserve_energy(self):
        # Actual Windows CI Gyroid records 2179..2181; sampled at the force peak.
        # Original CSV SHA256: 45742dabc964ae5e946ecfd5d2a694d63306a2a82ed3d4223c1d6a6cdfcf0748.
        # Native labels had RS after ten bytes; numeric fields below are unaltered.
        rows = [
            ["7.263338e-04", "9.105551e+02", "4.170472e+01", "3.927413e-01", "-2.904316e+01", "1.120201e+00", "-2.815829e+02", "5.370345e+06"],
            ["7.266675e-04", "9.110129e+02", "4.122678e+01", "3.923025e-01", "-2.906385e+01", "1.121994e+00", "-2.797904e+02", "5.371700e+06"],
            ["7.270012e-04", "9.114669e+02", "4.075278e+01", "3.919358e-01", "-2.908430e+01", "1.123789e+00", "-2.779970e+02", "5.372945e+06"],
        ]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "impact_0001.thy.csv"
            with path.open("w", newline="") as stream:
                writer = csv.writer(stream)
                writer.writerow(["time", "INTERNAL ENERGY", "KINETIC ENERGY", "ROTATION ENERGY", "EXTERNAL WORK",
                                 f"Top wall {'FNZ':<10}\x1e ", f"Top platen {'VZ':<10}\x1e ", f"Top platen {'AZ':<10}\x1e "])
                writer.writerows(rows)
            Path(str(path)[:-4] + "_TITLES").write_text(f"{102:10d}\n{'FNZ':<10}\n{0:10d}\n{'VZ':<10}\n{0:10d}\n{'AZ':<10}\n")
            with self.assertWarns(RuntimeWarning):
                result = normalize_native_history(path)
            history = read_benchmark_csv(path)
            # Independent dynamic check: a freely guided 1 kg wall gives F=m*a.
            relative_error = abs(history["Top wall FNZ"][1] - .001 * history["Top platen AZ"][1]) / history["Top wall FNZ"][1]
            self.assertLess(relative_error, .002)
            after = list(csv.reader(StringIO(path.read_text())))
            self.assertEqual([row[:5] + row[6:] for row in after[1:]], [row[:5] + row[6:] for row in rows])
            balance = history["INTERNAL ENERGY"] + history["KINETIC ENERGY"] + history["ROTATION ENERGY"] - history["EXTERNAL WORK"]
            self.assertLess(float(np.max(abs(balance - 981))) / 981, .001)
            self.assertEqual(result["observed_suffix_bytes"], [30])

    def test_missing_mismatched_and_unknown_evidence_are_rejected_without_write(self):
        with tempfile.TemporaryDirectory() as directory:
            path, titles = self.fixture(directory)
            original = path.read_bytes()
            wrong = Path(directory) / "unrelated_TITLES"
            wrong.write_bytes(titles.read_bytes())
            with self.assertRaisesRegex(ValueError, "exact matching"):
                normalize_native_history(path, wrong)
            titles.write_text(f"{102:10d}\n{'FTX':<10}\n{0:10d}\n{'VZ':<10}\n")
            with self.assertRaisesRegex(ValueError, "differs"):
                normalize_native_history(path)
            self.assertEqual(path.read_bytes(), original)
            self.assertFalse(Path(str(path) + ".raw").exists())
        for label, kind in (("FNZ", 6), ("FX", 101), ("UNKNOWN", 0)):
            with tempfile.TemporaryDirectory() as directory:
                path, _ = self.fixture(directory, label=label, kind=kind)
                raw = path.read_bytes()
                with self.assertRaises(ValueError):
                    normalize_native_history(path)
                self.assertEqual(path.read_bytes(), raw)

    def test_printable_junk_and_extra_space_cannot_hide_raw_impulses(self):
        for suffix in (" ", "X"):
            with tempfile.TemporaryDirectory() as directory:
                path, _ = self.fixture(directory, eot=False)
                rows = list(csv.reader(StringIO(path.read_text())))
                rows[0][2] = rows[0][2][:-1] + suffix + " "
                with path.open("w", newline="") as stream:
                    csv.writer(stream).writerows(rows)
                malformed = path.read_bytes()
                with self.assertRaisesRegex(ValueError, "unknown suffix"):
                    normalize_native_history(path)
                self.assertEqual(path.read_bytes(), malformed)
                self.assertFalse(Path(str(path) + ".raw").exists())

    def test_changed_corrected_evidence_is_not_differentiated_again(self):
        with tempfile.TemporaryDirectory() as directory:
            path, _ = self.fixture(directory)
            with self.assertWarns(RuntimeWarning):
                normalize_native_history(path)
            path.write_bytes(path.read_bytes() + b"\n")
            with self.assertRaisesRegex(ValueError, "changed after conversion"):
                normalize_native_history(path)

    def test_impulse_history_repair_matches_elastic_reference_without_fitting(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "elastic_cube_0001.thy.csv"
            t = np.linspace(0, .025, 1001)
            s = np.minimum(t / .02, 1)
            d = .1 * (10*s**3 - 15*s**4 + 6*s**5)
            impulse = 30000 * .1 * .02 * (2.5*s**4 - 3*s**5 + s**6)
            impulse += 3000 * np.maximum(0, t - .02)
            ie = 30000 * d**2 / 2
            with path.open("w", newline="") as stream:
                writer = csv.writer(stream)
                writer.writerow(["time", "INTERNAL ENERGY", "KINETIC ENERGY", "ROTATION ENERGY", "CONTACT ENERGY",
                                 "HOURGLASS ENERGY", "EXTERNAL WORK", f"Top {'FNZ':<10}\x04 ", f"Platen {'DZ':<10}\x04 "])
                writer.writerows(zip(t, ie, np.zeros_like(t), np.zeros_like(t), np.zeros_like(t),
                                     np.zeros_like(t), ie, impulse, -d))
            Path(str(path)[:-4] + "_TITLES").write_text(f"{102:10d}\n{'FNZ':<10}\n{0:10d}\n{'DZ':<10}\n")
            with self.assertRaisesRegex(ValueError, "Unnormalized EOT"):
                read_benchmark_csv(path)
            with self.assertWarns(RuntimeWarning):
                normalize_native_history(path)
            result = analyze_elastic_benchmark(read_benchmark_csv(path))
            self.assertTrue(result["passed"])
            self.assertLess(result["metrics"]["force_relative_error"], .001)


if __name__ == "__main__":
    unittest.main()
