"""Independent checks of physical geometry, topology, and density calibration."""

import json
import unittest

import numpy as np

from local_sim.geometry import PHASE_RADIANS, TOPOLOGY_PHASES, audit_mesh, generate_gyroid, generate_tpms


class GyroidGeometryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.meshes = {resolution: generate_gyroid(samples_per_cell=resolution)
                      for resolution in (8, 12, 16)}

    def test_connected_manifold_and_loading_path_independently(self):
        # Deliberately use adjacency traversal rather than the production scipy
        # connected-components call, and count undirected edges independently.
        for resolution in (8, 12):
            with self.subTest(resolution=resolution):
                mesh = self.meshes[resolution]
                vertices = np.asarray(mesh["vertices_mm"])
                triangles = np.asarray(mesh["triangles"]) - 1
                adjacency = [set() for _ in vertices]
                edge_counts = {}
                for triangle in triangles:
                    for a, b in zip(triangle, np.roll(triangle, -1)):
                        a, b = int(a), int(b)
                        adjacency[a].add(b)
                        adjacency[b].add(a)
                        edge = tuple(sorted((a, b)))
                        edge_counts[edge] = edge_counts.get(edge, 0) + 1
                reached, pending = set(), [0]
                while pending:
                    node = pending.pop()
                    if node not in reached:
                        reached.add(node)
                        pending.extend(adjacency[node] - reached)
                self.assertEqual(len(reached), len(vertices))
                self.assertTrue(all(count in (1, 2) for count in edge_counts.values()))
                for nodes in mesh["boundary_nodes"].values():
                    self.assertTrue(set(node - 1 for node in nodes).issubset(reached))
                for (a, b), count in edge_counts.items():
                    if count == 1:
                        self.assertTrue(np.any((vertices[a] == 0) & (vertices[b] == 0))
                                        or np.any((vertices[a] == 50) & (vertices[b] == 50)))

    def test_actual_gyroid_shape_and_normals(self):
        mesh = self.meshes[8]
        vertices = np.asarray(mesh["vertices_mm"])
        triangles = np.asarray(mesh["triangles"]) - 1
        x, y, z = (vertices * (6 * np.pi / 50) + PHASE_RADIANS).T
        field = np.sin(x) * np.cos(y) + np.sin(y) * np.cos(z) + np.sin(z) * np.cos(x)
        self.assertLess(np.max(np.abs(field)), 1e-10)
        points = vertices[triangles]
        normals = np.cross(points[:, 1] - points[:, 0], points[:, 2] - points[:, 0])
        centres = points.mean(axis=1)
        eps = 1e-5
        shifted = centres + eps * normals / np.linalg.norm(normals, axis=1)[:, None]
        def implicit(coordinates):
            x, y, z = (coordinates * (6 * np.pi / 50) + PHASE_RADIANS).T
            return np.sin(x) * np.cos(y) + np.sin(y) * np.cos(z) + np.sin(z) * np.cos(x)
        self.assertTrue(np.all(implicit(shifted) > implicit(centres)))
        self.assertGreater(mesh["quality"]["minimum_triangle_quality"], 0.25)

    def test_density_area_and_face_labels(self):
        mesh = self.meshes[8]
        vertices = np.asarray(mesh["vertices_mm"])
        triangles = np.asarray(mesh["triangles"]) - 1
        points = vertices[triangles]
        area = np.linalg.norm(np.cross(points[:, 1] - points[:, 0],
                                       points[:, 2] - points[:, 0]), axis=1).sum() / 2
        self.assertAlmostEqual(area * mesh["shell_wall_thickness_mm"] / 50**3, 0.3)
        np.testing.assert_array_equal(vertices.min(axis=0), [0, 0, 0])
        np.testing.assert_array_equal(vertices.max(axis=0), [50, 50, 50])
        for axis, letter in enumerate("xyz"):
            for side, coordinate in (("min", 0), ("max", 50)):
                nodes = np.asarray(mesh["boundary_nodes"][letter + side]) - 1
                self.assertTrue(np.all(vertices[nodes, axis] == coordinate))
        lower, upper = mesh["conservative_contact_envelope_z_mm"]
        self.assertLess(lower, 0)
        self.assertGreater(upper, 50)

    def test_geometric_resolution_convergence(self):
        areas = np.array([self.meshes[n]["surface_area_mm2"] for n in (8, 12, 16)])
        self.assertLess(abs(areas[1] - areas[2]), abs(areas[0] - areas[1]))
        self.assertLess(abs(areas[1] / areas[2] - 1), 0.01)
        # This proves geometric area convergence only, not response convergence.

    def test_deterministic_json_and_scale(self):
        self.assertEqual(generate_gyroid(), self.meshes[8])
        self.assertEqual(json.loads(json.dumps(self.meshes[8])), self.meshes[8])
        smaller = generate_gyroid(size_mm=25)
        self.assertAlmostEqual(smaller["surface_area_mm2"], self.meshes[8]["surface_area_mm2"] / 4)
        self.assertAlmostEqual(smaller["shell_wall_thickness_mm"],
                               self.meshes[8]["shell_wall_thickness_mm"] / 2)

    def test_invalid_sampling_and_disconnected_or_degenerate_mesh_fail(self):
        with self.assertRaisesRegex(ValueError, "aliases"):
            generate_gyroid(samples_per_cell=2)
        vertices = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0],
                             [0, 0, 1], [1, 0, 1], [0, 1, 1]], dtype=float)
        with self.assertRaisesRegex(ValueError, "disconnected"):
            audit_mesh(vertices, np.array([[0, 1, 2], [3, 4, 5]]), 1, 0.1)
        with self.assertRaisesRegex(ValueError, "quality"):
            audit_mesh(np.array([[0, 0, 0], [1, 0, 0], [0.5, 0, 0]]),
                       np.array([[0, 1, 2]]), 1, 0.1)


class ParameterizedTPMSGeometryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.meshes = {(family, resolution): generate_tpms(family, samples_per_cell=resolution)
                      for family in ("gyroid", "diamond", "primitive") for resolution in (6, 8)}

    @staticmethod
    def independent_field(coordinates, family):
        x, y, z = coordinates.T
        if family == "gyroid":
            return np.sin(x) * np.cos(y) + np.sin(y) * np.cos(z) + np.sin(z) * np.cos(x)
        if family == "diamond":
            # A trigonometric identity independent of the generator's four-term expression.
            return np.sin(x) * np.cos(y - z) + np.cos(x) * np.sin(y + z)
        return np.cos(x) + np.cos(y) + np.cos(z)

    def test_each_family_twice_with_independent_surface_connectivity_checks(self):
        for (family, resolution), mesh in self.meshes.items():
            with self.subTest(family=family, resolution=resolution):
                v, triangles = np.asarray(mesh["vertices_mm"]), np.asarray(mesh["triangles"]) - 1
                coordinates = v * (6 * np.pi / 50) + mesh["phase_radians"]
                self.assertLess(np.max(np.abs(self.independent_field(coordinates, family))), 1e-10)
                adjacency = [set() for _ in v]
                edge_counts = {}
                for face in triangles:
                    for a, b in zip(face, np.roll(face, -1)):
                        adjacency[a].add(int(b))
                        adjacency[b].add(int(a))
                        edge = tuple(sorted((int(a), int(b))))
                        edge_counts[edge] = edge_counts.get(edge, 0) + 1
                seen, pending = set(), [0]
                while pending:
                    node = pending.pop()
                    if node not in seen:
                        seen.add(node)
                        pending.extend(adjacency[node] - seen)
                self.assertEqual(len(seen), len(v))
                self.assertTrue(all(count in (1, 2) for count in edge_counts.values()))
                points = v[triangles]
                cross = np.cross(points[:, 1] - points[:, 0], points[:, 2] - points[:, 0])
                centre = points.mean(axis=1)
                shifted = centre + cross / np.linalg.norm(cross, axis=1)[:, None] * 1e-5
                phase = mesh["phase_radians"]
                self.assertTrue(np.all(self.independent_field(shifted * (6 * np.pi / 50) + phase, family)
                                       > self.independent_field(centre * (6 * np.pi / 50) + phase, family)))

    def test_rectangular_cell_counts_and_physical_scaling(self):
        for family in TOPOLOGY_PHASES:
            with self.subTest(family=family):
                mesh = generate_tpms(family, dimensions_mm=[20, 30, 40], cells_per_axis=[1, 2, 3],
                                     samples_per_cell=6)
                self.assertNotIn("size_mm", mesh)
                self.assertEqual(mesh["cells_vector"], [1, 2, 3])
                np.testing.assert_allclose(mesh["spacing_mm"], [20 / 6, 30 / 12, 40 / 18])
                self.assertEqual(mesh["quality"]["bounds_mm"], [[0, 0, 0], [20, 30, 40]])
                v = np.asarray(mesh["vertices_mm"])
                field = self.independent_field(v * (2 * np.pi * np.array([1, 2, 3]) / [20, 30, 40])
                                               + mesh["phase_radians"], family)
                self.assertLess(np.max(np.abs(field)), 1e-10)
                self.assertAlmostEqual(mesh["surface_area_mm2"] * mesh["shell_wall_thickness_mm"]
                                       / (20 * 30 * 40), 0.3)
                doubled = generate_tpms(family, dimensions_mm=[40, 60, 80], cells_per_axis=[1, 2, 3],
                                        samples_per_cell=6)
                self.assertAlmostEqual(doubled["surface_area_mm2"], mesh["surface_area_mm2"] * 4)
                self.assertAlmostEqual(doubled["shell_wall_thickness_mm"], mesh["shell_wall_thickness_mm"] * 2)
                for axis, letter in enumerate("xyz"):
                    for side, coordinate in (("min", 0), ("max", mesh["dimensions_mm"][axis])):
                        nodes = np.asarray(mesh["boundary_nodes"][letter + side]) - 1
                        self.assertTrue(np.all(v[nodes, axis] == coordinate))

    def test_legacy_mesh_arrays_and_json_contract_are_preserved(self):
        legacy = generate_gyroid()
        generic = self.meshes[("gyroid", 8)]
        for key in ("vertices_mm", "triangles", "quality", "boundary_nodes", "phase_radians",
                    "surface_area_mm2", "shell_wall_thickness_mm"):
            self.assertEqual(generic[key], legacy[key])
        self.assertEqual(legacy["cells_per_axis"], 3)
        self.assertNotIn("dimensions_mm", legacy)
        self.assertEqual(json.loads(json.dumps(generic)), generic)

    def test_invalid_inputs_and_floating_fragments_are_rejected(self):
        for kwargs in ({"topology": "unknown"}, {"dimensions_mm": [0, 20, 30]},
                       {"dimensions_mm": [20, float("inf"), 30]},
                       {"cells_per_axis": [1, 1.5, 2]}, {"cells_per_axis": [True, 2, 3]},
                       {"samples_per_cell": 2}, {"phase_radians": [0, 1]},
                       {"phase_radians": [0, 1, float("nan")]}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                generate_tpms(**kwargs)
        with self.assertRaisesRegex(ValueError, "disconnected pieces; no pieces were removed"):
            generate_tpms("gyroid", phase_radians=[0.27, 0.43, 0.61])
        changed = generate_tpms("primitive", samples_per_cell=6, phase_radians=[0.37, 0.71, 1.23])
        self.assertEqual(changed["phase_radians"], [0.37, 0.71, 1.23])
        self.assertNotEqual(changed["vertices_mm"], self.meshes[("primitive", 6)]["vertices_mm"])


if __name__ == "__main__":
    unittest.main()
