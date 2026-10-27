"""Adaptive finite-grid design search; all physics and admissible values are pinned."""
from copy import deepcopy
import itertools
import math

from .agent_storage import digest
from .config import resolve_case

CELL_AXES = {f"specimen.cells_per_axis.{axis}" for axis in range(3)}
DIMENSION_AXES = {f"specimen.dimensions_mm.{axis}" for axis in range(3)}
DESIGN_FIELDS = {"specimen.shell_wall_thickness_mm", "specimen.relative_density", "specimen.topology", "specimen.cells_per_axis", "specimen.dimensions_mm", "material.id"} | CELL_AXES | DIMENSION_AXES
DESIGN_LABELS = {"specimen.shell_wall_thickness_mm": "Shell thickness (mm)", "specimen.relative_density": "Target relative density",
                 "specimen.topology": "Lattice topology", "specimen.cells_per_axis": "Unit-cell counts [X,Y,Z]", "material.id": "Catalogue material",
                 "specimen.dimensions_mm": "Specimen dimensions [X,Y,Z] (mm)",
                 **{f"specimen.cells_per_axis.{i}": f"Unit cells along {axis}" for i, axis in enumerate("XYZ")},
                 **{f"specimen.dimensions_mm.{i}": f"Specimen size along {axis} (mm)" for i, axis in enumerate("XYZ")}}
MAX_DESIGN_VARIABLES = 9
METRICS = {
    "peak_contact_force_n": {"unit": "N", "label": "Peak contact force", "tests": ["impact", "compression"]},
    "maximum_compression_mm": {"unit": "mm", "label": "Maximum compression", "tests": ["impact", "compression"]},
    "positive_loading_work_per_mass_j_kg": {"unit": "J/kg", "label": "Positive loading work per specimen mass", "tests": ["impact", "compression"]},
    "impactor_kinetic_energy_loss_j": {"unit": "J", "label": "Impactor kinetic energy loss at end", "tests": ["impact"]},
    "work_to_current_strain_limit_per_mass_j_kg": {"unit": "J/kg", "label": "Work to prescribed strain per mass", "tests": ["compression"]},
    "initial_stiffness_n_mm_2_to_5_percent": {"unit": "N/mm", "label": "Initial stiffness (2–5% strain)", "tests": ["compression"]},
    "specimen_mass_kg": {"unit": "kg", "label": "Prepared specimen mass", "tests": ["impact", "compression"]},
}


def get_path(request, path):
    value = request
    for name in path.split("."):
        value = value[int(name)] if isinstance(value, list) else value[name]
    return value


def set_path(request, path, value):
    target = request
    names = path.split(".")
    for name in names[:-1]:
        target = target[int(name)] if isinstance(target, list) else target.setdefault(name, {})
    target[int(names[-1]) if isinstance(target, list) else names[-1]] = deepcopy(value)


def finite(value):
    return not isinstance(value, bool) and isinstance(value, (int, float)) and math.isfinite(value)


def design_key(request, spec):
    return digest([get_path(request, variable["path"]) for variable in spec["variables"]])


def candidate_request(spec, values, index):
    request = deepcopy(spec["baseline"])
    for variable, value in zip(spec["variables"], values):
        set_path(request, variable["path"], value)
    request["name"] = f"optimisation_case_{index + 1:02d}"
    return request


def validate_spec(value):
    from .web import replay_request
    allowed = {"baseline", "variables", "objectives", "constraints", "quality_policy", "patience", "min_improvement", "target_score"}
    if not isinstance(value, dict):
        raise ValueError("Optimisation specification must be an object")
    if set(value) - allowed:
        raise ValueError("Unknown optimisation fields: " + ", ".join(sorted(set(value) - allowed)) +
                         ". Accepted fields: " + ", ".join(sorted(allowed)) +
                         ". pool_size and algorithm are read-only output fields. Prefer plan_optimisation for a single design variable.")
    original = value.get("baseline")
    baseline = replay_request(resolve_case(original))
    # Default topology phases follow topology; an explicitly supplied phase is pinned.
    if "phase_radians" not in original.get("specimen", {}):
        baseline["specimen"].pop("phase_radians", None)
    variables = value.get("variables")
    if not isinstance(variables, list) or not 1 <= len(variables) <= MAX_DESIGN_VARIABLES:
        raise ValueError("Approve one to nine independent design variables: up to eight geometry controls and optional catalogue material")
    paths = {v.get("path") for v in variables if isinstance(v, dict) and isinstance(v.get("path"), str)}
    if {"specimen.shell_wall_thickness_mm", "specimen.relative_density"} <= paths:
        raise ValueError("Thickness and target density are alternative wall definitions; choose one, not both")
    if "specimen.cells_per_axis" in paths and paths & CELL_AXES:
        raise ValueError("Choose either a full cells_per_axis vector or independent .0/.1/.2 axes, not overlapping controls")
    if "specimen.dimensions_mm" in paths and paths & DIMENSION_AXES:
        raise ValueError("Choose either a full dimensions_mm vector or independent .0/.1/.2 dimensions, not overlapping controls")
    if any(isinstance(item, dict) and item.get("path") == "material.id" for item in variables):
        material_id = original.get("material", {}).get("id", "pla_assumed")
        if material_id == "custom":
            raise ValueError("Custom material laws stay fixed; material-ID searches require a catalogue baseline")
        baseline["material"] = {"id": material_id}
    seen, pool = set(), 1
    for variable in variables:
        if not isinstance(variable, dict) or set(variable) != {"path", "values"} or variable["path"] not in DESIGN_FIELDS:
            raise ValueError("Vary only approved physical design paths: " + ", ".join(sorted(DESIGN_FIELDS)) + "; loading, sampling and solver settings cannot vary")
        path, values = variable["path"], variable["values"]
        if path in seen or not isinstance(values, list) or not 2 <= len(values) <= 20:
            raise ValueError("Each variable needs 2–20 distinct allowed values")
        seen.add(path)
        if any(item == earlier for index, item in enumerate(values) for earlier in values[:index]):
            raise ValueError("Duplicate allowed design values")
        if path == "specimen.cells_per_axis" and any(not isinstance(item, list) or len(item) != 3 for item in values):
            raise ValueError("Cell-count choices must be full X/Y/Z vectors, not scalar aliases")
        if path == "specimen.dimensions_mm" and any(not isinstance(item, list) or len(item) != 3 for item in values):
            raise ValueError("Dimension choices must be full [X,Y,Z] vectors in mm")
        if path in CELL_AXES and any(isinstance(item, bool) or not isinstance(item, int) or item < 1 for item in values):
            raise ValueError("Independent cell counts must be positive integers: .0=X, .1=Y, .2=Z")
        if path not in {"specimen.topology", "material.id", "specimen.cells_per_axis", "specimen.dimensions_mm"} and any(not finite(item) for item in values):
            raise ValueError("Numeric design variables require finite numeric values")
        try:
            seed = get_path(baseline, path)
        except KeyError:
            raise ValueError(f"{path}: baseline must use this control; thickness and density cannot both vary") from None
        if seed not in values:
            raise ValueError(f"{path}: allowed values must include the baseline value {seed}")
        pool *= len(values)
    if pool > 5000:
        raise ValueError("Use at most 5,000 combinations in the approved finite design grid")
    objectives = value.get("objectives")
    constraints = value.get("constraints", [])
    kind = baseline["test_type"]
    if not isinstance(objectives, list) or not 1 <= len(objectives) <= 3 or not isinstance(constraints, list) or len(constraints) > 8:
        raise ValueError("Select 1–3 objectives and up to eight constraints")
    if len({item.get("metric") for item in objectives if isinstance(item, dict)}) != len(objectives):
        raise ValueError("Use distinct objective metrics")
    for item in objectives + constraints:
        if not isinstance(item, dict) or item.get("metric") not in METRICS or kind not in METRICS[item["metric"]]["tests"]:
            raise ValueError("Choose a supported metric for the selected test type: " + ", ".join(name for name, info in METRICS.items() if kind in info["tests"]))
    for objective in objectives:
        if set(objective) - {"metric", "goal", "weight", "scale"} or objective.get("goal") not in ("min", "max"):
            raise ValueError("Objectives use metric, goal (min/max), positive weight and positive scale")
        for name in ("weight", "scale"):
            if not finite(objective.get(name, 1)) or not 0 < objective.get(name, 1) <= 1e12:
                raise ValueError(f"Objective {name} must be positive and finite")
    for constraint in constraints:
        if set(constraint) != {"metric", "op", "value"} or constraint["op"] not in ("<=", ">=") or not finite(constraint["value"]):
            raise ValueError("Constraints use metric, op (<=/>=) and a finite value")
    quality = value.get("quality_policy", "require_passed")
    patience, improvement = value.get("patience", 4), value.get("min_improvement", .001)
    if quality not in ("require_passed", "allow_incomplete"):
        raise ValueError("Quality policy: require_passed or allow_incomplete")
    if isinstance(patience, bool) or not isinstance(patience, int) or not 1 <= patience <= 20:
        raise ValueError("Patience must be 1–20 evaluated candidates without meaningful improvement")
    if not finite(improvement) or not 0 <= improvement <= 1:
        raise ValueError("min_improvement must be a relative threshold between 0 and 1")
    target = value.get("target_score")
    if target is not None and not finite(target):
        raise ValueError("target_score must be finite or null")
    spec = {"baseline": baseline, "variables": deepcopy(variables), "objectives": deepcopy(objectives), "constraints": deepcopy(constraints),
            "quality_policy": quality, "patience": patience, "min_improvement": improvement, "target_score": target,
            "pool_size": pool, "algorithm": "Adaptive coordinate neighbours, then nearest untested design; no surrogate or global-optimum guarantee"}
    # Validate the entire finite grid cheaply, without sampling or native jobs.
    for values in itertools.product(*(item["values"] for item in variables)):
        resolve_case(candidate_request(spec, values, 0))
    return spec


def valid_candidate(request, spec):
    for variable in spec["variables"]:
        value = get_path(request, variable["path"])
        if isinstance(value, bool) or (isinstance(value, list) and any(isinstance(v, bool) for v in value)) or value not in variable["values"]:
            raise ValueError("Candidate is outside approved design values")
        if variable["path"] in CELL_AXES and not isinstance(value, int):
            raise ValueError("Independent cell counts must remain positive integers")
    expected = candidate_request(spec, [get_path(request, item["path"]) for item in spec["variables"]], 0)
    expected["name"] = request["name"]
    if expected != request:
        raise ValueError("Candidate changed a pinned input outside the approved design variables")
    resolve_case(request)


def evaluate(candidate, spec):
    evidence = candidate.get("result") or {}
    metrics = evidence.get("metrics", {})
    reasons = []
    if candidate["status"] != "completed":
        reasons.append("No completed mechanical result: " + candidate["status"])
    quality = evidence.get("numerical_status")
    if quality not in ("checks_passed", "verified"):
        if not (quality == "checks_incomplete" and spec["quality_policy"] == "allow_incomplete"):
            reasons.append("Numerical evidence is " + str(quality))
    if any(check.get("status") == "failed" for check in evidence.get("checks", [])):
        reasons.append("A recorded numerical check failed")
    needed = {item["metric"] for item in spec["objectives"] + spec["constraints"]}
    for metric in needed:
        if not finite(metrics.get(metric)):
            reasons.append("Missing/nonfinite metric: " + metric)
    for constraint in spec["constraints"]:
        number = metrics.get(constraint["metric"])
        if finite(number) and (number > constraint["value"] if constraint["op"] == "<=" else number < constraint["value"]):
            reasons.append(f"{constraint['metric']}={number:g} violates {constraint['op']} {constraint['value']:g}")
    score = None if reasons else sum((1 if item["goal"] == "min" else -1) * item.get("weight", 1) * metrics[item["metric"]] / item.get("scale", 1)
                                    for item in spec["objectives"])
    if score is not None and not math.isfinite(score):
        score = None
        reasons.append("Objective score overflowed; use sensible weight/scale values")
    return {"eligible": not reasons, "score": score, "reasons": reasons, "metrics": {name: metrics.get(name) for name in needed},
            "provisional": quality == "checks_incomplete", "experimental_validation": False}


def update_search(record):
    spec = record["optimisation"]
    best, stagnation, trajectory = None, 0, []
    feasible = []
    for case in record["cases"]:
        if case["status"] not in ("completed", "failed", "cancelled", "timed_out", "rejected_limits", "skipped_budget"):
            continue
        evaluation = case["evaluation"] = evaluate(case, spec)
        old_best = best
        if evaluation["eligible"]:
            feasible.append(case)
            if best is None or evaluation["score"] < best["evaluation"]["score"]:
                best = case
        meaningful = best is not old_best and (old_best is None or old_best["evaluation"]["score"] - best["evaluation"]["score"] > spec["min_improvement"] * max(abs(old_best["evaluation"]["score"]), 1e-12))
        stagnation = 0 if meaningful else stagnation + 1
        trajectory.append({"iteration": case["index"] + 1, "run_id": case.get("run_id"), "eligible": evaluation["eligible"],
                           "score": evaluation["score"], "best_score": best["evaluation"]["score"] if best else None})
    # Pareto nondominance uses original measured quantities, independently of weights.
    def dominates(a, b):
        differences = [(1 if objective["goal"] == "min" else -1) * (a["evaluation"]["metrics"][objective["metric"]] - b["evaluation"]["metrics"][objective["metric"]]) for objective in spec["objectives"]]
        return all(value <= 0 for value in differences) and any(value < 0 for value in differences)
    record["search"] = {"best_index": best["index"] if best else None, "best_run_id": best.get("run_id") if best else None,
                        "best_score": best["evaluation"]["score"] if best else None, "stagnation": stagnation,
                        "feasible_count": len(feasible), "pareto_indices": [case["index"] for case in feasible if not any(dominates(other, case) for other in feasible)],
                        "trajectory": trajectory, "scope": "Best feasible measured candidate among evaluated designs; not proven optimal or fracture-safe"}


def next_candidate(record):
    update_search(record)
    spec, search = record["optimisation"], record["search"]
    if len(record["cases"]) >= record["budgets"]["max_cases"]:
        return None, "Approved evaluation count reached"
    if search["stagnation"] >= spec["patience"]:
        return None, "Stopped after approved patience without meaningful feasible improvement"
    if spec["target_score"] is not None and search["best_score"] is not None and search["best_score"] <= spec["target_score"]:
        return None, "Approved objective target reached"
    anchor = record["cases"][search["best_index"]]["request"] if search["best_index"] is not None else spec["baseline"]
    centre = [get_path(anchor, item["path"]) for item in spec["variables"]]
    tried = {design_key(case["request"], spec) for case in record["cases"]}
    choices = []
    for values in itertools.product(*(item["values"] for item in spec["variables"])):
        request = candidate_request(spec, values, len(record["cases"]))
        if design_key(request, spec) in tried:
            continue
        differences = [abs(variable["values"].index(value) - variable["values"].index(seed)) for variable, value, seed in zip(spec["variables"], values, centre)]
        changed = sum(distance != 0 for distance in differences)
        immediate = changed == 1 and sum(differences) == 1
        choices.append(((0 if immediate else 1, changed, sum(differences), design_key(request, spec)), request))
    if not choices:
        return None, "Approved design grid exhausted"
    rank, request = min(choices, key=lambda item: item[0])
    reason = ("Test an unvisited coordinate neighbour of the best feasible candidate" if rank[0] == 0 else "Explore the nearest untested design to the incumbent; immediate neighbours already evaluated") if search["best_index"] is not None else "Explore an untested approved design; no eligible incumbent yet"
    return request, reason
