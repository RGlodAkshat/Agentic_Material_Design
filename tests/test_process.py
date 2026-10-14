"""Periodic output must neither invalidate completion nor hide an early stop."""
import json
import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

from local_sim.cli import process


class ProcessCompletionTests(unittest.TestCase):
    def test_changed_case_is_rejected_before_conversion_or_reporting(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            (path / "mesh.json").write_text('{}')
            case = path / "case.json"
            case.write_text('{"history_intervals":6000}')
            expected = hashlib.sha256(case.read_bytes()).hexdigest()
            (path / "metadata.json").write_text(json.dumps({"test_type": "impact", "case_sha256": expected}))
            case.write_text('{"history_intervals":6001}')
            with patch("local_sim.conversion.normalize_native_history") as convert:
                with self.assertRaisesRegex(RuntimeError, "changed after preparation"):
                    process(path, path / "fake.thy.csv", [], {"solver_completed": True})
            convert.assert_not_called()
            self.assertFalse((path / "summary.json").exists())

    def test_completion_requires_termination_and_the_last_output_interval(self):
        for final_time, terminated, expected in ((.0019997, True, True),
                                                 (.0015, True, False),
                                                 (.0019997, False, False)):
            with self.subTest(final_time=final_time, terminated=terminated), tempfile.TemporaryDirectory() as directory:
                path = Path(directory)
                mesh = {"vertices_mm": [], "triangles": []}
                metadata = {"test_type": "impact", "duration_s": .002, "initial_energy_j": 1}
                for name, data in (("mesh", mesh), ("metadata", metadata), ("case", {"history_intervals": 6000})):
                    (path / f"{name}.json").write_text(json.dumps(data))
                (path / "status.json").write_text(json.dumps({"status": "completed", "numerical_status": "old_status"}))
                history = {key: np.asarray(values) for key, values in {
                    "time_s": [0, final_time], "contact_force_n": [0, 0],
                    "platen_displacement_mm": [-.5, -1], "kinetic_energy_j": [1, .9],
                    "internal_energy_j": [0, .1], "external_work_j": [0, 0]}.items()}

                def extracted(csv, frames, mesh, updated):
                    return history, [], updated

                with patch("local_sim.conversion.normalize_native_history", return_value={"status": "test"}), \
                     patch("local_sim.cli.extract_outputs", side_effect=extracted), \
                     patch("local_sim.cli.write_report"), patch("builtins.print"):
                    process(path, path / "fake.thy.csv", [], {"solver_completed": terminated})
                recorded = json.loads((path / "metadata.json").read_text())
                self.assertEqual(recorded["solver_completed"], expected)
                self.assertEqual(recorded["recorded_final_time_s"], final_time)
                summary = json.loads((path / "summary.json").read_text())
                state = json.loads((path / "status.json").read_text())
                self.assertEqual(state["numerical_status"], summary["numerical_status"])
                self.assertEqual(state["artifacts"]["history"], "history.csv")


if __name__ == "__main__":
    unittest.main()
