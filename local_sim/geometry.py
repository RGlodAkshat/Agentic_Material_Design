"""Deterministic, validated TPMS shell midsurfaces (length unit: mm).

Triangles and boundary node IDs use one-based indexing in the public JSON API.
Shell density is the thin-sheet approximation A*t/V, not a measured print mass.
The existing low-resolution Abaqus generator is intentionally left untouched.
"""

from __future__ import annotations

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from skimage.measure import marching_cubes


PHASE_RADIANS = np.array([0.2, 0.4, 1.0])
# Primitive uses a different cut of its periodic surface because the Gyroid
# phase fails the conservative projection gate at six samples per cell.
TOPOLOGY_PHASES = {"gyroid": [0.2, 0.4, 1.0], "diamond": [0.2, 0.4, 1.0],
                   "primitive": [0.2, 0.4, 0.8]}


def _field_gradient(vertices, wave_number):
    x, y, z = (vertices * wave_number + PHASE_RADIANS).T
    field = np.sin(x) * np.cos(y) + np.sin(y) * np.cos(z) + np.sin(z) * np.cos(x)
    gradient = wave_number * np.column_stack([
        np.cos(x) * np.cos(y) - np.sin(z) * np.sin(x),
        -np.sin(x) * np.sin(y) + np.cos(y) * np.cos(z),
        -np.sin(y) * np.sin(z) + np.cos(z) * np.cos(x),
    ])
    return field, gradient


def _edges(triangles):
    directed = np.vstack([triangles[:, [0, 1]], triangles[:, [1, 2]], triangles[:, [2, 0]]])
    edges, inverse, counts = np.unique(np.sort(directed, axis=1), axis=0,
                                       return_inverse=True, return_counts=True)
    orientation = np.bincount(inverse, weights=np.where(directed[:, 0] < directed[:, 1], 1, -1))
    return edges, counts, orientation


def _crosses(vertices, triangles):
    points = vertices[triangles]
    return np.cross(points[:, 1] - points[:, 0], points[:, 2] - points[:, 0])


def _smooth_on_surface(vertices, triangles, size_mm, wave_number, field_gradient=None):
    """Improve marching-cubes slivers without deleting components or triangles.

Five conservative Laplacian steps are projected onto the analytic zero surface.
Boundary coordinates are fixed on their original box faces. Any proposed step
that turns a triangle over is rejected for all its incident vertices.
"""
    evaluate = field_gradient or (lambda points: _field_gradient(points, wave_number))
    edges, _, _ = _edges(triangles)
    degree = np.bincount(edges.ravel(), minlength=len(vertices))
    fixed = np.isclose(vertices, 0.0, atol=size_mm * 1e-7, rtol=0) | np.isclose(
        vertices, size_mm, atol=size_mm * 1e-7, rtol=0)
    original_boundary = np.where(vertices < size_mm / 2, 0.0, size_mm)
    vertices[fixed] = original_boundary[fixed]
    # Project the original linear-interpolated vertices before smoothing too.
    for iteration in range(6):
        old_cross = _crosses(vertices, triangles)
        candidate = vertices.copy()
        if iteration:
            neighbour_sum = np.zeros_like(vertices)
            np.add.at(neighbour_sum, edges[:, 0], vertices[edges[:, 1]])
            np.add.at(neighbour_sum, edges[:, 1], vertices[edges[:, 0]])
            candidate += 0.2 * (neighbour_sum / degree[:, None] - vertices)
        for _ in range(8):
            field, gradient = evaluate(candidate)
            gradient[fixed] = 0.0
            norm_squared = np.einsum("ij,ij->i", gradient, gradient)
            if np.any(norm_squared < 1e-20):
                raise ValueError("TPMS projection encountered a constrained stationary point")
            candidate -= field[:, None] * gradient / norm_squared[:, None]
            candidate[fixed] = original_boundary[fixed]
        new_cross = _crosses(candidate, triangles)
        bad = (np.einsum("ij,ij->i", new_cross, old_cross)
               < 0.1 * np.einsum("ij,ij->i", old_cross, old_cross))
        bad_vertices = np.unique(triangles[bad])
        candidate[bad_vertices] = vertices[bad_vertices]
        vertices = candidate
    return vertices


def audit_mesh(vertices, triangles, size_mm, spacing_mm):
    """Check topology, loading connectivity and element geometry; fail closed.

    ``triangles`` is ZERO-based for this numerical helper. Mean-ratio triangle
    quality is 1 for an equilateral triangle and tends to 0 for a sliver.
    """
    vertices = np.asarray(vertices, dtype=float)
    triangles = np.asarray(triangles, dtype=np.int64)
    dimensions = np.broadcast_to(np.asarray(size_mm, dtype=float), (3,))
    spacing_mm = float(np.min(np.asarray(spacing_mm, dtype=float)))
    if vertices.ndim != 2 or vertices.shape[1] != 3 or triangles.ndim != 2 or triangles.shape[1] != 3:
        raise ValueError("Mesh vertices and triangles must have three entries per row")
    if not np.isfinite(vertices).all() or len(triangles) == 0:
        raise ValueError("Mesh contains nonfinite coordinates or no triangles")
    if triangles.min() < 0 or triangles.max() >= len(vertices):
        raise ValueError("Triangle references a nonexistent node")
    if len(np.unique(np.sort(triangles, axis=1), axis=0)) != len(triangles):
        raise ValueError("Mesh contains duplicate triangles")
    edges, counts, orientation = _edges(triangles)
    if np.any(counts > 2):
        raise ValueError("Mesh has nonmanifold edges")
    if np.any(orientation[counts == 2] != 0):
        raise ValueError("Adjacent triangle normals are inconsistent")
    graph = coo_matrix((np.ones(len(edges)), (edges[:, 0], edges[:, 1])),
                       shape=(len(vertices), len(vertices)))
    components, labels = connected_components(graph, directed=False)
    if components != 1:
        raise ValueError(f"TPMS has {components} disconnected pieces; no pieces were removed")
    points = vertices[triangles]
    edge_squared = np.sum((points[:, [1, 2, 0]] - points) ** 2, axis=2)
    double_area = np.linalg.norm(_crosses(vertices, triangles), axis=1)
    quality = 2 * np.sqrt(3) * double_area / np.sum(edge_squared, axis=1)
    min_edge = float(np.sqrt(edge_squared.min()))
    min_area = float(double_area.min() / 2)
    if min_edge < spacing_mm * 0.005 or min_area < spacing_mm**2 * 1e-5 or quality.min() < 0.05:
        raise ValueError(f"Mesh fails element-quality gate: min quality={quality.min():.5g}, "
                         f"min edge={min_edge:.5g} mm; choose another resolution")
    tol = float(np.max(dimensions)) * 1e-7
    if np.any(vertices < -tol) or np.any(vertices > dimensions + tol):
        raise ValueError("Projected geometry extends outside the specimen box")
    boundary_nodes = {}
    for axis, letter in enumerate("xyz"):
        for side, coordinate in (("min", 0.0), ("max", dimensions[axis])):
            selected = np.flatnonzero(np.isclose(vertices[:, axis], coordinate, atol=tol, rtol=0))
            if not len(selected):
                raise ValueError(f"Mesh does not meet loading/envelope face {letter}{side}")
            boundary_nodes[letter + side] = (selected + 1).tolist()
    exterior_edges = edges[counts == 1]
    endpoint_coordinates = vertices[exterior_edges]
    on_common_face = np.any(
        np.all(np.isclose(endpoint_coordinates, 0, atol=tol, rtol=0), axis=1)
        | np.all(np.isclose(endpoint_coordinates, dimensions, atol=tol, rtol=0), axis=1), axis=1)
    if not on_common_face.all():
        raise ValueError("Mesh contains a free edge away from the specimen boundary")
    zmin_labels = set(labels[np.array(boundary_nodes["zmin"]) - 1])
    zmax_labels = set(labels[np.array(boundary_nodes["zmax"]) - 1])
    return {
        "node_count": int(len(vertices)), "triangle_count": int(len(triangles)),
        "connected_components": int(components),
        "loading_face_spanning_components": len(zmin_labels & zmax_labels),
        "boundary_edge_count": int(len(exterior_edges)), "nonmanifold_edge_count": 0,
        "minimum_edge_mm": min_edge, "minimum_triangle_area_mm2": min_area,
        "minimum_triangle_quality": float(quality.min()),
        "median_triangle_quality": float(np.median(quality)),
        "surface_area_mm2": float(double_area.sum() / 2),
        "bounds_mm": [vertices.min(axis=0).tolist(), vertices.max(axis=0).tolist()],
        "boundary_nodes": boundary_nodes,
    }


def _tpms_field_gradient(vertices, wave_numbers, phase, topology):
    """Analytic field/physical-coordinate gradient for the three TPMS families."""
    x, y, z = (vertices * wave_numbers + phase).T
    sx, sy, sz = np.sin(x), np.sin(y), np.sin(z)
    cx, cy, cz = np.cos(x), np.cos(y), np.cos(z)
    if topology == "gyroid":
        field = sx * cy + sy * cz + sz * cx
        gradient = np.column_stack([cx * cy - sz * sx, -sx * sy + cy * cz,
                                    -sy * sz + cz * cx])
    elif topology == "diamond":
        field = sx * sy * sz + sx * cy * cz + cx * sy * cz + cx * cy * sz
        gradient = np.column_stack([
            cx * sy * sz + cx * cy * cz - sx * sy * cz - sx * cy * sz,
            sx * cy * sz - sx * sy * cz + cx * cy * cz - cx * sy * sz,
            sx * sy * cz - sx * cy * sz - cx * sy * sz + cx * cy * cz,
        ])
    else:  # topology is validated at the public boundary.
        field = cx + cy + cz
        gradient = -np.column_stack([sx, sy, sz])
    return field, gradient * wave_numbers


def _vector(value, name, *, integer=False):
    """Accept a scalar or three physical-axis values, rejecting lossy coercion."""
    if any(isinstance(entry, (bool, np.bool_)) for entry in np.asarray(value, dtype=object).flat):
        raise ValueError(f"{name} must contain numbers, not booleans")
    values = np.asarray(value, dtype=float)
    if values.ndim == 0:
        values = np.repeat(values, 3)
    if values.shape != (3,) or not np.isfinite(values).all() or np.any(values <= 0):
        raise ValueError(f"{name} must be a positive scalar or three finite positive values")
    if integer:
        if np.any(values != np.floor(values)):
            raise ValueError(f"{name} must contain positive integers")
        return values.astype(np.int64)
    return values


def _sample_tpms_surface(topology, dimensions, cells, samples_per_cell, phase):
    """Shared raw sampling; subsequent projection/auditing preserves its counts."""
    grid_shape = cells * samples_per_cell + 1
    spacing = dimensions / (grid_shape - 1)
    wave_numbers = 2 * np.pi * cells / dimensions
    locations = [np.linspace(0.0, length, int(count)) for length, count in zip(dimensions, grid_shape)]
    coordinates = np.stack(np.meshgrid(*locations, indexing="ij"), axis=-1)
    evaluate = lambda points: _tpms_field_gradient(points, wave_numbers, phase, topology)
    field = evaluate(coordinates.reshape(-1, 3))[0].reshape(tuple(grid_shape))
    vertices, triangles, _, _ = marching_cubes(field, level=0, spacing=tuple(spacing), allow_degenerate=False)
    return vertices, triangles, spacing, wave_numbers, evaluate


def sample_mesh_stats(specimen):
    """Count the exact pre-audit topology for an already resolved specimen.

    Callers must resolve_case before invoking this helper. It deliberately skips
    smoothing, projection and audits, which do not add/remove nodes or triangles.
    The full Prepare stage can still reject the mesh on quality/connectivity.
    """
    dimensions = np.asarray(specimen["dimensions_mm"], dtype=float)
    cells = np.asarray(specimen["cells_per_axis"], dtype=np.int64)
    samples = specimen["samples_per_cell"]
    phase = np.asarray(specimen["phase_radians"], dtype=float)
    vertices, triangles, spacing, _, _ = _sample_tpms_surface(specimen["topology"], dimensions, cells, samples, phase)
    return {"node_count": len(vertices), "triangle_count": len(triangles),
            "grid_shape": (cells * samples + 1).tolist(), "sampling_spacing_mm": spacing.tolist()}


def generate_tpms(topology="gyroid", dimensions_mm=(50.0, 50.0, 50.0), cells_per_axis=3,
                  samples_per_cell=8, relative_density=0.3, phase_radians=None):
    """Create a rectangular TPMS specimen with one-based connectivity.

    Dimensions and cell counts are X/Y/Z values, or scalars for equal values.
    Sampling is a scalar number of intervals per cell on every axis; the caller
    may resolve a physical target mesh size to this integer before calling.
    Phase defaults are fixed per topology; arbitrary phases can clip floating
    fragments, which are rejected rather than removed. Loading defaults to Z.
    """
    if topology not in TOPOLOGY_PHASES:
        raise ValueError("topology must be gyroid, diamond, or primitive")
    dimensions = _vector(dimensions_mm, "dimensions_mm")
    cells = _vector(cells_per_axis, "cells_per_axis", integer=True)
    if (isinstance(samples_per_cell, (bool, np.bool_)) or not np.isscalar(samples_per_cell)
            or not np.isfinite(samples_per_cell) or samples_per_cell != int(samples_per_cell)
            or samples_per_cell < 6):
        raise ValueError("samples_per_cell must be an integer at least 6; low sampling aliases TPMS fields")
    if not np.isfinite(relative_density) or not 0 < relative_density < 1:
        raise ValueError("relative_density must be finite and between 0 and 1")
    phase = np.asarray(TOPOLOGY_PHASES[topology] if phase_radians is None else phase_radians, dtype=float)
    if phase.shape != (3,) or not np.isfinite(phase).all():
        raise ValueError("phase_radians must contain three finite values")
    samples_per_cell = int(samples_per_cell)
    vertices, triangles, spacing, wave_numbers, evaluate = _sample_tpms_surface(topology, dimensions, cells, samples_per_cell, phase)
    vertices = _smooth_on_surface(vertices.astype(float), triangles, dimensions, wave_numbers, evaluate)
    gradient = evaluate(vertices[triangles].mean(axis=1))[1]
    alignment = np.einsum("ij,ij->i", _crosses(vertices, triangles), gradient)
    if np.median(alignment) < 0:
        triangles = triangles[:, [0, 2, 1]]
        alignment = -alignment
    if np.any(alignment <= 0):
        raise ValueError(f"Mesh normal disagrees with the analytic {topology} surface")
    quality = audit_mesh(vertices, triangles, dimensions, spacing)
    field_error = float(np.max(np.abs(evaluate(vertices)[0])))
    if field_error > 1e-5:
        raise ValueError(f"Mesh projection residual is too large: {field_error:g}")
    area, volume = quality["surface_area_mm2"], float(np.prod(dimensions))
    thickness = float(relative_density * volume / area)
    payload = {
        "topology": topology, "dimensions_mm": dimensions.tolist(), "cells_per_axis": cells.tolist(),
        "cells_vector": cells.tolist(), "samples_per_cell": samples_per_cell,
        "spacing_mm": spacing.tolist(), "envelope_volume_mm3": volume,
        "target_relative_density": float(relative_density),
        "estimated_relative_density": float(area * thickness / volume),
        "density_model": "thin_shell_area_times_thickness_over_envelope_volume",
        "surface_area_mm2": area, "shell_wall_thickness_mm": thickness,
        "phase_radians": phase.tolist(), "index_base": 1, "loading_axis": "z",
        "vertices_mm": vertices.tolist(), "triangles": (triangles + 1).tolist(),
        "boundary_nodes": quality.pop("boundary_nodes"),
        "quality": {**quality, "maximum_implicit_field_residual": field_error},
        "conservative_contact_envelope_z_mm": [-thickness / 2, float(dimensions[2] + thickness / 2)],
        "limitations": ["Shell density approximates a thin sheet; finite-thickness boundary clipping is not modeled.",
                        "Mesh quality is verified; discretization convergence and experimental validation are separate checks."],
    }
    if np.all(dimensions == dimensions[0]):
        payload["size_mm"] = float(dimensions[0])
    return payload


def generate_gyroid(size_mm=50.0, cells_per_axis=3, samples_per_cell=8, relative_density=0.3):
    """Return a JSON-serializable, one-based triangular shell mesh and its audit."""
    if not np.isfinite(size_mm) or size_mm <= 0:
        raise ValueError("size_mm must be finite and positive")
    if isinstance(cells_per_axis, bool) or int(cells_per_axis) != cells_per_axis or cells_per_axis < 1:
        raise ValueError("cells_per_axis must be a positive integer")
    if isinstance(samples_per_cell, bool) or int(samples_per_cell) != samples_per_cell or samples_per_cell < 6:
        raise ValueError("samples_per_cell must be an integer at least 6; low sampling aliases the Gyroid")
    if not np.isfinite(relative_density) or not 0 < relative_density < 1:
        raise ValueError("relative_density must be finite and between 0 and 1")
    cells_per_axis, samples_per_cell = int(cells_per_axis), int(samples_per_cell)
    grid_count = cells_per_axis * samples_per_cell + 1
    spacing = size_mm / (grid_count - 1)
    wave_number = 2 * np.pi * cells_per_axis / size_mm
    locations = np.linspace(0.0, size_mm, grid_count)
    coordinates = np.stack(np.meshgrid(locations, locations, locations, indexing="ij"), axis=-1)
    field, _ = _field_gradient(coordinates.reshape(-1, 3), wave_number)
    field = field.reshape((grid_count,) * 3)
    vertices, triangles, _, _ = marching_cubes(field, level=0.0, spacing=(spacing,) * 3,
                                              allow_degenerate=False)
    vertices = _smooth_on_surface(vertices.astype(float), triangles, size_mm, wave_number)
    # Orient every normal toward increasing implicit field, with one global flip.
    _, gradient = _field_gradient(vertices[triangles].mean(axis=1), wave_number)
    alignment = np.einsum("ij,ij->i", _crosses(vertices, triangles), gradient)
    if np.median(alignment) < 0:
        triangles = triangles[:, [0, 2, 1]]
        alignment = -alignment
    if np.any(alignment <= 0):
        raise ValueError("Mesh normal disagrees with the analytic Gyroid surface")
    quality = audit_mesh(vertices, triangles, size_mm, spacing)
    area = quality["surface_area_mm2"]
    thickness = relative_density * size_mm**3 / area
    field_error = float(np.max(np.abs(_field_gradient(vertices, wave_number)[0])))
    if field_error > 1e-5:
        raise ValueError(f"Mesh projection residual is too large: {field_error:g}")
    return {
        "topology": "gyroid", "size_mm": float(size_mm),
        "cells_per_axis": cells_per_axis, "samples_per_cell": samples_per_cell,
        "target_relative_density": float(relative_density),
        "estimated_relative_density": float(area * thickness / size_mm**3),
        "density_model": "thin_shell_area_times_thickness_over_envelope_volume",
        "surface_area_mm2": area, "shell_wall_thickness_mm": float(thickness),
        "phase_radians": PHASE_RADIANS.tolist(), "index_base": 1, "loading_axis": "z",
        "vertices_mm": vertices.tolist(), "triangles": (triangles + 1).tolist(),
        "boundary_nodes": quality.pop("boundary_nodes"),
        "quality": {**quality, "maximum_implicit_field_residual": field_error},
        "conservative_contact_envelope_z_mm": [-float(thickness) / 2, float(size_mm + thickness / 2)],
        "limitations": ["Shell density approximates a thin sheet; finite-thickness boundary clipping is not modeled.",
                        "Mesh quality is verified; discretization convergence and experimental validation are separate checks."],
    }
