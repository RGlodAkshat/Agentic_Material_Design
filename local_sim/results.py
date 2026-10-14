"""Unit-explicit analysis of actual solver histories; no invented energy partitions.

History columns are aligned, finite arrays with increasing ``time_s``. Forces
are positive in compression; platen displacement/velocity are positive towards
the support (the negative direction of metadata.loading_axis, default Z).
Displacement is measured from the fixture's defined contact plane (negative in
the initial clearance). Energy is in joules, distance in mm, force in newtons.

Required: time_s, contact_force_n, platen_displacement_mm. Optional: velocity and
the energy columns in ENERGY_COLUMNS, impactor_kinetic_energy_j. Global internal
energy includes elastic/plastic contributions. Their separate columns remain
unavailable unless explicitly supplied by the solver. external_work_j is signed,
cumulative external work, including prescribed motion/gravity when enabled.

Metadata: test_type, specimen_height_mm, specimen_area_mm2, mass_kg (specimen),
impactor_mass_kg, initial_energy_j, gravity_enabled, gravity_mm_s2 (default 9810),
solver_completed, geometry_quality/convergence dictionaries with ``passed``.
height_mm and footprint_area_mm2 are supported alongside their legacy specimen
names. Otherwise geometry.dimensions_mm determines them along loading_axis.
accounted_balance_energy_j may hold the source-defined global stored-energy sum
(excluding external work). Otherwise energy_balance_terms may override
[kinetic_energy_j, internal_energy_j] when accounting requires non-overlapping
additional energy terms. Accounted aggregate and its components never sum twice.
"""

from __future__ import annotations

from collections.abc import Mapping

import numpy as np


ENERGY_COLUMNS = (
    "kinetic_energy_j", "internal_energy_j", "external_work_j",
    "elastic_energy_j", "plastic_energy_j", "friction_energy_j",
    "contact_energy_j", "artificial_energy_j", "impactor_kinetic_energy_j",
    "accounted_balance_energy_j",
    "rotation_energy_j", "spring_energy_j", "part_artificial_energy_j",
    "part_internal_energy_j", "part_plastic_energy_j", "elastic_contact_energy_j",
    "part_kinetic_energy_j",
    "global_friction_contact_energy_j", "global_contact_damping_energy_j",
    "self_contact_elastic_energy_j", "self_contact_damping_energy_j",
)


def loading_axis(metadata: Mapping) -> str:
    """Resolve the declared fixture axis, preserving legacy Z-loading histories."""
    geometry = metadata.get("geometry", {})
    axis = metadata.get("loading_axis", geometry.get("loading_axis", "z"))
    if axis not in ("x", "y", "z"):
        raise ValueError("loading_axis must be x, y, or z")
    return axis


def _loaded_dimensions(metadata):
    axis = loading_axis(metadata)
    height = metadata.get("height_mm", metadata.get("specimen_height_mm"))
    area = metadata.get("footprint_area_mm2", metadata.get("specimen_area_mm2"))
    dimensions = metadata.get("geometry", {}).get("dimensions_mm")
    if dimensions is not None:
        dimensions = np.asarray(dimensions, dtype=float)
        if dimensions.shape != (3,) or not np.isfinite(dimensions).all() or np.any(dimensions <= 0):
            raise ValueError("geometry.dimensions_mm must contain three finite positive lengths")
        index = "xyz".index(axis)
        height = float(dimensions[index]) if height is None else height
        area = float(np.prod(np.delete(dimensions, index))) if area is None else area
    return height, area


def normalize_history(history: Mapping) -> dict[str, np.ndarray]:
    """Validate histories without replacing missing solver quantities with zeros."""
    required = ("time_s", "contact_force_n", "platen_displacement_mm")
    for key in required:
        if key not in history or history[key] is None:
            raise ValueError(f"Missing required history: {key}")
    arrays = {k: np.asarray(v, dtype=float) for k, v in history.items() if v is not None}
    n = len(arrays["time_s"])
    if n < 2 or any(a.shape != (n,) for a in arrays.values()):
        raise ValueError("History columns must be aligned one-dimensional arrays with at least two samples")
    if any(not np.isfinite(a).all() for a in arrays.values()):
        raise ValueError("History contains nonfinite values")
    if not np.all(np.diff(arrays["time_s"]) > 0):
        raise ValueError("History time must increase strictly")
    return arrays


def _trapz(y, x) -> float:
    return float(np.sum((y[:-1] + y[1:]) * np.diff(x) / 2))


def analyze_history(history: Mapping, metadata: Mapping | None = None) -> dict:
    """Return JSON-compatible metrics, traces, and explicit numerical quality flags.

    Passing numerical checks is not experimental validation. Force-displacement
    work is signed mechanical work, not automatically dissipated energy. Modulus
    is specimen engineering stress/strain slope over 2–5% compression. Work to
    50% is reported only when the recorded loading path reaches that strain.
    """
    h = normalize_history(history)
    meta = dict(metadata or {})
    height, area = _loaded_dimensions(meta)
    test_type = meta.get("test_type", "impact")
    if test_type not in ("impact", "compression"):
        raise ValueError("test_type must be impact or compression")
    t, f, d = (h[k] for k in ("time_s", "contact_force_n", "platen_displacement_mm"))
    increments = (f[:-1] + f[1:]) * np.diff(d) * 0.0005
    work = np.r_[0.0, np.cumsum(increments)]
    metrics = {
        "peak_contact_force_n": float(np.max(f)),
        "peak_force_time_s": float(t[np.argmax(f)]),
        "maximum_compression_mm": float(max(0.0, np.max(d))),
        "contact_impulse_ns": _trapz(f, t),
        "net_contact_work_j": float(work[-1]),
        "positive_loading_work_j": float(np.sum(increments[np.diff(d) > 0])),
        "final_platen_displacement_mm": float(d[-1]),
        "peak_internal_energy_j": None,
        "restitution_coefficient_at_end": None,
        "initial_impactor_kinetic_energy_j": None,
        "final_impactor_kinetic_energy_j": None,
        "impactor_kinetic_energy_loss_j": None,
        "positive_loading_work_per_mass_j_kg": None,
        "compressive_modulus_mpa_2_to_5_percent": None,
        "work_to_50_percent_j": None,
        "work_to_50_percent_per_mass_j_kg": None,
        "work_to_50_percent_per_volume_j_mm3": None,
        "terminal_engineering_strain": None,
        "peak_engineering_stress_mpa": None,
        "initial_stiffness_n_mm_2_to_5_percent": None,
        "work_to_current_strain_limit_j": None,
        "work_to_current_strain_limit_per_mass_j_kg": None,
        "work_to_current_strain_limit_per_volume_j_mm3": None,
    }
    energies = {
        key: {"initial": float(h[key][0]), "final": float(h[key][-1]), "maximum": float(np.max(h[key]))}
        if key in h else None for key in ENERGY_COLUMNS
    }
    if "internal_energy_j" in h:
        metrics["peak_internal_energy_j"] = float(np.max(h["internal_energy_j"]))
    specimen_mass = meta.get("mass_kg")
    if specimen_mass and float(specimen_mass) > 0:
        metrics["positive_loading_work_per_mass_j_kg"] = metrics["positive_loading_work_j"] / float(specimen_mass)
    if test_type == "impact" and "platen_velocity_mm_s" in h:
        v = h["platen_velocity_mm_s"]
        if v[0] > 0 and v[-1] < 0 and f[-1] <= max(float(np.max(f)) * 0.01, 1e-9):
            metrics["restitution_coefficient_at_end"] = float(-v[-1] / v[0])
    if test_type == "impact":
        impactor_ke = h.get("impactor_kinetic_energy_j")
        if impactor_ke is None and meta.get("impactor_mass_kg") and "platen_velocity_mm_s" in h:
            impactor_ke = float(meta["impactor_mass_kg"]) * (h["platen_velocity_mm_s"] / 1000) ** 2 / 2
        if impactor_ke is not None:
            metrics["initial_impactor_kinetic_energy_j"] = float(impactor_ke[0])
            metrics["final_impactor_kinetic_energy_j"] = float(impactor_ke[-1])
            metrics["impactor_kinetic_energy_loss_j"] = float(impactor_ke[0] - impactor_ke[-1])

    checks = []

    def check(name, value=None, passed=None, detail=""):
        checks.append({"name": name, "value": value,
                       "status": "unavailable" if passed is None else "passed" if passed else "failed",
                       "detail": detail})

    check("solver_completed", passed=meta.get("solver_completed"), detail="Successful solver termination is required")
    for key in ("geometry_quality", "convergence"):
        datum = meta.get(key)
        passed = datum.get("passed") if isinstance(datum, Mapping) else None
        check(key, value=datum, passed=passed, detail="Requires recorded independent verification")

    traces = {"contact_work_j": work.tolist()}
    terms = meta.get("energy_balance_terms", ["accounted_balance_energy_j"] if "accounted_balance_energy_j" in h
                     else ["kinetic_energy_j", "internal_energy_j"])
    if not terms or len(set(terms)) != len(terms) or any(k not in ENERGY_COLUMNS or k == "external_work_j" for k in terms):
        raise ValueError("energy_balance_terms must name unique, non-overlapping stored-energy columns")
    if all(k in h for k in terms) and "external_work_j" in h:
        stored = np.sum([h[k] for k in terms], axis=0)
        initial = float(meta.get("initial_energy_j", stored[0]))
        supplied_work = h["external_work_j"] - h["external_work_j"][0]
        residual = stored - initial - supplied_work
        reference = max(abs(initial), float(np.max(np.abs(supplied_work))), 1e-12)
        error = float(np.max(np.abs(residual)) / reference)
        traces["energy_balance_residual_j"] = residual.tolist()
        check("energy_balance_relative_error", error, error <= 0.05,
              "max |stored − initial − external work| / max(initial energy, supplied work); limit 5%; terms: " + ", ".join(terms))
    else:
        check("energy_balance_relative_error", detail="Missing global stored energy or signed external work; balance cannot be established")

    artificial_terms = [k for k in ("artificial_energy_j", "part_artificial_energy_j") if k in h]
    if artificial_terms and "internal_energy_j" in h:
        reference = max(float(np.max(np.abs(h["internal_energy_j"]))), 1e-12)
        ratio = max(float(np.max(np.abs(h[k]))) for k in artificial_terms) / reference
        check("artificial_to_peak_internal_energy", ratio, ratio <= 0.05,
              "Conservative screen: max absolute global OR specimen-part artificial/hourglass energy / peak internal energy ≤ 5%; both outputs remain distinct; not a mesh convergence proof")
    else:
        check("artificial_to_peak_internal_energy", detail="Solver has not supplied a separate artificial-energy history")

    if test_type == "impact":
        mass = meta.get("impactor_mass_kg")
        if mass and "platen_velocity_mm_s" in h and len(t) >= 3:
            v = h["platen_velocity_mm_s"]
            gravity = meta.get("gravity_mm_s2", 9810.0) if meta.get("gravity_enabled", False) else 0.0
            inertial_force = float(mass) * (gravity - np.gradient(v, t)) / 1000
            active = f > max(float(np.max(f)) * 0.05, 1e-9)
            active[[0, -1]] = False
            traces["inertial_force_crosscheck_n"] = inertial_force.tolist()
            if np.count_nonzero(active) >= 3:
                error = float(np.sqrt(np.mean((inertial_force[active] - f[active]) ** 2)) / max(float(np.max(f)), 1e-12))
                check("force_acceleration_nrmse", error, error <= 0.15,
                      "m(g − dv/dt) versus contact resultant; excludes endpoints and <5% peak force; limit 15%; differentiation is sampling-sensitive")
            else:
                check("force_acceleration_nrmse", detail="Too few samples within resolved contact")
        else:
            check("force_acceleration_nrmse", detail="Requires impactor mass and velocity history")

    if test_type == "compression":
        monotonic = bool(np.all(np.diff(d) >= -1e-8))
        check("monotonic_loading", passed=monotonic, detail="Compression analysis assumes a monotonic loading path")
        if "kinetic_energy_j" in h and "internal_energy_j" in h:
            ie = h["internal_energy_j"]
            if "part_kinetic_energy_j" in h and "rotation_energy_j" in h:
                ke = h["part_kinetic_energy_j"] + h["rotation_energy_j"]
                source = "Specimen-part KE + global rotational energy (only specimen rotates in this guided-plane fixture); prescribed platen translational KE excluded"
            else:
                ke = h["kinetic_energy_j"]
                source = "Conservative global KE fallback (includes prescribed platen kinetic energy; specimen-part KE/rotational split unavailable)"
            active = ie > max(float(np.max(ie)) * 0.01, 1e-12)
            if np.any(active):
                ratio = float(np.max(ke[active] / ie[active]))
                check("quasi_static_max_kinetic_internal_ratio", ratio, ratio <= 0.05,
                      source + "; time-matched KE/IE ≤ 5%; startup below 1% peak IE excluded. Rate/contact convergence is also required")
            else:
                check("quasi_static_max_kinetic_internal_ratio", detail="No resolved internal energy")
        else:
            check("quasi_static_max_kinetic_internal_ratio", detail="Requires global kinetic and internal energies")
        if height and area and float(height) > 0 and float(area) > 0 and monotonic:
            strain = d / float(height)
            metrics["terminal_engineering_strain"] = float(strain[-1])
            metrics["peak_engineering_stress_mpa"] = float(np.max(f) / float(area))
            region = (strain > 0.02) & (strain < 0.05)
            if strain[0] <= 0.02 and strain[-1] >= 0.05 and np.count_nonzero(region) >= 1:
                fit_strain = np.r_[0.02, strain[region], 0.05]
                fit_force = np.r_[np.interp(0.02, strain, f), f[region], np.interp(0.05, strain, f)]
                modulus = float(np.polyfit(fit_strain, fit_force / float(area), 1)[0])
                metrics["compressive_modulus_mpa_2_to_5_percent"] = modulus
                metrics["initial_stiffness_n_mm_2_to_5_percent"] = modulus * float(area) / float(height)
            if d[0] <= 0 and d[-1] > 0:
                positive = d > 0
                path = np.r_[0, d[positive]]
                load = np.r_[np.interp(0, d, f), f[positive]]
                current_work = _trapz(load, path) / 1000
                metrics["work_to_current_strain_limit_j"] = current_work
                metrics["work_to_current_strain_limit_per_volume_j_mm3"] = current_work / (float(area) * float(height))
                if specimen_mass and float(specimen_mass) > 0:
                    metrics["work_to_current_strain_limit_per_mass_j_kg"] = current_work / float(specimen_mass)
            if d[0] <= 0 and strain[-1] >= 0.5:
                limit = float(height) * 0.5
                interior = (d > 0) & (d < limit)
                path = np.r_[0, d[interior], limit]
                load = np.r_[np.interp(0, d, f), f[interior], np.interp(limit, d, f)]
                energy = _trapz(load, path) / 1000
                metrics["work_to_50_percent_j"] = energy
                metrics["work_to_50_percent_per_volume_j_mm3"] = energy / (float(area) * float(height))
                specimen_mass = meta.get("mass_kg")
                if specimen_mass and float(specimen_mass) > 0:
                    metrics["work_to_50_percent_per_mass_j_kg"] = energy / float(specimen_mass)

    statuses = [c["status"] for c in checks]
    status = "checks_failed" if "failed" in statuses else "checks_incomplete" if "unavailable" in statuses else "checks_passed"
    return {"test_type": test_type, "numerical_status": status,
            "experimental_validation": "not established by simulation",
            "metrics": metrics, "energies": energies, "checks": checks, "traces": traces,
            "notes": ["Material parameters are assumed unless linked to calibration measurements.",
                      "Contact work and peak internal energy are not dissipated energy.",
                      "Impactor kinetic-energy loss can transfer into recoverable specimen energy; it is not a dissipation partition.",
                      "Final platen position is not permanent specimen deformation unless an unloaded equilibrium state is demonstrated.",
                      "Passing screening thresholds does not establish convergence or agreement with physical tests."]}
