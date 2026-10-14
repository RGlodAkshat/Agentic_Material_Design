"""Independent checks of physical geometry, topology, and density calibration."""

import json
import unittest

import numpy as np

from local_sim.geometry import PHASE_RADIANS, audit_mesh, generate_gyroid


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


if __name__ == "__main__":
    unittest.main()
