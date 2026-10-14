"""Input physics, mesh independence and backend state/provenance contracts."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

import numpy as np

from local_sim import get_capabilities, get_run_result, get_run_status, prepare_case, resolve_case, run_prepared
from local_sim.config import DEFAULT_CASE
from local_sim.deck import write_deck
from local_sim.geometry import generate_tpms
from local_sim.materials import resolve_material


class ParameterTests(unittest.TestCase):
    def test_resolution_does_not_change_fixed_thickness_or_input(self):
        request = deepcopy(DEFAULT_CASE)
        original = deepcopy(request)
        request["specimen"].pop("samples_per_cell")
        request["specimen"]["mesh_size_mm"] = 2
        resolved = resolve_case(request)
        self.assertEqual(resolved["specimen"]["samples_per_cell"], 9)
        spacing = np.array(resolved["specimen"]["dimensions_mm"]) / np.array(resolved["specimen"]["cells_per_axis"]) / 9
        self.assertTrue(np.all(spacing <= 2))
        self.assertEqual(resolved["specimen"]["shell_wall_thickness_mm"], original["specimen"]["shell_wall_thickness_mm"])
        self.assertNotIn("sampling_grid_points", request["specimen"])

    def test_axis_displacement_velocity_energy_and_hold(self):
        request = {"schema_version": 2, "loading_axis": "x", "specimen": {"dimensions_mm": [20, 30, 40]},
                   "impact": {"initial_velocity_mm_s": 200, "impactor_mass_kg": .5},
                   "compression": {"terminal_strain": .1, "duration_s": .02, "hold_duration_s": .005}}
        case = resolve_case(request)
        self.assertEqual(case["compression"]["displacement_mm"], 2)
        self.assertAlmostEqual(case["compression"]["duration_s"], .025)
        self.assertEqual(case["impact"]["velocity_source"], "specified_velocity")
        self.assertNotIn("drop_height_mm", case["impact"])
        partial = resolve_case({"schema_version": 2, "compression": {"duration_s": .04}})
        self.assertEqual(partial["compression"]["hold_duration_s"], .01)
        legacy = resolve_case(json.loads((Path(__file__).resolve().parents[1] / "params/local_v1.json").read_text()))
        self.assertEqual(legacy["compression"]["hold_duration_s"], 0)
        self.assertNotIn("relative_density", legacy["specimen"])

    def test_bad_combinations_and_nonphysical_inputs_fail_before_meshing(self):
        bad = [
            {"unexpected": 1}, {"schema_version": 3}, {"loading_axis": "a"},
            {"specimen": {"dimensions_mm": [20, 30]}}, {"specimen": {"cells_per_axis": [1, 2, True]}},
            {"specimen": {"samples_per_cell": 5}}, {"specimen": {"samples_per_cell": 5000}},
            {"specimen": {"samples_per_cell": 8, "mesh_size_mm": 2}},
            {"specimen": {"relative_density": .2, "shell_wall_thickness_mm": .5}},
            {"impact": {"drop_height_mm": 10, "initial_velocity_mm_s": 100}},
            {"impact": {"drop_height_mm": 1, "initial_gap_mm": 10, "duration_s": .001}},
            {"impact": {"impactor_mass_kg": float("nan")}},
            {"compression": {"terminal_strain": .1, "displacement_mm": 1}},
            {"compression": {"terminal_strain": .99}}, {"numerics": {"shell_damping": -1}},
            {"time_step_scale": 1}, {"history_intervals": True}, {"animation_intervals": 0},
            {"contact": {}, "friction_coefficient": .2}, {"contact": {"self_contact": 1}},
        ]
        for changes in bad:
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                resolve_case({"schema_version": 2, **changes})

    def test_material_selection_custom_curve_and_no_false_calibration(self):
        for material in get_capabilities()["materials"]:
            self.assertFalse(material["experimental_validation"])
        elastic = resolve_material({"id": "aluminium_elastic_reference"})
        self.assertEqual(elastic["model"], "linear_elastic")
        self.assertNotIn("plastic_curve", elastic)
        with self.assertRaises(ValueError):
            resolve_material({"id": "steel_elastic_reference", "youngs_modulus_mpa": 1})
        material = {"id": "custom", "density_kg_m3": 1100, "youngs_modulus_mpa": 2200,
                    "poissons_ratio": .3, "plastic_curve": [[0, 30], [.1, 35]]}
        self.assertEqual(resolve_material(material)["model"], "elastoplastic")
        for changes in ({"poissons_ratio": .5}, {"plastic_curve": [[0, 30], [0, 35]]},
                        {"plastic_curve": [[0, 30], [.1, 20]]}, {"model": "linear_elastic"}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                resolve_material({**material, **changes})

    def test_export_axis_normals_guides_mass_and_contact_controls(self):
        mesh = generate_tpms(dimensions_mm=[20, 30, 40], cells_per_axis=[1, 2, 3], samples_per_cell=6)
        for index, axis in enumerate("xyz"):
            with self.subTest(axis=axis), tempfile.TemporaryDirectory() as directory:
                case = resolve_case({"schema_version": 2, "loading_axis": axis,
                                     "material": {"id": "aluminium_elastic_reference"},
                                     "impact": {"initial_velocity_mm_s": 200, "impactor_mass_kg": .5},
                                     "contact": {"self_contact": False, "platen_friction": .1},
                                     "numerics": {"shell_damping": .0002}})
                meta = write_deck(directory, mesh, case, "impact")
                text = (Path(directory) / "impact_0000.rad").read_text()
                bottom = text.split("/RWALL/PLANE/1\n")[1].splitlines()
                vector = np.array(list(map(float, bottom[4].split()))) - np.array(list(map(float, bottom[3].split())))
                np.testing.assert_array_equal(vector, np.eye(3)[index])
                wall = text.split("/RWALL/PLANE/2\n")[1].splitlines()
                mass, *velocity = map(float, wall[3].split())
                self.assertAlmostEqual(mass, .0005)
                np.testing.assert_array_equal(velocity, -200*np.eye(3)[index])
                self.assertIn(f"   {['011', '101', '110'][index]} 111", text)
                self.assertIn(f"FN{axis.upper()}", text)
                self.assertIn("/MAT/LAW1/1", text)
                self.assertNotIn("/INTER/TYPE25", text)
                self.assertNotIn("/TH/INTER", text)
                self.assertAlmostEqual(meta["initial_energy_j"], .01)
                self.assertEqual(meta["specimen_height_mm"], [20, 30, 40][index])
                self.assertEqual(meta["specimen_area_mm2"], 24000/[20, 30, 40][index])

    def test_compression_integral_has_exact_displacement_and_rest_hold(self):
        mesh = generate_tpms(dimensions_mm=20, cells_per_axis=1, samples_per_cell=6)
        case = resolve_case({"schema_version": 2, "test_type": "compression", "loading_axis": "x",
                             "compression": {"displacement_mm": 1.2, "duration_s": .02, "hold_duration_s": .01}})
        with tempfile.TemporaryDirectory() as directory:
            meta = write_deck(directory, mesh, case, "compression")
            text = (Path(directory) / "compression_0000.rad").read_text()
            rows = text.split("/FUNCT/2\n")[1].split("/GRNOD/")[0].splitlines()[1:]
            values = np.array([[float(v) for v in row.split()] for row in rows])
            self.assertAlmostEqual(np.trapezoid(values[:, 1], values[:, 0]), -1.2, places=10)
            self.assertEqual(values[200, 0], .02)
            self.assertEqual(values[200, 1], 0)
            self.assertEqual(values[-1, 1], 0)
            self.assertAlmostEqual(meta["duration_s"], .03)


class BackendTests(unittest.TestCase):
    def request(self):
        return {"schema_version": 2, "specimen": {"dimensions_mm": [20, 20, 20], "cells_per_axis": [1, 1, 1],
                                                "samples_per_cell": 6, "shell_wall_thickness_mm": .3}}

    def test_preparation_provenance_state_and_replay_input(self):
        events = []
        with tempfile.TemporaryDirectory() as root:
            directory = prepare_case(self.request(), Path(root)/"job", progress=events.append)
            self.assertEqual([e["status"] for e in events], ["preparing", "prepared"])
            meta = json.loads((directory/"metadata.json").read_text())
            for name in ("case", "mesh", "request"):
                self.assertEqual(meta[name+"_sha256"], hashlib.sha256((directory/(name+".json")).read_bytes()).hexdigest())
            self.assertEqual(json.loads((directory/"request.json").read_text())["specimen"], self.request()["specimen"])
            self.assertNotIn("summary", get_run_result(directory))
            with self.assertRaisesRegex(RuntimeError, "new output"):
                prepare_case(self.request(), directory)

    def test_failed_solve_is_visible_cannot_be_retried_or_become_result(self):
        solver = Mock()
        solver.solve.side_effect = RuntimeError("bad solver termination")
        with tempfile.TemporaryDirectory() as root:
            directory = prepare_case(self.request(), Path(root)/"job")
            with self.assertRaisesRegex(RuntimeError, "bad solver"):
                run_prepared(directory, solver)
            self.assertEqual(get_run_status(directory)["status"], "failed")
            self.assertNotIn("summary", get_run_result(directory))
            with self.assertRaisesRegex(RuntimeError, "Only a prepared"):
                run_prepared(directory, solver)
            self.assertEqual(solver.solve.call_count, 1)

    def test_mutated_physical_inputs_block_solver(self):
        with tempfile.TemporaryDirectory() as root:
            directory = prepare_case(self.request(), Path(root)/"job")
            (directory/"case.json").write_text('{}')
            solver = Mock()
            with self.assertRaisesRegex(RuntimeError, "changed before solving"):
                run_prepared(directory, solver)
            solver.solve.assert_not_called()
            self.assertEqual(get_run_status(directory)["status"], "failed")

    def test_completed_execution_preserves_failed_physics_status(self):
        with tempfile.TemporaryDirectory() as root:
            directory = prepare_case(self.request(), Path(root)/"job")
            solver = Mock()
            solver.solve.return_value = ("native.csv", [], {"solver_completed": True})
            analysis = {"numerical_status": "checks_failed", "metrics": {"peak_force_n": 1}, "traces": {"big": [1]*100}}
            def process(*args):
                (directory/"summary.json").write_text(json.dumps(analysis))
                return analysis
            with patch("local_sim.cli.process", side_effect=process):
                result = run_prepared(directory, solver)
            self.assertEqual(result["state"]["status"], "completed")
            self.assertEqual(result["state"]["numerical_status"], "checks_failed")
            self.assertFalse(result["state"]["experimental_validation"])
            self.assertNotIn("traces", result["summary"])


if __name__ == "__main__":
    unittest.main()
