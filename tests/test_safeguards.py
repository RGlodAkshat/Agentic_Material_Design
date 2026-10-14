"""Physical units, loading integral, failed solver runs and install safeguards."""
import argparse
import copy
import hashlib
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

import numpy as np

from local_sim import cli
from local_sim.deck import write_deck
from local_sim.solver import Solver


class DeckTests(unittest.TestCase):
    def inputs(self):
        config = json.loads((cli.ROOT / "params/local_v1.json").read_text())
        mesh = {"size_mm": 50, "shell_wall_thickness_mm": 1.5,
                "target_relative_density": 0.3, "estimated_relative_density": 0.3, "surface_area_mm2": 25000,
                "vertices_mm": [[0, 0, 0], [1, 0, 50], [0, 1, 50]],
                "triangles": [[1, 2, 3]], "quality": {"node_count": 3}}
        return mesh, config

    def test_drop_units_and_freely_moving_mass(self):
        mesh, config = self.inputs()
        with tempfile.TemporaryDirectory() as directory:
            meta = write_deck(directory, mesh, config, "impact")
            text = (Path(directory) / "impact_0000.rad").read_text()
            wall = text.split("/RWALL/PLANE/2\n")[1].splitlines()
            mass, vx, vy, vz = map(float, wall[3].split())
            self.assertAlmostEqual(mass, 0.001)
            self.assertEqual((vx, vy), (0, 0))
            self.assertAlmostEqual(vz, -1400.71410359, places=6)
            self.assertAlmostEqual(meta["initial_energy_j"], 0.981)
            density = float(text.split("/MAT/LAW36/1\n")[1].splitlines()[1])
            self.assertAlmostEqual(density, 1.24e-9)
            self.assertNotIn("/IMPVEL/", text)
            self.assertIn("/TH/TITLE", (Path(directory) / "impact_0001.rad").read_text())

    def test_compression_integral_and_smooth_rest_endpoints(self):
        mesh, config = self.inputs()
        with tempfile.TemporaryDirectory() as directory:
            write_deck(directory, mesh, config, "compression")
            text = (Path(directory) / "compression_0000.rad").read_text()
            section = text.split("/FUNCT/2\n")[1].split("/GRNOD/")[0].splitlines()[1:]
            points = np.array([[float(x) for x in line.split()] for line in section if line.strip()])
            self.assertAlmostEqual(np.trapezoid(points[:, 1], points[:, 0]), -25, places=8)
            self.assertEqual(points[0, 1], 0)
            self.assertEqual(points[-1, 1], 0)
            self.assertTrue(np.all(points[:, 1] <= 0))

    def test_zero_override_nan_and_unsafe_step_are_rejected(self):
        mesh, config = self.inputs()
        with tempfile.TemporaryDirectory() as directory:
            for duration in (0, -1, float("nan"), float("inf")):
                with self.subTest(duration=duration), self.assertRaises(ValueError):
                    write_deck(directory, mesh, config, "impact", duration_s=duration)
            for factor in (0, -0.1, 1, float("nan")):
                invalid = copy.deepcopy(config)
                invalid["time_step_scale"] = factor
                with self.subTest(factor=factor), self.assertRaises(ValueError):
                    write_deck(directory, mesh, invalid, "impact")


class SolverGuardTests(unittest.TestCase):
    def solver(self, directory):
        return Solver(directory, lima_instance="test-vm")

    def test_initial_penetrations_block_engine(self):
        with tempfile.TemporaryDirectory() as directory:
            (Path(directory) / "impact_0000.out").write_text("THERE ARE 87 INITIAL PENETRATIONS")
            solver = self.solver(directory)
            with patch.object(solver, "run_tool", return_value={}) as run:
                with self.assertRaisesRegex(RuntimeError, "Starter"):
                    solver.solve(directory, "impact")
            self.assertEqual(run.call_count, 1)

    def test_killed_engine_cannot_become_result_even_with_normal_banner(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            (path / "impact_0000.out").write_text("0 ERROR(S)")
            (path / "impact_0001.out").write_text("RUN KILLED: ENERGY ERROR LIMIT REACHED\nNORMAL TERMINATION\nUSER BREAK")
            solver = self.solver(directory)
            with patch.object(solver, "run_tool", return_value={}) as run:
                with self.assertRaises(RuntimeError):
                    solver.solve(directory, "impact")
            self.assertEqual(run.call_count, 2)

    def test_wrong_titles_file_does_not_convert_impulses_to_forces(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            (path / "impact_0000.out").write_text("0 ERROR(S)")
            (path / "impact_0001.out").write_text("NORMAL TERMINATION")
            (path / "impact_0001.thy").write_bytes(b"test")
            (path / "unrelated_TITLES").write_text("wrong metadata")
            solver = self.solver(directory)
            with patch.object(solver, "run_tool", return_value={}) as run:
                with self.assertRaisesRegex(RuntimeError, "matching"):
                    solver.solve(directory, "impact")
            self.assertEqual(run.call_count, 2)


class CLIGuardTests(unittest.TestCase):
    def test_completed_output_is_preserved(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            existing = path / "summary.json"
            existing.write_text('{"existing_result":true}')
            args = argparse.Namespace(config=cli.ROOT / "params/local_v1.json", test="impact",
                                      output=path, resolution=None, time_step_scale=None, duration=None)
            with patch.object(cli, "generate_gyroid", return_value={"surface_area_mm2": 25000, "size_mm": 50}), patch.object(cli, "write_deck") as write:
                with self.assertRaisesRegex(RuntimeError, "new output"):
                    cli.prepare(args)
            write.assert_not_called()
            self.assertEqual(existing.read_text(), '{"existing_result":true}')

    def test_bad_checksum_blocks_extraction(self):
        with tempfile.TemporaryDirectory() as directory:
            architecture = "win64" if cli.os.name == "nt" else "linuxa64" if cli.platform.machine() in ("arm64", "aarch64") else "linux64"
            (Path(directory) / f"OpenCourant_{architecture}.zip").write_bytes(b"corrupt package")
            with patch.object(cli.zipfile, "ZipFile") as extract:
                with self.assertRaisesRegex(RuntimeError, "checksum"):
                    cli.setup(directory)
            extract.assert_not_called()

    def test_zip_paths_cannot_escape_destination(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            architecture = "win64" if cli.os.name == "nt" else "linuxa64" if cli.platform.machine() in ("arm64", "aarch64") else "linux64"
            destination = root / "install"
            destination.mkdir()
            archive = destination / f"OpenCourant_{architecture}.zip"
            with zipfile.ZipFile(archive, "w") as stream:
                stream.writestr("../escaped.txt", "outside")
            checksums = {**cli.PACKAGES, architecture: hashlib.sha256(archive.read_bytes()).hexdigest()}
            with patch.object(cli, "PACKAGES", checksums), self.assertRaisesRegex(RuntimeError, "outside"):
                cli.setup(destination)
            self.assertFalse((root / "escaped.txt").exists())


if __name__ == "__main__":
    unittest.main()
