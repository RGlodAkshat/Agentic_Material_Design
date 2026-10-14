"""Unit conversion, force signs, solver identity ordering and actual stress fields."""

import csv
import tempfile
import unittest
from pathlib import Path

import numpy as np

from local_sim.extract import extract_outputs, read_native_vtk


class ExtractTests(unittest.TestCase):
    def test_uncorrected_windows_eot_cannot_be_labelled_as_force(self):
        with tempfile.TemporaryDirectory() as directory:
            csvpath, vtkpath, mesh, meta = self.fixtures(directory)
            with csvpath.open(newline="") as stream:
                records = list(csv.reader(stream))
            records[0] = [label + "\x04 " for label in records[0]]
            with csvpath.open("w", newline="") as stream:
                csv.writer(stream).writerows(records)
            with self.assertRaisesRegex(ValueError, "impulses"):
                extract_outputs(csvpath, [vtkpath], mesh, meta)
            records[0] = [label.replace("\x04", "\x1e") for label in records[0]]
            with csvpath.open("w", newline="") as stream:
                csv.writer(stream).writerows(records)
            with self.assertRaisesRegex(ValueError, "impulses"):
                extract_outputs(csvpath, [vtkpath], mesh, meta)

    def fixtures(self, directory):
        mesh = {"vertices_mm": [[0, 0, 0], [1, 0, 0], [0, 1, 0], [1, 1, 0]],
                "triangles": [[1, 2, 3], [2, 4, 3]], "index_base": 1}
        csvpath = Path(directory) / "test.csv"
        data = {"time": [0, .1], "INTERNAL ENERGY": [0, 1000], "KINETIC ENERGY": [500, 250],
                "ROTATION ENERGY": [0, 100], "SPRING ENERGY": [0, 50], "CONTACT ENERGY": [300, 400],
                "HOURGLASS ENERGY": [0, 20], "EXTERNAL WORK": [0, -100], "PLASTIC WORK": [0, 250],
                "MASS": [.001002, .001002], "Gyroid PLA MASS": [.000002, .000002],
                "Gyroid PLA HE": [0, 90], "Gyroid PLA KE": [0, 15], "Self contact CE_FRIC": [0, 30],
                "Platens 1 Fixed bottom plane FNZ": [-1, -9], "Platens 2 Guided top plane FNZ": [0, 5],
                "Top platen node 5 DZ": [0, -2], "Top platen node 5 VZ": [-1000, 200]}
        with csvpath.open("w", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow([" " + k + "  " for k in data])
            writer.writerows(zip(*data.values()))
        # NODE_ID reordered, plus a dummy drawing node. ELEMENT_ID reordered,
        # with native converter's duplicated-fourth-index triangular cells.
        vtkpath = Path(directory) / "test.vtk"
        vtkpath.write_text("""# vtk DataFile Version 3.0
fixture
ASCII
DATASET UNSTRUCTURED_GRID
FIELD FieldData 2
TIME 1 1 double
0.05
CYCLE 1 1 int
0
POINTS 5 float
0 1 -0.1
0 0 -0.1
1 1 -0.1
1 0 -0.1
0 0 0
CELLS 3 15
4 3 2 0 0
4 1 3 0 0
4 4 4 4 4
CELL_TYPES 3
5 5 9
POINT_DATA 5
SCALARS NODE_ID int 1
LOOKUP_TABLE default
3 1 4 2 0
VECTORS Displacement float
0 0 -0.1
0 0 -0.1
0 0 -0.1
0 0 -0.1
0 0 0
CELL_DATA 3
SCALARS ELEMENT_ID int 1
LOOKUP_TABLE default
2 1 0
SCALARS PART_ID int 1
LOOKUP_TABLE default
1 1 0
SCALARS 2DELEM_Von_Mises_Upper float 1
LOOKUP_TABLE default
5 20 0
SCALARS 2DELEM_Von_Mises_Lower float 1
LOOKUP_TABLE default
10 10 0
""")
        meta = {"initial_gap_mm": .5, "duration_s": .1, "test_type": "impact", "impactor_mass_kg": 1,
                "material": {"plastic_curve": [[0, 52], [.02, 55]]}}
        return csvpath, vtkpath, mesh, meta

    def test_energy_mass_units_and_signed_force_are_preserved(self):
        with tempfile.TemporaryDirectory() as directory:
            csvpath, vtkpath, mesh, meta = self.fixtures(directory)
            history, frames, updated = extract_outputs(csvpath, [vtkpath], mesh, meta)
        np.testing.assert_array_equal(history["contact_force_n"], [0, 5])
        np.testing.assert_array_equal(history["bottom_reaction_force_n"], [1, 9])
        np.testing.assert_array_equal(history["platen_displacement_mm"], [-.5, 1.5])
        np.testing.assert_array_equal(history["platen_velocity_mm_s"], [1000, -200])
        np.testing.assert_allclose(history["accounted_balance_energy_j"], [.8, 1.82])
        np.testing.assert_allclose(history["external_work_j"], [0, -.1])
        np.testing.assert_allclose(history["elastic_energy_j"], [0, .75])
        np.testing.assert_allclose(history["impactor_kinetic_energy_j"], [.5, .02])
        np.testing.assert_allclose(history["global_mass_kg"], [1.002, 1.002])
        np.testing.assert_allclose(history["part_kinetic_energy_j"], [0, .015])
        self.assertAlmostEqual(updated["solver_specimen_mass_kg"], .002)
        self.assertAlmostEqual(updated["global_part_hourglass_discrepancy_j"], .07)
        self.assertIn("Derived", updated["energy_component_provenance"]["elastic_energy_j"])
        self.assertIn("platen friction excluded", updated["energy_component_provenance"]["friction_energy_j"])

    def test_actual_points_reordered_and_stress_explicitly_projected(self):
        with tempfile.TemporaryDirectory() as directory:
            csvpath, vtkpath, mesh, meta = self.fixtures(directory)
            history, frames, updated = extract_outputs(csvpath, [vtkpath], mesh, meta)
        np.testing.assert_allclose(frames["displacement_mm"][0], [[0, 0, -.1]] * 4)
        np.testing.assert_array_equal(frames["cell_von_mises_mpa"][0], [20, 10])
        np.testing.assert_array_equal(frames["nodal_stress_mpa"][0], [20, 15, 15, 10])
        self.assertEqual(frames["time_s"], [.05])
        self.assertIn("averaged", frames["nodal_stress_label"])

    def test_missing_fields_stay_missing_and_no_frames_are_synthesized(self):
        with tempfile.TemporaryDirectory() as directory:
            csvpath, _, mesh, meta = self.fixtures(directory)
            del meta["material"]["plastic_curve"]
            history, frames, updated = extract_outputs(csvpath, [], mesh, meta)
        self.assertIsNone(frames)
        self.assertNotIn("elastic_energy_j", history)
        self.assertNotIn("global_contact_damping_energy_j", history)

    def test_scalar_stress_cannot_claim_upper_lower_surface_output(self):
        with tempfile.TemporaryDirectory() as directory:
            csvpath, vtkpath, mesh, meta = self.fixtures(directory)
            text = vtkpath.read_text().replace("2DELEM_Von_Mises_Upper", "2DELEM_Von_Mises")
            text = text.replace("SCALARS 2DELEM_Von_Mises_Lower float 1\nLOOKUP_TABLE default\n10 10 0\n", "")
            vtkpath.write_text(text)
            _, frames, _ = extract_outputs(csvpath, [vtkpath], mesh, meta)
        self.assertIn("exported scalar", frames["nodal_stress_label"])
        self.assertIn("upper/lower stress unavailable", frames["nodal_stress_label"])

    def test_x_y_load_components_and_custom_part_title(self):
        for axis in "xy":
            with self.subTest(axis=axis), tempfile.TemporaryDirectory() as directory:
                csvpath, _, mesh, meta = self.fixtures(directory)
                with csvpath.open(newline="") as stream:
                    rows = list(csv.reader(stream))
                rows[0] = [h.replace("FNZ", "FN" + axis.upper()).replace(" DZ", " D" + axis.upper()).replace(" VZ", " V" + axis.upper()).replace("Gyroid PLA", "Diamond steel") for h in rows[0]]
                with csvpath.open("w", newline="") as stream:
                    csv.writer(stream).writerows(rows)
                meta.update(loading_axis=axis, part_history_name="Diamond steel")
                history, _, updated = extract_outputs(csvpath, [], mesh, meta)
                np.testing.assert_array_equal(history["contact_force_n"], [0, 5])
                np.testing.assert_array_equal(history["platen_displacement_mm"], [-.5, 1.5])
                np.testing.assert_array_equal(history["platen_velocity_mm_s"], [1000, -200])
                np.testing.assert_allclose(history["part_mass_kg"], [.002, .002])
                self.assertEqual(updated["output_provenance"]["loading_axis"], axis)
                self.assertEqual(updated["output_provenance"]["part_history_name"], "Diamond steel")

    def test_explicit_linear_elastic_model_uses_ie_without_inventing_plastic_split(self):
        with tempfile.TemporaryDirectory() as directory:
            csvpath, _, mesh, meta = self.fixtures(directory)
            with csvpath.open(newline="") as stream:
                rows = list(csv.reader(stream))
            column = next(i for i, name in enumerate(rows[0]) if name.strip() == "PLASTIC WORK")
            for row in rows[1:]:
                row[column] = "0"
            with csvpath.open("w", newline="") as stream:
                csv.writer(stream).writerows(rows)
            meta["material"] = {"model": "linear_elastic", "name": "Example elastic material"}
            history, _, updated = extract_outputs(csvpath, [], mesh, meta)
        np.testing.assert_allclose(history["elastic_energy_j"], history["internal_energy_j"])
        self.assertIn("sole linear-elastic", updated["energy_component_provenance"]["elastic_energy_j"])

    def test_unknown_node_identity_and_wrong_connectivity_are_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            csvpath, vtkpath, mesh, meta = self.fixtures(directory)
            vtkpath.write_text(vtkpath.read_text().replace("3 1 4 2 0", "3 1 4 1 0"))
            with self.assertRaisesRegex(ValueError, "Duplicate required node"):
                extract_outputs(csvpath, [vtkpath], mesh, meta)
            _, vtkpath, _, _ = self.fixtures(directory)
            vtkpath.write_text(vtkpath.read_text().replace("4 1 3 0 0", "4 1 2 0 0"))
            with self.assertRaisesRegex(ValueError, "connectivity differs"):
                extract_outputs(csvpath, [vtkpath], mesh, meta)

    def test_deformed_points_crosscheck_and_time_identity(self):
        with tempfile.TemporaryDirectory() as directory:
            csvpath, vtkpath, mesh, meta = self.fixtures(directory)
            vtkpath.write_text(vtkpath.read_text().replace("0 1 -0.1", "0 1 -1.1"))
            with self.assertRaisesRegex(ValueError, "disagree"):
                extract_outputs(csvpath, [vtkpath], mesh, meta)
            _, vtkpath, _, _ = self.fixtures(directory)
            with self.assertRaisesRegex(ValueError, "duplicated"):
                extract_outputs(csvpath, [vtkpath, vtkpath], mesh, meta)
            vtkpath.write_text(vtkpath.read_text().replace("ASCII", "BINARY"))
            with self.assertRaisesRegex(ValueError, "legacy ASCII"):
                read_native_vtk(vtkpath)

    def test_rigid_plane_uses_actual_exported_points_and_ignores_marker(self):
        with tempfile.TemporaryDirectory() as directory:
            csvpath, vtkpath, mesh, meta = self.fixtures(directory)
            text = vtkpath.read_text().replace("POINTS 5 float", "POINTS 9 float")
            text = text.replace("0 0 0\nCELLS", "0 0 0\n-1 -1 2\n2 -1 2\n2 2 2\n-1 2 2\nCELLS")
            text = text.replace("CELLS 3 15", "CELLS 4 20").replace("4 4 4 4 4\nCELL_TYPES 3\n5 5 9", "4 4 4 4 4\n4 5 6 7 8\nCELL_TYPES 4\n5 5 9 9")
            text = text.replace("POINT_DATA 5", "POINT_DATA 9").replace("3 1 4 2 0", "3 1 4 2 0 0 0 0 0")
            text = text.replace("0 0 0\nCELL_DATA 3", "0 0 0\n0 0 0\n0 0 0\n0 0 0\n0 0 0\nCELL_DATA 4")
            text = text.replace("2 1 0\nSCALARS", "2 1 0 0\nSCALARS").replace("1 1 0\nSCALARS", "1 1 0 2\nSCALARS")
            text = text.replace("5 20 0", "5 20 0 0").replace("10 10 0", "10 10 0 0")
            vtkpath.write_text(text)
            _, frames, updated = extract_outputs(csvpath, [vtkpath], mesh, meta)
        self.assertEqual(frames["fixture_vertices_mm"], [[[-1, -1, 2], [2, -1, 2], [2, 2, 2], [-1, 2, 2]]])
        self.assertEqual(frames["fixture_triangles"], [[0, 1, 2], [0, 2, 3]])
        self.assertEqual(frames["fixture_part_ids"], [2, 2])
        self.assertIn("actual", updated["output_provenance"]["animation"].lower())


if __name__ == "__main__":
    unittest.main()
