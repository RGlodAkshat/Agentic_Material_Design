"""Independent elastic compression, impact, and shell-bending solver benchmarks.

A fully integrated elastic cube checks physical units, rigid-plane contact,
Poisson expansion, loading work and rebound. A slender DKT18 cantilever checks
elastic shell bending against its beam limit. Neither establishes Gyroid mesh
convergence, plasticity, crushing, fracture, or agreement with printed specimens.
"""
from __future__ import annotations

import csv
import json
import math
from pathlib import Path

import numpy as np

from .deck import _f, _i


NAME = "elastic_cube"
SPECIFICATION = {
    "youngs_modulus_mpa": 3000.0, "poissons_ratio": 0.36,
    "density_kg_m3": 1240.0, "cube_length_mm": 10.0,
    "compression_mm": 0.1, "loading_duration_s": 0.02,
    "hold_duration_s": 0.005, "platen_mass_kg": 1.0, "time_step_scale": 0.2,
}

IMPACT_NAME = "elastic_impact"
IMPACT_SPECIFICATION = {
    **{k: v for k, v in SPECIFICATION.items()
       if k not in ("compression_mm", "loading_duration_s", "hold_duration_s")},
    "initial_velocity_mm_s": 100.0, "initial_gap_mm": 0.005, "duration_s": 0.0015, "time_step_scale": 0.1,
}


def _specification(defaults, specification):
    """Resolve partial reference-case overrides without mutating shared defaults."""
    supplied = {} if specification is None else dict(specification)
    if supplied.keys() - defaults.keys():
        raise ValueError(f"Unknown benchmark parameters: {sorted(supplied.keys() - defaults.keys())}")
    p = {**defaults, **supplied}
    for key, value in p.items():
        if not isinstance(value, (int, float)) or isinstance(value, bool) or not math.isfinite(value):
            raise ValueError(f"Benchmark {key} must be finite and numeric")
        if key == "poissons_ratio":
            if not -1 < value < 0.5:
                raise ValueError("Benchmark poissons_ratio must lie between -1 and 0.5")
        elif key == "initial_gap_mm" and value == 0:
            continue
        elif value <= 0:
            raise ValueError(f"Benchmark {key} must be positive")
        if key.endswith("_cells") and (not isinstance(value, int) or value < 1):
            raise ValueError(f"Benchmark {key} must be a positive integer")
    if p["time_step_scale"] > 0.9:
        raise ValueError("Benchmark time_step_scale must not exceed 0.9")
    return p


def _check_reference_scope(p, kind):
    """Keep each approximate analytical oracle inside its declared regime."""
    if kind == "compression" and p["compression_mm"] / p["cube_length_mm"] > .01:
        raise ValueError("Elastic cube reference requires at most 1% compression")
    if kind == "impact":
        ratio = p["density_kg_m3"] * p["cube_length_mm"]**3 * 1e-9 / p["platen_mass_kg"]
        omega = math.sqrt(p["youngs_modulus_mpa"] * p["cube_length_mm"] / (p["platen_mass_kg"] / 1000))
        if ratio > .002 or p["initial_velocity_mm_s"] / omega / p["cube_length_mm"] > .01:
            raise ValueError("Spring reference requires cube mass <=0.2% of impactor and compression <=1%")
    if kind == "shell" and (p["thickness_mm"] / p["length_mm"] > .02
                            or p["width_mm"] / p["length_mm"] > .1
                            or p["tip_displacement_mm"] / p["length_mm"] > .01):
        raise ValueError("Shell beam reference requires a slender, narrow strip with small displacement")


def _elastic_material(p):
    """Use the production material exporter for these independent elastic coupons."""
    from .deck import write_material
    return write_material({"name": "Linear elastic analytical reference", "model": "linear_elastic",
                           **{key: p[key] for key in ("youngs_modulus_mpa", "poissons_ratio", "density_kg_m3")}})


def _write_cube_benchmark(directory, *, impact=False, specification=None):
    """Shared cube fixture; free inertial impact or prescribed compression."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    p = _specification(IMPACT_SPECIFICATION if impact else SPECIFICATION, specification)
    _check_reference_scope(p, "impact" if impact else "compression")
    name = IMPACT_NAME if impact else NAME
    length = p["cube_length_mm"]
    height = length + p.get("initial_gap_mm", 0)
    initial_speed = p.get("initial_velocity_mm_s", 0)
    duration = p["duration_s"] if impact else p["loading_duration_s"] + p["hold_duration_s"]
    text = "#RADIOSS STARTER\n/BEGIN\n" + name + "\n" + _i(2026, 0)
    text += f"{'Mg':>20}{'mm':>20}{'s':>20}\n" * 2
    text += "/TITLE\nElastic cube: analytical uniaxial force/work benchmark\n"
    text += _elastic_material(p)
    text += "/PROP/SOLID/1\nHA8 fully integrated, small-strain elastic benchmark\n"
    # Eight integration points, small strain: the reference F=EA*d/L is exact.
    text += _i(14, 1, 0, 3, 0, 222, 0, 0)[:-1] + _f(0)
    text += _f(1e-20, 1e-20, 0, 0, 0)  # Effectively zero bulk viscosity.
    text += _f(0, 0, 0, 0, 0) + _i(0, 0, 0)
    text += "/PART/1\nElastic cube\n" + _i(1, 1)
    points = np.array([[0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0],
                       [0, 0, 1], [1, 0, 1], [1, 1, 1], [0, 1, 1]], dtype=float) * length
    text += "/NODE\n" + "".join(_i(n)[:-1] + _f(*point) for n, point in enumerate(points, 1))
    text += _i(9)[:-1] + _f(length / 2, length / 2, height)
    text += "/BRICK/1\n" + _i(1, *range(1, 9))
    text += "/GRNOD/NODE/1\nBottom contact nodes\n" + _i(1, 2, 3, 4)
    text += "/GRNOD/NODE/2\nTop contact nodes\n" + _i(5, 6, 7, 8)
    text += "/GRNOD/NODE/3\nGuided platen reference\n" + _i(9)
    text += "/GRNOD/NODE/4\nLateral translation anchor\n" + _i(1)
    text += "/GRNOD/NODE/5\nRotation anchor on Y=0 edge\n" + _i(2)
    text += "/BCS/1\nPlaten axis guide\n   110 111" + _i(0, 3)
    text += "/BCS/2\nRemove lateral rigid translation\n   110 000" + _i(0, 4)
    text += "/BCS/3\nRemove rigid rotation about Z\n   010 000" + _i(0, 5)
    text += "/RWALL/PLANE/1\nFrictionless support\n" + _i(0, 0, 1, 0)
    text += _f(0, 0, 0, 0)[:-1] + _i(0) + _f(0, 0, 0) + _f(0, 0, 1)
    text += "/RWALL/PLANE/2\nFrictionless moving platen\n" + _i(9, 0, 2, 0)
    text += _f(0, 0, 0, 0)[:-1] + _i(0)
    text += _f(p["platen_mass_kg"] / 1000, 0, 0, -initial_speed) + _f(length / 2, length / 2, height - 1)
    if not impact:
        loading = p["loading_duration_s"]
        text += "/IMPVEL/1\nSmooth prescribed compression\n" + _i(1)[:-1] + f"{'Z':>10}" + _i(0, 0, 3, 0, 0)
        text += _f(1, 1, 0, 0) + "/FUNCT/1\nVelocity with exact displacement integral\n"
        times = np.linspace(0, loading, 201)
        s = times / loading
        speed = -30 * s**2 * (1 - s)**2
        speed *= p["compression_mm"] / -np.trapezoid(speed, times)
        text += "".join(_f(t, v) for t, v in zip(times, speed)) + _f(duration, 0)
    text += "/TH/PART/1\nCube\nIE        KE        HE        MASS      \n" + _i(1)
    text += "/TH/NODE/2\nPlaten\nDZ        VZ        AZ        \n" + _i(9, 0)[:-1] + "top_platen\n"
    # Separate histories make top and bottom resultants unambiguous.
    text += "/TH/RWALL/3\nTop wall\nFNZ       \n" + _i(2)
    text += "/TH/RWALL/4\nBottom wall\nFNZ       \n" + _i(1) + "/END\n"
    (directory / f"{name}_0000.rad").write_text(text)
    engine = f"/RUN/{name}/1\n" + _f(duration)
    engine += "/VERS/2026\n/PRINT/-1000\n/DT/BRICK/STOP\n" + _f(p["time_step_scale"], 0)
    engine += "/TFILE/4\n" + _f(duration / 1000) + "/TH/VERS/2021\n/TH/TITLE\n"
    engine += "/ANIM/DT\n" + _f(0, duration / 10)
    engine += "/ANIM/VECT/DISP\n/ANIM/BRICK/VONM\n"
    (directory / f"{name}_0001.rad").write_text(engine)
    return dict(p)


def write_elastic_benchmark(directory, specification=None):
    """Write the fixed frictionless displacement-controlled elastic benchmark."""
    return _write_cube_benchmark(directory, specification=specification)


def write_impact_benchmark(directory, specification=None):
    """Write the fixed free-moving mass striking the elastic cube."""
    return _write_cube_benchmark(directory, impact=True, specification=specification)


def read_benchmark_csv(path):
    """Read actual converter output; trim padded titles and trailing CSV cells."""
    with Path(path).open(newline="") as source:
        reader = csv.reader(source)
        native_headings = next(reader)
        if any(char in heading for heading in native_headings for char in ("\x04", "\x1e")):
            raise ValueError("Unnormalized EOT/RS defect: normalize native history before treating impulses as forces")
        headings = [h.strip() for h in native_headings]
        while headings and not headings[-1]:
            headings.pop()
        rows = []
        for row in reader:
            if not row or not any(value.strip() for value in row):
                continue
            values = [float(value) for value in row[:len(headings)]]
            if len(values) != len(headings):
                raise ValueError("Incomplete benchmark history row")
            rows.append(values)
    values = np.asarray(rows, dtype=float)
    if values.ndim != 2 or len(values) < 3 or not np.isfinite(values).all():
        raise ValueError("Benchmark requires finite, resolved solver history")
    if len(set(headings)) != len(headings):
        raise ValueError("Ambiguous duplicate benchmark history columns")
    return dict(zip(headings, values.T))


def _column(history, ending, *, containing=None):
    matches = [v for k, v in history.items() if k.rstrip().endswith(ending)
               and (containing is None or containing.lower() in k.lower())]
    if len(matches) != 1:
        raise ValueError(f"Expected one column ending {ending!r}, containing {containing!r}")
    return matches[0]


def analyze_elastic_benchmark(history, specification=None):
    """Compare finite-element force and work with a separate analytical solution."""
    p = _specification(SPECIFICATION, specification)
    _check_reference_scope(p, "compression")
    t = history["time"]
    displacement = -_column(history, "DZ")
    force = _column(history, "FNZ", containing="Top")
    # On the downward-facing moving wall, positive Z reaction resists loading.
    if np.mean(force[t >= p["loading_duration_s"]]) < 0:
        force = -force
    if not np.all(np.diff(t) > 0):
        raise ValueError("Benchmark history time must strictly increase")
    stiffness = p["youngs_modulus_mpa"] * p["cube_length_mm"]
    active = (displacement >= p["compression_mm"] * 0.2) & (displacement <= p["compression_mm"] * 0.8)
    if active.sum() < 3:
        raise ValueError("Benchmark has insufficient resolved loading samples")
    slope = float(np.polyfit(displacement[active], force[active], 1)[0])
    hold = t >= p["loading_duration_s"] + p["hold_duration_s"] / 2
    if hold.sum() < 3:
        raise ValueError("Benchmark has no resolved final hold interval")
    final_force = float(np.mean(force[hold]))
    reference_force = stiffness * p["compression_mm"]
    reference_work_j = 0.5 * stiffness * p["compression_mm"] ** 2 / 1000
    contact_work_j = float(np.trapezoid(force, displacement) / 1000)
    internal_work_j = float(np.mean(history["INTERNAL ENERGY"][hold]) / 1000)
    stored = sum(history[k] for k in ("INTERNAL ENERGY", "KINETIC ENERGY", "ROTATION ENERGY",
                                      "CONTACT ENERGY", "HOURGLASS ENERGY")) / 1000
    external = history["EXTERNAL WORK"] / 1000
    residual = stored - stored[0] - (external - external[0])
    balance_error = float(np.max(np.abs(residual)) / reference_work_j)
    metrics = {
        "analytical_stiffness_n_mm": stiffness, "measured_stiffness_n_mm": slope,
        "analytical_final_force_n": reference_force, "measured_final_force_n": final_force,
        "analytical_work_j": reference_work_j, "measured_contact_work_j": contact_work_j,
        "measured_internal_energy_j": internal_work_j,
        "final_displacement_mm": float(displacement[-1]),
        "stiffness_relative_error": abs(slope / stiffness - 1),
        "force_relative_error": abs(final_force / reference_force - 1),
        "contact_work_relative_error": abs(contact_work_j / reference_work_j - 1),
        "internal_energy_relative_error": abs(internal_work_j / reference_work_j - 1),
        "energy_balance_relative_error": balance_error,
    }
    limits = {"stiffness_relative_error": 0.03, "force_relative_error": 0.03,
              "contact_work_relative_error": 0.03, "internal_energy_relative_error": 0.03,
              "energy_balance_relative_error": 0.01}
    checks = {key: {"value": metrics[key], "limit": limit, "passed": metrics[key] <= limit}
              for key, limit in limits.items()}
    requested_end = p["loading_duration_s"] + p["hold_duration_s"]
    checks["requested_end_time"] = {"value": float(t[-1]), "expected": requested_end,
                                    "passed": bool(abs(t[-1] - requested_end) <= 2 * np.max(np.diff(t)))}
    checks["prescribed_displacement"] = {"value": metrics["final_displacement_mm"],
                                           "expected": p["compression_mm"],
                                           "passed": bool(abs(displacement[-1] / p["compression_mm"] - 1) <= 0.001)}
    return {"benchmark": "frictionless_linear_elastic_cube", "passed": all(c["passed"] for c in checks.values()),
            "specification": p, "metrics": metrics, "checks": checks,
            "scope": "Units, elastic axial mechanics, rigid-wall force conversion, motion and energy accounting",
            "limitations": "Does not validate Gyroid shells, plasticity, self-contact, fracture or printed PLA",
            "experimental_validation": False}


def analyze_impact_benchmark(history, specification=None):
    """Compare a real continuum impact with its lightweight elastic-spring limit.

    The cube's distributed mass must remain small compared with the impactor.
    The lumped spring solution is a useful approximation, not an exact continuum oracle.
    A 3% allowance covers wave propagation and sampled force differentiation.
    Contact duration uses the interval above 1% of peak force in both solutions.
    """
    p = _specification(IMPACT_SPECIFICATION, specification)
    _check_reference_scope(p, "impact")
    t = history["time"]
    if not np.all(np.diff(t) > 0):
        raise ValueError("Benchmark history time must strictly increase")
    displacement = -_column(history, "DZ") - p["initial_gap_mm"]
    velocity = -_column(history, "VZ")
    force = _column(history, "FNZ", containing="Top")
    if np.trapezoid(force, t) < 0:
        force = -force
    k = p["youngs_modulus_mpa"] * p["cube_length_mm"]
    omega = np.sqrt(k / (p["platen_mass_kg"] / 1000))
    expected_peak = k * p["initial_velocity_mm_s"] / omega
    expected_compression = p["initial_velocity_mm_s"] / omega
    expected_contact_duration = np.pi / omega
    expected_active_duration = (np.pi - 2 * np.arcsin(0.01)) / omega
    initial_energy = 0.5 * p["platen_mass_kg"] * (p["initial_velocity_mm_s"] / 1000)**2
    active = np.flatnonzero(force > np.max(force) * 0.01)
    if len(active) < 10:
        raise ValueError("Impact benchmark has insufficient resolved contact samples")
    actual_duration = float(t[active[-1]] - t[active[0]])
    stored = sum(history[key] for key in ("INTERNAL ENERGY", "KINETIC ENERGY", "ROTATION ENERGY",
                                         "CONTACT ENERGY", "HOURGLASS ENERGY")) / 1000
    external = history["EXTERNAL WORK"] / 1000
    residual = stored - initial_energy - (external - external[0])
    metrics = {
        "analytical_peak_force_n": float(expected_peak), "measured_peak_force_n": float(np.max(force)),
        "analytical_maximum_compression_mm": float(expected_compression),
        "measured_maximum_compression_mm": float(np.max(displacement)),
        "analytical_contact_duration_s": float(expected_contact_duration),
        "analytical_duration_above_1_percent_peak_s": float(expected_active_duration),
        "measured_duration_above_1_percent_peak_s": actual_duration,
        "analytical_contact_impulse_ns": 2 * p["platen_mass_kg"] * p["initial_velocity_mm_s"] / 1000,
        "measured_contact_impulse_ns": float(np.trapezoid(force, t)),
        "measured_restitution_coefficient": float(-velocity[-1] / velocity[0]),
        "analytical_initial_energy_j": initial_energy,
        "measured_initial_global_kinetic_energy_j": float(history["KINETIC ENERGY"][0] / 1000),
        "measured_peak_internal_energy_j": float(np.max(history["INTERNAL ENERGY"]) / 1000),
        "measured_final_impactor_kinetic_energy_j": float(p["platen_mass_kg"] * (velocity[-1] / 1000)**2 / 2),
        "maximum_energy_balance_relative_error": float(np.max(np.abs(residual)) / initial_energy),
        "maximum_external_work_fraction": float(np.max(np.abs(external - external[0])) / initial_energy),
        "cube_to_impactor_mass_ratio": p["density_kg_m3"] * p["cube_length_mm"]**3 * 1e-9 / p["platen_mass_kg"],
    }
    comparisons = {
        "peak_force": (metrics["measured_peak_force_n"], expected_peak),
        "maximum_compression": (metrics["measured_maximum_compression_mm"], expected_compression),
        "contact_duration": (actual_duration, expected_active_duration),
        "impulse": (metrics["measured_contact_impulse_ns"], metrics["analytical_contact_impulse_ns"]),
        "restitution": (metrics["measured_restitution_coefficient"], 1.0),
        "initial_global_kinetic_energy": (metrics["measured_initial_global_kinetic_energy_j"], initial_energy),
        "peak_internal_energy": (metrics["measured_peak_internal_energy_j"], initial_energy),
    }
    checks = {key: {"measured": float(measured), "expected": float(expected),
                    "relative_error": float(abs(measured / expected - 1)), "limit": 0.03,
                    "passed": bool(abs(measured / expected - 1) <= 0.03)}
              for key, (measured, expected) in comparisons.items()}
    checks["energy_balance"] = {"value": metrics["maximum_energy_balance_relative_error"], "limit": 0.01,
                                "passed": metrics["maximum_energy_balance_relative_error"] <= 0.01}
    checks["external_work_negligible"] = {"value": metrics["maximum_external_work_fraction"], "limit": 0.01,
                                          "passed": metrics["maximum_external_work_fraction"] <= 0.01}
    checks["requested_end_time"] = {"value": float(t[-1]), "expected": p["duration_s"],
                                    "passed": bool(abs(t[-1] - p["duration_s"]) <= 2 * np.max(np.diff(t)))}
    checks["separated_rebound"] = {"passed": bool(velocity[-1] < 0 and displacement[-1] < 0
                                                  and abs(force[-1]) < expected_peak * 0.01)}
    return {"benchmark": "free_impactor_on_linear_elastic_cube", "passed": all(c["passed"] for c in checks.values()),
            "specification": p, "metrics": metrics, "checks": checks,
            "scope": "Free massive rigid-wall motion, contact force/impulse, rebound, timing and energy accounting",
            "limitations": "Lumped spring comparison neglects the cube's small distributed mass; no Gyroid shell or plasticity validation",
            "experimental_validation": False,
            "history": {"time_s": t.tolist(), "force_n": force.tolist(),
                        "compression_mm": displacement.tolist(), "velocity_mm_s": velocity.tolist(),
                        "global_energy_balance_residual_j": residual.tolist()}}


def _run_benchmark(solver, output_dir, *, impact=False, specification=None):
    directory = Path(output_dir).resolve()
    if directory.exists() and any(directory.iterdir()):
        raise FileExistsError(f"Benchmark output directory is not empty: {directory}")
    specification = _write_cube_benchmark(directory, impact=impact, specification=specification)
    csv_path, frames, provenance = solver.solve(directory, IMPACT_NAME if impact else NAME)
    analyze = analyze_impact_benchmark if impact else analyze_elastic_benchmark
    result = analyze(read_benchmark_csv(csv_path), specification)
    result["solver"] = provenance
    result["raw_history"] = csv_path.name
    result["animation_frame_count"] = len(frames)
    (directory / "benchmark.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


def run_elastic_benchmark(solver, output_dir, specification=None):
    """Execute the compression benchmark and retain all raw solver evidence."""
    return _run_benchmark(solver, output_dir, specification=specification)


def run_impact_benchmark(solver, output_dir, specification=None):
    """Execute the free-impact benchmark and retain all raw solver evidence."""
    return _run_benchmark(solver, output_dir, impact=True, specification=specification)


SHELL_NAME = "shell_cantilever"
SHELL_SPECIFICATION = {
    "youngs_modulus_mpa": 3000.0, "poissons_ratio": 0.36, "density_kg_m3": 1240.0,
    "length_mm": 20.0, "width_mm": 1.0, "thickness_mm": 0.25,
    "tip_displacement_mm": 0.1, "loading_duration_s": 0.06, "hold_duration_s": 0.015,
    "longitudinal_cells": 8, "width_cells": 2, "time_step_scale": 0.3,
}


def write_shell_benchmark(directory, specification=None):
    """Write a slender clamped strip using the Gyroid's DKT18 formulation."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    p = _specification(SHELL_SPECIFICATION, specification)
    _check_reference_scope(p, "shell")
    duration = p["loading_duration_s"] + p["hold_duration_s"]
    x = np.linspace(0, p["length_mm"], p["longitudinal_cells"] + 1)
    y = np.linspace(0, p["width_mm"], p["width_cells"] + 1)
    points = [[xx, yy, 0] for xx in x for yy in y]
    stride = len(y)
    faces = []
    for i in range(len(x) - 1):
        for j in range(len(y) - 1):
            a = i * stride + j + 1
            faces.extend([[a, a + stride, a + stride + 1], [a, a + stride + 1, a + 1]])
    tip = list(range(len(points) - stride + 1, len(points) + 1))
    text = "#RADIOSS STARTER\n/BEGIN\n" + SHELL_NAME + "\n" + _i(2026, 0)
    text += f"{'Mg':>20}{'mm':>20}{'s':>20}\n" * 2
    text += "/TITLE\nDKT18 slender cantilever versus Euler-Bernoulli beam limit\n"
    text += _elastic_material(p)
    text += "/PROP/SHELL/1\nSame DKT18 shell controls as Gyroid\n"
    text += _i(12, 4, 30, 0)[:-1] + " " * 30 + _i(0)
    text += _f(0, 0, 0, 0, 0.0001)
    text += _i(5)[:-1] + " " * 10 + _f(p["thickness_mm"], 5 / 6, 1)[:-1] + _i(1)
    text += "/PART/1\nCantilever\n" + _i(1, 1)
    text += "/NODE\n" + "".join(_i(n)[:-1] + _f(*point) for n, point in enumerate(points, 1))
    text += "/SH3N/1\n" + "".join(_i(n, *face) for n, face in enumerate(faces, 1))
    text += "/GRNOD/NODE/1\nClamped root\n" + _i(*range(1, stride + 1))
    text += "/GRNOD/NODE/2\nTip\n" + _i(*tip)
    text += "/BCS/1\nClamped root all degrees of freedom\n   111 111" + _i(0, 1)
    text += "/IMPVEL/1\nSmooth downward tip displacement\n" + _i(1)[:-1] + f"{'Z':>10}" + _i(0, 0, 2, 0, 0)
    text += _f(1, 1, 0, 0) + "/FUNCT/1\nPrescribed tip velocity\n"
    times = np.linspace(0, p["loading_duration_s"], 201)
    s = times / p["loading_duration_s"]
    speeds = -30 * s**2 * (1 - s)**2
    speeds *= p["tip_displacement_mm"] / -np.trapezoid(speeds, times)
    text += "".join(_f(t, v) for t, v in zip(times, speeds)) + _f(duration, 0)
    text += "/TH/PART/1\nStrip\nIE        KE        HE        MASS      \n" + _i(1)
    text += "/TH/NODE/2\nTip reactions\nDZ        REACZ     \n"
    text += "".join(_i(n, 0)[:-1] + f"tip_{n}\n" for n in tip) + "/END\n"
    (directory / f"{SHELL_NAME}_0000.rad").write_text(text)
    engine = f"/RUN/{SHELL_NAME}/1\n" + _f(duration)
    engine += "/VERS/2026\n/PRINT/-10000\n/DT\n" + _f(p["time_step_scale"], 0)
    engine += "/TFILE/4\n" + _f(duration / 1500) + "/TH/VERS/2021\n/TH/TITLE\n"
    engine += "/ANIM/DT\n" + _f(0, duration / 10)
    engine += "/ANIM/VECT/DISP\n/ANIM/SHELL/VONM\n"
    (directory / f"{SHELL_NAME}_0001.rad").write_text(engine)
    return dict(p)


def analyze_shell_benchmark(history, specification=None):
    """Check DKT18 bending against the slender-beam approximation (5% limit)."""
    p = _specification(SHELL_SPECIFICATION, specification)
    _check_reference_scope(p, "shell")
    t = history["time"]
    displacement_fields = [values for name, values in history.items() if name.rstrip().endswith("DZ")]
    reaction_fields = [values for name, values in history.items() if name.rstrip().endswith("REACZ")]
    if len(displacement_fields) != p["width_cells"] + 1 or len(reaction_fields) != len(displacement_fields):
        raise ValueError("Shell benchmark lacks complete tip displacement or reaction histories")
    d = -np.mean(displacement_fields, axis=0)
    f = np.sum(reaction_fields, axis=0)
    if np.mean(f[t >= p["loading_duration_s"]]) < 0:
        f = -f
    hold = t >= p["loading_duration_s"] + p["hold_duration_s"] / 2
    if hold.sum() < 3 or not np.all(np.diff(t) > 0):
        raise ValueError("Shell benchmark lacks a resolved final hold interval")
    inertia = p["width_mm"] * p["thickness_mm"]**3 / 12
    k = 3 * p["youngs_modulus_mpa"] * inertia / p["length_mm"]**3
    expected_force = k * p["tip_displacement_mm"]
    expected_work = expected_force * p["tip_displacement_mm"] / 2000
    force = float(np.mean(f[hold]))
    work = float(np.mean(history["INTERNAL ENERGY"][hold]) / 1000)
    stored = sum(history[key] for key in ("INTERNAL ENERGY", "KINETIC ENERGY", "ROTATION ENERGY",
                                         "CONTACT ENERGY", "HOURGLASS ENERGY")) / 1000
    external = history["EXTERNAL WORK"] / 1000
    balance = float(np.max(np.abs(stored - stored[0] - external + external[0])) / expected_work)
    metrics = {"analytical_tip_stiffness_n_mm": k, "analytical_final_force_n": expected_force,
               "measured_final_force_n": force, "measured_final_stiffness_n_mm": force / float(d[-1]),
               "analytical_work_j": expected_work, "measured_internal_energy_j": work,
               "force_relative_error": abs(force / expected_force - 1),
               "internal_energy_relative_error": abs(work / expected_work - 1),
               "energy_balance_relative_error": balance, "final_tip_displacement_mm": float(d[-1])}
    checks = {name: {"value": metrics[name], "limit": limit, "passed": metrics[name] <= limit}
              for name, limit in (("force_relative_error", 0.05), ("internal_energy_relative_error", 0.05),
                                  ("energy_balance_relative_error", 0.01))}
    end = p["loading_duration_s"] + p["hold_duration_s"]
    checks["requested_end_time"] = {"passed": bool(abs(t[-1] - end) <= 2 * np.max(np.diff(t)))}
    checks["prescribed_tip_displacement"] = {"passed": bool(abs(d[-1] / p["tip_displacement_mm"] - 1) <= 0.001)}
    return {"benchmark": "dkt18_slender_cantilever", "passed": all(check["passed"] for check in checks.values()),
            "specification": p, "metrics": metrics, "checks": checks,
            "scope": "Elastic DKT18 shell bending, rotational degrees of freedom, clamped boundary and reaction-force conversion",
            "limitations": "Euler-Bernoulli beam limit approximates this narrow shell strip; no plasticity, contact or Gyroid convergence proof",
            "experimental_validation": False}


def run_shell_benchmark(solver, output_dir, specification=None):
    """Execute the DKT18 cantilever comparison and preserve actual solver output."""
    directory = Path(output_dir).resolve()
    if directory.exists() and any(directory.iterdir()):
        raise FileExistsError(f"Benchmark output directory is not empty: {directory}")
    p = write_shell_benchmark(directory, specification=specification)
    csv_path, frames, execution = solver.solve(directory, SHELL_NAME)
    result = analyze_shell_benchmark(read_benchmark_csv(csv_path), p)
    result.update({"solver": execution, "raw_history": csv_path.name, "animation_frame_count": len(frames)})
    (directory / "benchmark.json").write_text(json.dumps(result, indent=2) + "\n")
    return result
