"""Four bounded solver jobs with independent elastic analytical references.

These coupon cases exercise material and loading parameters through the shared
production material exporter. They establish numerical reference checks, not
experimental material calibration or accuracy of arbitrary porous structures.
"""
from __future__ import annotations

import json
from pathlib import Path

from .benchmarks import (
    IMPACT_SPECIFICATION, SHELL_SPECIFICATION, SPECIFICATION,
    _check_reference_scope, _specification,
    run_elastic_benchmark, run_impact_benchmark, run_shell_benchmark,
)


CASES = (
    {"id": "compression_soft_8mm", "kind": "compression",
     "specification": {"youngs_modulus_mpa": 1100.0, "poissons_ratio": .30, "density_kg_m3": 1050.0,
                       "cube_length_mm": 8.0, "compression_mm": .04,
                       "loading_duration_s": .012, "hold_duration_s": .003}},
    {"id": "compression_stiff_12mm", "kind": "compression",
     "specification": {"youngs_modulus_mpa": 2600.0, "poissons_ratio": .34, "density_kg_m3": 1180.0,
                       "cube_length_mm": 12.0, "compression_mm": .06,
                       "loading_duration_s": .012, "hold_duration_s": .003}},
    {"id": "impact_6mm_075kg", "kind": "impact",
     "specification": {"youngs_modulus_mpa": 1800.0, "poissons_ratio": .32, "density_kg_m3": 1150.0,
                       "cube_length_mm": 6.0, "platen_mass_kg": .75, "initial_velocity_mm_s": 80.0,
                       "initial_gap_mm": .003, "duration_s": .0016}},
    {"id": "shell_bending_12mm", "kind": "shell",
     "specification": {"youngs_modulus_mpa": 2200.0, "poissons_ratio": .30, "density_kg_m3": 1150.0,
                       "length_mm": 12.0, "width_mm": .6, "thickness_mm": .15,
                       "tip_displacement_mm": .04, "loading_duration_s": .03, "hold_duration_s": .01}},
)


def run_reference_suite(solver, output_dir):
    """Execute each fixed case once, preserving progress and failures in suite.json.

    There are exactly four planned solver jobs, with no retries, parameter search,
    or sensitivity reruns. A numerical check failure is retained and does not stop
    the remaining jobs. Tool failures remain explicitly failed cases.
    """
    directory = Path(output_dir).resolve()
    if directory.exists() and any(directory.iterdir()):
        raise FileExistsError(f"Reference suite output directory is not empty: {directory}")
    runners = {"compression": (run_elastic_benchmark, SPECIFICATION),
               "impact": (run_impact_benchmark, IMPACT_SPECIFICATION),
               "shell": (run_shell_benchmark, SHELL_SPECIFICATION)}
    cases = []
    for case in CASES:
        p = _specification(runners[case["kind"]][1], case["specification"])
        _check_reference_scope(p, case["kind"])
        cases.append({"id": case["id"], "kind": case["kind"], "relative_output_directory": case["id"],
                      "material_model": "linear_elastic", "specification": p, "status": "pending"})
    directory.mkdir(parents=True, exist_ok=True)
    suite = {"suite": "four_parameterized_elastic_references", "passed": None,
             "planned_solver_jobs": len(cases), "attempted_case_jobs": 0, "completed_solver_jobs": 0,
             "cases": cases, "experimental_validation": False,
             "scope": "Two elastic axial coupons, one lightweight-cube inertial collision, one slender DKT18 shell bend",
             "limitations": "No Gyroid convergence, plasticity, fracture, or experimental material calibration is established"}

    def save():
        (directory / "suite.json").write_text(json.dumps(suite, indent=2) + "\n")

    save()
    for case in cases:
        case["status"] = "running"
        suite["attempted_case_jobs"] += 1
        save()
        try:
            result = runners[case["kind"]][0](solver, directory / case["id"], case["specification"])
            case["result"] = result
            case["status"] = "passed" if result["passed"] else "failed"
            suite["completed_solver_jobs"] += 1
        except Exception as error:
            case["status"] = "failed"
            case["error"] = {"type": type(error).__name__, "message": str(error)}
        save()
    suite["passed"] = all(case["status"] == "passed" for case in cases)
    save()
    return suite
