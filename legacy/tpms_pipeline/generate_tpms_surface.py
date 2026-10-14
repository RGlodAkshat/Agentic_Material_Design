"""Generate shell mid-surfaces for sheet-based TPMS specimens.

This program runs with normal system Python, not Abaqus Python. A TPMS is first
defined as an implicit scalar field f(x, y, z). Its mid-surface is the zero level
set f = 0. ``marching_cubes`` samples that field on a structured grid and returns
a triangular approximation of that level set.

For a thin sheet lattice, the material volume is approximated by A*t, where A is
the mid-surface area and t is the shell wall thickness. Therefore the requested
relative density rho_rel is converted to t = rho_rel*V_envelope/A. This is a
geometric approximation; actual FDM density must later be measured from mass.
The geometry is intentionally labelled preliminary numerical screening only.
"""

import argparse
import json
from pathlib import Path

import numpy as np
from skimage.measure import marching_cubes


TOPOLOGIES = ("gyroid", "diamond", "primitive")


def tpms_field(name, x, y, z):
    """Standard zero-level TPMS implicit fields."""
    if name == "gyroid":
        return np.sin(x) * np.cos(y) + np.sin(y) * np.cos(z) + np.sin(z) * np.cos(x)
    if name == "diamond":
        return (np.sin(x) * np.sin(y) * np.sin(z) + np.sin(x) * np.cos(y) * np.cos(z) +
                np.cos(x) * np.sin(y) * np.cos(z) + np.cos(x) * np.cos(y) * np.sin(z))
    if name == "primitive":
        return np.cos(x) + np.cos(y) + np.cos(z)
    raise ValueError("topology must be one of: " + ", ".join(TOPOLOGIES))


def triangle_area(vertices, faces):
    """Return total triangular mid-surface area in mm2 for thickness calibration."""
    triangles = vertices[faces]
    return 0.5 * np.linalg.norm(np.cross(triangles[:, 1] - triangles[:, 0],
                                         triangles[:, 2] - triangles[:, 0]), axis=1).sum()


def make_surface(topology, size_mm, cells_per_axis, samples_per_cell):
    """Sample an implicit TPMS field and return its zero-level triangular mesh.

    ``samples_per_cell`` controls geometric resolution. A production study must
    increase it and demonstrate mesh convergence; the present value is constrained
    by the Abaqus Learning Edition node cap.
    """
    grid_count = cells_per_axis * samples_per_cell + 1
    locations = np.linspace(0.0, size_mm, grid_count)
    z_mm, y_mm, x_mm = np.meshgrid(locations, locations, locations, indexing="ij")
    factor = 2.0 * np.pi * cells_per_axis / size_mm
    field = tpms_field(topology, factor * x_mm, factor * y_mm, factor * z_mm)
    spacing = (size_mm / (grid_count - 1),) * 3
    vertices_zyx, faces, _, _ = marching_cubes(field, level=0.0, spacing=spacing,
                                                allow_degenerate=False)
    # marching_cubes coordinates follow array axes (z, y, x); Abaqus uses x, y, z.
    vertices_xyz = vertices_zyx[:, ::-1]
    return vertices_xyz, faces.astype(np.int64)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--topology", choices=TOPOLOGIES, required=True)
    parser.add_argument("--relative-density", type=float, required=True)
    parser.add_argument("--size-mm", type=float, default=50.0)
    parser.add_argument("--cells-per-axis", type=int, default=3)
    parser.add_argument("--samples-per-cell", type=int, default=10)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    if not 0.0 < args.relative_density < 1.0:
        raise ValueError("relative density must be between 0 and 1")

    vertices, faces = make_surface(args.topology, args.size_mm, args.cells_per_axis,
                                   args.samples_per_cell)
    area_mm2 = triangle_area(vertices, faces)
    envelope_volume_mm3 = args.size_mm ** 3
    # For a thin, sheet-based lattice: solid volume ≈ mid-surface area × wall thickness.
    wall_thickness_mm = args.relative_density * envelope_volume_mm3 / area_mm2
    actual_relative_density = area_mm2 * wall_thickness_mm / envelope_volume_mm3

    args.output.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "topology": args.topology,
        "target_relative_density": float(args.relative_density),
        "estimated_relative_density": float(actual_relative_density),
        "size_mm": float(args.size_mm),
        "cells_per_axis": int(args.cells_per_axis),
        "samples_per_cell": int(args.samples_per_cell),
        "surface_area_mm2": float(area_mm2),
        "shell_wall_thickness_mm": float(wall_thickness_mm),
        "vertices_mm": vertices.astype(float).tolist(),
        "triangles": (faces + 1).tolist()
    }
    args.output.write_text(json.dumps(payload, separators=(",", ":")))
    print(json.dumps({key: payload[key] for key in payload if key not in ("vertices_mm", "triangles")},
                     indent=2))


if __name__ == "__main__":
    main()
