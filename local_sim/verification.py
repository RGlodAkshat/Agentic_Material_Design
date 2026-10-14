"""Compare completed impact simulations while preserving physical geometry.

A comparison is numerical evidence for this one loading event, not validation
of printed PLA. Missing runs remain unavailable. Contact must finish in the
shared observation window; a shorter job cannot establish later durability.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np

from .extract import _csv_columns
from .results import normalize_history


LIMITS = {"time_step": 0.05, "mesh": 0.10}


def _load_run(directory):
    directory = Path(directory).resolve()
    documents = {name: json.loads((directory / f"{name}.json").read_text())
                 for name in ("metadata", "mesh", "case", "summary")}
    documents["history"] = normalize_history(_csv_columns(directory / "history.csv"))
    documents["directory"] = str(directory)
    return documents


def _equal(a, b):
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(_equal(a[k], b[k]) for k in a)
    if isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)):
        return len(a) == len(b) and all(_equal(x, y) for x, y in zip(a, b))
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return bool(np.isclose(a, b, rtol=1e-9, atol=1e-12))
    return a == b


def _physical_signature(run):
    mesh, case, meta = (run[k] for k in ("mesh", "case", "metadata"))
    material = {k: v for k, v in case["material"].items() if k in ("model", "density_kg_m3", "youngs_modulus_mpa", "poissons_ratio", "plastic_curve")}
    material.setdefault("model", "elastoplastic" if "plastic_curve" in material else "linear_elastic")
    return {
        "topology": mesh["topology"], "dimensions_mm": mesh.get("dimensions_mm", [mesh.get("size_mm")] * 3),
        "cells_per_axis": mesh["cells_per_axis"] if isinstance(mesh["cells_per_axis"], list) else [mesh["cells_per_axis"]] * 3,
        "phase_radians": mesh["phase_radians"],
        "loading_axis": mesh["loading_axis"],
        "shell_wall_thickness_mm": mesh["shell_wall_thickness_mm"],
        "material": material,
        "contact": case.get("contact", {"platen_friction": case["friction_coefficient"], "self_friction": case["friction_coefficient"], "self_contact": True}),
        "numerics": case.get("numerics", {"shell_damping": .0001, "contact_damping": .05}),
        "impact": {"impactor_mass_kg": case["impact"]["impactor_mass_kg"], "initial_gap_mm": case["impact"]["initial_gap_mm"],
                   "initial_velocity_mm_s": case["impact"].get("initial_velocity_mm_s", math.sqrt(2 * 9810 * case["impact"].get("drop_height_mm", 0)))},
        "gravity_enabled": meta["gravity_enabled"],
    }


def _physics_checked(run):
    checks = run["summary"].get("checks", [])
    states = {check["name"]: check["status"] for check in checks}
    mandatory = ("solver_completed", "geometry_quality", "energy_balance_relative_error",
                 "artificial_to_peak_internal_energy", "force_acceleration_nrmse")
    return (run["metadata"].get("solver_completed") is True
            and run["metadata"].get("test_type") == "impact"
            and all(states.get(name) == "passed" for name in mandatory)
            and not any(check["status"] == "failed" and check["name"] != "convergence" for check in checks))


def _window(history, end):
    """Crop both inputs to the same time, interpolating only inside their range."""
    if history["time_s"][0] > 0 or end > history["time_s"][-1]:
        raise ValueError("Comparison would extrapolate beyond a recorded solver history")
    keep = history["time_s"] < end
    times = np.r_[history["time_s"][keep], end]
    return {key: times if key == "time_s" else np.interp(times, history["time_s"], values)
            for key, values in history.items()}


def _metrics(history):
    t, f, d = (history[k] for k in ("time_s", "contact_force_n", "platen_displacement_mm"))
    return {"peak_force_n": float(np.max(f)), "maximum_compression_mm": float(max(0, np.max(d))),
            "contact_impulse_ns": float(np.trapezoid(f, t))}


def compare_impact_runs(reference_directory, candidate_directory, *, kind, comparison_end_s=None):
    """Compare actual ``history.csv`` files; 5% timestep and 10% mesh limits.

    Mesh refinement must keep wall thickness fixed: recalibrating each mesh to
    the same target density changes the physical structure and is rejected.
    Time-step comparison must use identical original vertices and triangles.
    Different job durations are allowed only after separated rebound in both
    histories within their common window. All metrics use that same window.
    """
    if kind not in LIMITS:
        raise ValueError("kind must be time_step or mesh")
    limit = LIMITS[kind]
    try:
        a, b = _load_run(reference_directory), _load_run(candidate_directory)
    except FileNotFoundError as error:
        return {"kind": kind, "status": "unavailable", "passed": None, "limit": limit,
                "detail": f"A completed comparison run is missing: {error.filename}"}
    checks = []

    def check(name, passed, **evidence):
        checks.append({"name": name, "passed": bool(passed), **evidence})

    signature_a, signature_b = _physical_signature(a), _physical_signature(b)
    differing = [key for key in signature_a if not _equal(signature_a[key], signature_b[key])]
    check("same_physical_model", not differing, differing_fields=differing,
          reference_thickness_mm=signature_a["shell_wall_thickness_mm"],
          candidate_thickness_mm=signature_b["shell_wall_thickness_mm"])
    check("same_solver", a["metadata"].get("solver") is not None
          and a["metadata"].get("release") is not None
          and _equal({k: a["metadata"].get(k) for k in ("solver", "release")},
                     {k: b["metadata"].get(k) for k in ("solver", "release")}))
    check("independent_physics_checks", _physics_checked(a) and _physics_checked(b),
          detail="Completed solver, geometry, energy, artificial-energy and force-acceleration checks must pass; convergence is not used recursively")
    step_a, step_b = a["case"].get("time_step_scale", 0.3), b["case"].get("time_step_scale", 0.3)
    resolution_a, resolution_b = a["mesh"]["samples_per_cell"], b["mesh"]["samples_per_cell"]
    if kind == "time_step":
        identical = _equal(a["mesh"]["vertices_mm"], b["mesh"]["vertices_mm"]) and _equal(a["mesh"]["triangles"], b["mesh"]["triangles"])
        check("only_time_step_changed", identical and not _equal(step_a, step_b),
              reference_scale=step_a, candidate_scale=step_b)
    else:
        check("only_mesh_changed", _equal(step_a, step_b) and resolution_a != resolution_b,
              reference_resolution=resolution_a, candidate_resolution=resolution_b)
    ha, hb = a["history"], b["history"]
    common_end = min(ha["time_s"][-1], hb["time_s"][-1])
    if comparison_end_s is not None:
        if not np.isfinite(comparison_end_s) or comparison_end_s <= 0:
            raise ValueError("comparison_end_s must be finite and positive")
        sampling = max(np.max(np.diff(ha["time_s"])), np.max(np.diff(hb["time_s"])))
        if comparison_end_s > common_end + 2 * sampling:
            raise ValueError("Requested comparison time is beyond recorded solver evidence")
        common_end = min(common_end, comparison_end_s)
    ha, hb = _window(ha, common_end), _window(hb, common_end)
    ma, mb = _metrics(ha), _metrics(hb)
    for label, history, metrics in (("reference", ha, ma), ("candidate", hb, mb)):
        peak = metrics["peak_force_n"]
        velocity = history.get("platen_velocity_mm_s")
        separation = (peak > 0 and velocity is not None and velocity[-1] < 0
                      and abs(history["contact_force_n"][-1]) <= 0.01 * peak)
        check(f"{label}_complete_collision", separation,
              detail="Upward-moving platen and force below 1% of peak at the shared end time")
    comparisons = {}
    for key in ma:
        denominator = max(abs(ma[key]), abs(mb[key]), 1e-12)
        difference = abs(ma[key] - mb[key]) / denominator
        comparisons[key] = {"reference": ma[key], "candidate": mb[key], "relative_difference": difference}
        check(key, difference <= limit, **comparisons[key], limit=limit)
    # Integrate on the union of actual times: varying output rates do not bias RMS.
    times = np.unique(np.r_[ha["time_s"], hb["time_s"]])
    fa = np.interp(times, ha["time_s"], ha["contact_force_n"])
    fb = np.interp(times, hb["time_s"], hb["contact_force_n"])
    denominator = max(float(np.trapezoid(fa**2, times)), float(np.trapezoid(fb**2, times)), 1e-24)
    curve_error = float(np.sqrt(np.trapezoid((fa - fb)**2, times) / denominator))
    check("force_curve_relative_l2_error", curve_error <= limit, value=curve_error, limit=limit,
          detail="Time-integrated curve error at common physical times; no peak shifting or smoothing")
    passed = all(c["passed"] for c in checks)
    return {"kind": kind, "status": "passed" if passed else "failed", "passed": passed,
            "limit": limit, "comparison_end_s": float(common_end),
            "reference_directory": a["directory"], "candidate_directory": b["directory"],
            "metrics": comparisons, "checks": checks,
            "limitations": "Two-level numerical sensitivity screen for this captured collision; not experimental validation or general convergence"}
