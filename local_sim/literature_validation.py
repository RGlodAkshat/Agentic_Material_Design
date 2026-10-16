"""Independent, small-strain comparisons of recorded production solver output.

Published digitised targets are kept separate from simulations and their input
material laws. Agreement never upgrades a conditional comparison to validation.
"""
from pathlib import Path
import csv
import json

import numpy as np


def read_history(path):
    with Path(path).open(encoding="utf-8", newline="") as source:
        rows = list(csv.DictReader(source))
    if len(rows) < 10:
        raise ValueError("Insufficient recorded history for an elastic comparison")
    return {key: np.array([float(row[key]) for row in rows]) for key in rows[0]}


def measure_elastic_modulus(history, *, height_mm, area_mm2, loading_duration_s, fit_window):
    """Fit measured stress against compressive Green-Lagrange strain.

    Use the specimen energy, excluding the prescribed rigid platen's kinetic
    energy. No extrapolation, target-fitting, or invented missing response.
    """
    t, displacement, force = (np.asarray(history[key], float) for key in
                              ("time_s", "platen_displacement_mm", "contact_force_n"))
    if any(not np.isfinite(value).all() for value in (t, displacement, force)) or np.any(np.diff(t) <= 0):
        raise ValueError("History times must increase and all measured quantities must be finite")
    if height_mm <= 0 or area_mm2 <= 0 or not 0 < fit_window[0] < fit_window[1]:
        raise ValueError("Positive dimensions and an ordered positive fit window are required")
    strain = .5 * (1 - (1 - displacement / height_mm)**2)
    stress = force / area_mm2  # N/mm^2 = MPa, apparent full-envelope stress.
    mask = (t <= loading_duration_s) & (strain >= fit_window[0]) & (strain <= fit_window[1])
    if mask.sum() < 12:
        raise ValueError("At least twelve actual loading samples are required in the declared strain window")
    x, y = strain[mask], stress[mask]
    slope, intercept = np.polyfit(x, y, 1)
    total = float(np.sum((y-y.mean())**2))
    if slope <= 0 or total <= 0:
        raise ValueError("No positive measured elastic stiffness")
    r2 = 1-float(np.sum((y-(slope*x+intercept))**2))/total
    kinetic = history.get("part_kinetic_energy_j")
    if kinetic is not None and "rotation_energy_j" in history:
        kinetic = kinetic + history["rotation_energy_j"]
    internal = history.get("internal_energy_j")
    ratio = None
    if kinetic is not None and internal is not None:
        valid = mask & (internal > 1e-14)
        if valid.any():
            ratio = float(np.max(kinetic[valid]/internal[valid]))
    return {"elastic_modulus_mpa": float(slope), "intercept_mpa": float(intercept), "r_squared": r2,
            "fitted_samples": int(mask.sum()), "fit_green_lagrange_strain": list(fit_window),
            "maximum_specimen_kinetic_to_internal_in_fit": ratio,
            "stress_definition": "Recorded contact force / full specimen cross-sectional area",
            "strain_definition": "0.5 * (1 - (1 - recorded_displacement / initial_height)^2)",
            "maximum_recorded_strain": float(strain.max()), "recorded_end_time_s": float(t[-1])}


def compare_recorded_case(directory, reference, protocol):
    directory = Path(directory)
    case = json.loads((directory/"case.json").read_text())
    mesh = json.loads((directory/"mesh.json").read_text())
    summary = json.loads((directory/"summary.json").read_text())
    state = json.loads((directory/"status.json").read_text())
    if state["status"] != "completed":
        raise ValueError("Only a completed native job can supply a measured comparison")
    dimensions = case["specimen"]["dimensions_mm"]
    axis = "xyz".index(case["loading_axis"])
    height, area = dimensions[axis], float(np.prod(dimensions)/dimensions[axis])
    history = read_history(directory/"history.csv")
    measured = measure_elastic_modulus(history, height_mm=height, area_mm2=area,
        loading_duration_s=case["compression"]["loading_duration_s"], fit_window=protocol["fit_green_lagrange_strain"])
    expected = reference["reference_modulus_mpa"]
    error = measured["elastic_modulus_mpa"]/expected-1
    ratio = measured["maximum_specimen_kinetic_to_internal_in_fit"]
    return {**measured, "reference_modulus_mpa": expected,
            "readout_uncertainty_mpa": reference["readout_uncertainty_mpa"],
            "signed_relative_error": error, "absolute_relative_error": abs(error),
            "within_declared_literature_screen": abs(error) <= protocol["literature_screen_relative_error"],
            "quasi_static_energy_screen_passed": ratio is not None and ratio <= protocol["kinetic_to_internal_limit"],
            "fit_linearity_screen_passed": measured["r_squared"] >= .995,
            "estimated_shell_relative_density": mesh["estimated_relative_density"],
            "reported_nominal_relative_density": reference["reported_nominal_relative_density"],
            "nodes": len(mesh["vertices_mm"]), "triangles": len(mesh["triangles"]),
            "pipeline_numerical_status": summary["numerical_status"],
            "pipeline_checks": summary.get("checks", []), "experimental_validation": False,
            "conclusion": "Conditional literature comparison; unresolved geometry, boundary and material provenance prevent an experimental validation claim"}
