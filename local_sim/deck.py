"""Explicit shell tests in N-mm-tonne-s, authored for OpenCourant 2026.

Rigid nodal planes are an explicit v1 fixture approximation: unlike shell self
contact they do not include the specimen's shell thickness. No gravity, failure,
mass scaling, thermal coupling, or calibrated FDM anisotropy is introduced.
"""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np


def _i(*values):
    return "".join(f"{v:10d}" for v in values) + "\n"


def _f(*values):
    return "".join(f"{v:20.12g}" for v in values) + "\n"


def write_material(material, material_id=1):
    """Shared production/coupon exporter in N-mm-tonne-s units."""
    model = material.get("model", "elastoplastic" if "plastic_curve" in material else "linear_elastic")
    if model == "linear_elastic":
        return (f"/MAT/LAW1/{material_id}\n" + material["name"] + "\n"
                + _f(material["density_kg_m3"] * 1e-12)
                + _f(material["youngs_modulus_mpa"], material["poissons_ratio"]))
    if model != "elastoplastic":
        raise ValueError(f"Unsupported material model: {model}")
    text = f"/MAT/LAW36/{material_id}\n" + material["name"] + "\n"
    text += _f(material["density_kg_m3"] * 1e-12)
    text += _f(material["youngs_modulus_mpa"], material["poissons_ratio"], 0, 0, 0)
    text += _i(1, 0)[:-1] + _f(0, 0, 0, 0)
    text += _i(0)[:-1] + _f(0)[:-1] + _i(0)[:-1] + _f(0, 0)
    text += _i(1) + _f(1) + _f(0)
    text += "/FUNCT/1\nYield stress MPa versus equivalent plastic strain\n"
    return text + "".join(_f(*point) for point in material["plastic_curve"])


def write_deck(directory, mesh, config, test_type, *, duration_s=None):
    """Write independent Starter and Engine decks; return fixture metadata."""
    if test_type not in ("impact", "compression"):
        raise ValueError("test_type must be impact or compression")
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    name = test_type
    dimensions = np.asarray(mesh.get("dimensions_mm", [mesh.get("size_mm")] * 3), dtype=float)
    axis = config.get("loading_axis", "z")
    direction = "xyz".index(axis)
    height = dimensions[direction]
    centre = dimensions / 2
    bottom = centre.copy()
    bottom[direction] = 0
    bottom_normal = bottom.copy()
    bottom_normal[direction] = 1
    material = config["material"]
    duration = float(config[test_type]["duration_s"] if duration_s is None else duration_s)
    if not math.isfinite(duration) or duration <= 0:
        raise ValueError("Test duration must be finite and positive")
    step_scale = config.get("time_step_scale", 0.3)
    if not math.isfinite(step_scale) or not 0 < step_scale <= 0.9:
        raise ValueError("time_step_scale must be in (0, 0.9]; accuracy still requires a refinement check")
    mass_kg = config[test_type].get("platen_mass_kg", config["impact"]["impactor_mass_kg"]) if test_type == "compression" else config["impact"]["impactor_mass_kg"]
    gap = config["impact"]["initial_gap_mm"] if test_type == "impact" else 0.0
    velocity = (config["impact"]["initial_velocity_mm_s"] if "initial_velocity_mm_s" in config["impact"]
                else math.sqrt(2 * 9810 * config["impact"]["drop_height_mm"])) if test_type == "impact" else 0.0
    top = centre.copy()
    top[direction] = height + gap
    top_normal = top.copy()
    top_normal[direction] -= 1
    speed_vector = np.zeros(3)
    speed_vector[direction] = -velocity
    thickness = mesh["shell_wall_thickness_mm"]
    ref = len(mesh["vertices_mm"]) + 1
    topology = mesh.get("topology", "gyroid")
    part_name = "Specimen"
    title = f"{topology} {test_type}; {material['name']}; nodal rigid-plane fixture"
    text = "#RADIOSS STARTER\n/BEGIN\n" + name + "\n" + _i(2026, 0)
    text += f"{'Mg':>20}{'mm':>20}{'s':>20}\n" * 2
    text += "/TITLE\n" + title + "\n"
    text += write_material(material)
    text += "/PROP/SHELL/1\nDKT18 triangle; five through-thickness integration points\n"
    text += _i(12, 4, 30, 0)[:-1] + " " * 30 + _i(0)
    numerics = config.get("numerics", {})
    shell_damping = numerics.get("shell_damping", .0001)
    contact_damping = numerics.get("contact_damping", .05)
    text += _f(0, 0, 0, 0, shell_damping)
    text += _i(5)[:-1] + " " * 10 + _f(thickness, 5 / 6, 1)[:-1] + _i(1)
    text += f"/PART/1\n{part_name}\n" + _i(1, 1)
    text += "/NODE\n"
    text += "".join(_i(n)[:-1] + _f(*point) for n, point in enumerate(mesh["vertices_mm"], 1))
    text += _i(ref)[:-1] + _f(*top)
    text += "/SH3N/1\n" + "".join(_i(n, *face) for n, face in enumerate(mesh["triangles"], 1))
    text += "/GRNOD/PART/2\nSpecimen nodes\n" + _i(1)
    text += "/GRNOD/NODE/3\nGuided top wall node\n" + _i(ref)
    guide = ["011", "101", "110"][direction]
    text += f"/BCS/1\nTop wall axis guide\n   {guide} 111" + _i(0, 3)
    contact = config.get("contact", {})
    friction = contact.get("platen_friction", config.get("friction_coefficient", .2))
    self_friction = contact.get("self_friction", friction)
    self_contact = contact.get("self_contact", True)
    text += f"/RWALL/PLANE/1\nFixed bottom nodal plane {axis.upper()}=0\n" + _i(0, 2, 2, 0)
    text += _f(0, friction, 0, 0)[:-1] + _i(0) + _f(*bottom) + _f(*bottom_normal)
    text += "/RWALL/PLANE/2\nGuided top nodal plane\n" + _i(ref, 2, 2, 0)
    text += _f(0, friction, 0, 0)[:-1] + _i(0)
    text += _f(mass_kg / 1000, *speed_vector) + _f(*top_normal)
    if test_type == "compression":
        text += "/IMPVEL/1\nSmooth displacement-controlled compression\n"
        text += _i(2)[:-1] + f"{axis.upper():>10}" + _i(0, 0, 3, 0, 0)
        text += _f(1, 1, 0, 0)
        text += "/FUNCT/2\nVelocity integral equals prescribed compression\n"
        loading_duration = config["compression"].get("loading_duration_s", duration)
        if duration_s is not None:
            loading_duration = min(loading_duration, duration)
        times = np.linspace(0, loading_duration, 201)
        s = times / loading_duration
        speeds = -30 * s**2 * (1 - s)**2
        displacement = config["compression"].get("displacement_mm", height * config["compression"]["terminal_strain"])
        speeds *= displacement / -np.trapezoid(speeds, times)
        text += "".join(_f(t, v) for t, v in zip(times, speeds))
        text += _f(duration * 1.01, 0)
    # Rounded TYPE25 gaps avoid same-sheet false corner collisions. Full physical
    # thickness is retained; neighbouring node/face pairs are excluded explicitly.
    if self_contact:
        text += "/GRNOD/PART/4\nSelf-contact nodes\n" + _i(1)
        text += "/SURF/PART/5\nSelf-contact faces\n" + _i(1)
        text += "/INTER/TYPE25/1\nSpecimen self-contact with rounded thickness gaps\n"
        text += _i(5, 0, 5, 0, 2, 3)[:-1] + " " * 10 + _i(1000, 1000, 0)
        text += _i(0)[:-1] + " " * 10 + _f(1, 0, 0, 0)
        text += _f(0, 0)[:-1] + _i(1000, 2)[:-1] + _f(0, 0)
        text += _f(1, self_friction, 0, 0, 0)
        text += "       000" + " " * 10 + _i(0, 1000)[:-1] + _f(contact_damping)
        text += _i(0, 0)[:-1] + _f(0)[:-1] + " " * 10 + _i(0)[:-1] + _f(0)[:-1] + " " * 10 + _i(0)
    text += "/TH/PART/1\nSpecimen\nIE        KE        HE        MASS      PW        \n" + _i(1)
    text += "/TH/NODE/2\nTop platen node\n" + "".join(f"{v:10}" for v in (f"D{axis.upper()}", f"V{axis.upper()}", f"A{axis.upper()}", f"REAC{axis.upper()}")) + "\n" + _i(ref, 0)[:-1] + "top_platen\n"
    transverse = [a for a in "XYZ" if a != axis.upper()]
    text += "/TH/RWALL/3\nPlatens\n" + "".join(f"{v:10}" for v in (f"FN{axis.upper()}", *(f"FT{a}" for a in transverse))) + "\n" + _i(1, 2)
    if self_contact:
        text += "/TH/INTER/4\nSelf contact\nCE_ELAST  CE_FRIC   CE_DAMP   \n" + _i(1)
    text += "/END\n"
    (directory / f"{name}_0000.rad").write_text(text)
    engine = f"/RUN/{name}/1\n" + _f(duration)
    engine += "/VERS/2026\n/PRINT/-10000\n/DT\n" + _f(step_scale, 0)
    engine += "/TFILE/4\n" + _f(duration / config["history_intervals"])
    engine += "/TH/VERS/2021\n/TH/TITLE\n/ANIM/DT\n" + _f(0, duration / config["animation_intervals"])
    engine += "/ANIM/VECT/DISP\n/ANIM/VECT/VEL\n/ANIM/VECT/CONT\n/ANIM/SHELL/VONM\n/ANIM/SHELL/EPSP\n/ANIM/SHELL/EPSP/UPPER\n/ANIM/SHELL/EPSP/LOWER\n/ANIM/SHELL/THIC\n"
    (directory / f"{name}_0001.rad").write_text(engine)
    return {"name": name, "test_type": test_type, "duration_s": duration,
            "history_interval_s": duration / config["history_intervals"],
            "impactor_mass_kg": mass_kg, "initial_gap_mm": gap,
            "initial_velocity_mm_s": velocity, "initial_energy_j": 0.5 * mass_kg * (velocity / 1000)**2,
            "mass_kg": material["density_kg_m3"] * mesh["surface_area_mm2"] * thickness * 1e-9,
            "shell_wall_thickness_mm": thickness,
            "estimated_relative_density": mesh["estimated_relative_density"],
            "specimen_height_mm": float(height), "specimen_area_mm2": float(np.prod(np.delete(dimensions, direction))),
            "height_mm": float(height), "footprint_area_mm2": float(np.prod(np.delete(dimensions, direction))),
            "loading_axis": axis, "part_history_name": part_name,
            "geometry": {"topology": topology, "dimensions_mm": dimensions.tolist(), "loading_axis": axis,
                         "cells_per_axis": mesh.get("cells_per_axis", config["specimen"]["cells_per_axis"]),
                         "samples_per_cell": mesh.get("samples_per_cell", config["specimen"]["samples_per_cell"])},
            "self_contact_enabled": self_contact,
            "gravity_enabled": False, "material": material,
            "geometry_quality": {**mesh["quality"], "passed": True},
            "fixture": "Rigid nodal planes: platen contact ignores shell thickness. " + ("TYPE25 rounded self-contact uses the full shell thickness and excludes nearby pairs on the same continuous sheet; edge-edge contact is not modeled." if self_contact else "Self-contact disabled: folded sheets can interpenetrate."),
            "numerical_damping": f"DKT18 dn={shell_damping}; " + (f"TYPE25 contact VisS={contact_damping}." if self_contact else "Self-contact damping disabled.") + " Reported numerical/contact damping energies are retained.",
            "material_status": material.get("calibration_status", "ASSUMED_UNCALIBRATED_NOT_EXPERIMENTALLY_VALIDATED"),
            "experimental_validation": False}
