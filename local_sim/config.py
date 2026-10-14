"""Versioned, JSON-only simulation inputs for the CLI and future UI workers."""
from __future__ import annotations

from copy import deepcopy
import math

from .geometry import TOPOLOGY_PHASES
from .materials import material_catalog, resolve_material


MAX_GRID_POINTS = 2_000_000
DEFAULT_CASE = {
    "schema_version": 2, "name": "gyroid_pla_impact", "test_type": "impact", "loading_axis": "z",
    "specimen": {"topology": "gyroid", "dimensions_mm": [50, 50, 50], "cells_per_axis": [3, 3, 3],
                 "samples_per_cell": 8, "shell_wall_thickness_mm": 1.5535520045},
    "material": {"id": "pla_assumed"},
    "impact": {"impactor_mass_kg": 1, "drop_height_mm": 100, "initial_gap_mm": .5, "duration_s": .003},
    "compression": {"terminal_strain": .05, "duration_s": .04, "hold_duration_s": .01, "platen_mass_kg": 1},
    "contact": {"platen_friction": .2, "self_friction": .2, "self_contact": True},
    "numerics": {"shell_damping": .0001, "contact_damping": .05},
    "time_step_scale": .3, "history_intervals": 6000, "animation_intervals": 60,
}


def _object(value, path, allowed):
    if not isinstance(value, dict):
        raise ValueError(f"{path}: expected an object")
    unknown = set(value) - set(allowed)
    if unknown:
        raise ValueError(f"{path}: unknown fields {sorted(unknown)}")


def _number(value, path, *, minimum=0, maximum=None, integer=False, exclusive=True):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f"{path}: expected a finite number")
    if (value <= minimum if exclusive else value < minimum) or (maximum is not None and value > maximum):
        raise ValueError(f"{path}: outside allowed range")
    if integer and int(value) != value:
        raise ValueError(f"{path}: expected an integer")
    return int(value) if integer else float(value)


def _vector(value, path, *, integer=False):
    if not isinstance(value, (list, tuple)) or len(value) != 3:
        raise ValueError(f"{path}: expected three values in X/Y/Z order")
    return [_number(n, f"{path}[{i}]", integer=integer) for i, n in enumerate(value)]


def resolve_case(request, *, test_type=None):
    """Validate before meshing and return actual settings; never change the input.

    Legacy v1 JSON is accepted, with its fixed wall thickness taking precedence
    over its historical target density. Version 2 makes competing controls errors.
    Compression duration in the request is loading time; resolved duration also
    includes the explicit hold. Gravity stays off after impact initialization.
    """
    _object(request, "case", [*DEFAULT_CASE, "friction_coefficient"])
    legacy = "schema_version" not in request
    if not legacy and request["schema_version"] != 2:
        raise ValueError("schema_version: expected 2 (or omit for legacy v1)")
    case = deepcopy(DEFAULT_CASE)
    case["name"] = request.get("name", case["name"])
    if not isinstance(case["name"], str) or not case["name"].strip() or len(case["name"]) > 80 or any(ord(c) < 32 or ord(c) > 126 for c in case["name"]):
        raise ValueError("name: expected at most 80 printable ASCII characters")
    kind = test_type or request.get("test_type", "impact")
    if kind not in ("impact", "compression"):
        raise ValueError("test_type: choose impact or compression")
    case["test_type"] = kind
    axis = request.get("loading_axis", "z")
    if axis not in ("x", "y", "z"):
        raise ValueError("loading_axis: choose x, y or z")
    case["loading_axis"] = axis
    s = deepcopy(request.get("specimen", DEFAULT_CASE["specimen"]))
    _object(s, "specimen", ("topology", "dimensions_mm", "size_mm", "cells_per_axis", "samples_per_cell", "mesh_size_mm", "relative_density", "shell_wall_thickness_mm", "phase_radians"))
    if "size_mm" in s and "dimensions_mm" in s:
        raise ValueError("specimen: choose dimensions_mm or size_mm")
    dimensions = _vector(s.get("dimensions_mm", [s.get("size_mm", 50)] * 3), "specimen.dimensions_mm")
    cells = s.get("cells_per_axis", [3, 3, 3])
    cells = _vector(cells if isinstance(cells, (list, tuple)) else [cells] * 3, "specimen.cells_per_axis", integer=True)
    topology = s.get("topology", "gyroid")
    if topology not in TOPOLOGY_PHASES:
        raise ValueError(f"specimen.topology: choose {list(TOPOLOGY_PHASES)}")
    phase = s.get("phase_radians", TOPOLOGY_PHASES[topology])
    if not isinstance(phase, (list, tuple)) or len(phase) != 3 or any(isinstance(n, bool) or not isinstance(n, (int, float)) or not math.isfinite(n) for n in phase):
        raise ValueError("specimen.phase_radians: expected three finite numbers")
    if "samples_per_cell" in s and "mesh_size_mm" in s:
        raise ValueError("specimen: choose samples_per_cell or mesh_size_mm")
    if "mesh_size_mm" in s:
        target = _number(s["mesh_size_mm"], "specimen.mesh_size_mm")
        resolution = max(6, math.ceil(max(d/n for d, n in zip(dimensions, cells))/target))
    else:
        resolution = _number(s.get("samples_per_cell", 8), "specimen.samples_per_cell", minimum=6, exclusive=False, integer=True)
    grid_points = math.prod(n * resolution + 1 for n in cells)
    if grid_points > MAX_GRID_POINTS:
        raise ValueError(f"specimen: {grid_points} sampling points exceed the {MAX_GRID_POINTS} memory guard; increase mesh_size_mm or lower resolution/cell counts")
    if "shell_wall_thickness_mm" in s and "relative_density" in s:
        if not legacy:
            raise ValueError("specimen: choose shell_wall_thickness_mm or relative_density, not both")
        del s["relative_density"]
    specimen = {"topology": topology, "dimensions_mm": dimensions, "cells_per_axis": cells,
                "samples_per_cell": resolution, "phase_radians": [float(n) for n in phase],
                "sampling_grid_points": grid_points}
    if "mesh_size_mm" in s:
        specimen["mesh_size_mm"] = target
    if "relative_density" in s:
        specimen["relative_density"] = _number(s["relative_density"], "specimen.relative_density", maximum=.99)
    else:
        specimen["shell_wall_thickness_mm"] = _number(s.get("shell_wall_thickness_mm", 1.5535520045), "specimen.shell_wall_thickness_mm")
    case["specimen"] = specimen
    case["material"] = resolve_material(request.get("material", {"id": "pla_assumed"}))
    impact = deepcopy(request.get("impact", DEFAULT_CASE["impact"]))
    _object(impact, "impact", ("impactor_mass_kg", "drop_height_mm", "initial_velocity_mm_s", "initial_gap_mm", "duration_s"))
    if "drop_height_mm" in impact and "initial_velocity_mm_s" in impact:
        raise ValueError("impact: choose drop_height_mm or initial_velocity_mm_s")
    impact["impactor_mass_kg"] = _number(impact.get("impactor_mass_kg", 1), "impact.impactor_mass_kg")
    impact["duration_s"] = _number(impact.get("duration_s", .003), "impact.duration_s")
    impact["initial_gap_mm"] = _number(impact.get("initial_gap_mm", .5), "impact.initial_gap_mm", exclusive=False)
    if "initial_velocity_mm_s" in impact:
        impact["initial_velocity_mm_s"] = _number(impact["initial_velocity_mm_s"], "impact.initial_velocity_mm_s")
        impact["velocity_source"] = "specified_velocity"
    else:
        impact["drop_height_mm"] = _number(impact.get("drop_height_mm", 100), "impact.drop_height_mm")
        impact["initial_velocity_mm_s"] = math.sqrt(2 * 9810 * impact["drop_height_mm"])
        impact["velocity_source"] = "equivalent_drop_height_gravity_off_during_solve"
    if kind == "impact" and impact["duration_s"] <= impact["initial_gap_mm"] / impact["initial_velocity_mm_s"]:
        raise ValueError("impact.duration_s: test ends before initial contact")
    case["impact"] = impact
    compression = deepcopy(request.get("compression", DEFAULT_CASE["compression"]))
    _object(compression, "compression", ("terminal_strain", "displacement_mm", "duration_s", "hold_duration_s", "platen_mass_kg"))
    if "terminal_strain" in compression and "displacement_mm" in compression:
        raise ValueError("compression: choose terminal_strain or displacement_mm")
    height = dimensions["xyz".index(axis)]
    displacement = (_number(compression["displacement_mm"], "compression.displacement_mm") if "displacement_mm" in compression
                    else height * _number(compression.get("terminal_strain", .05), "compression.terminal_strain", maximum=.95))
    if displacement >= .95 * height:
        raise ValueError("compression: displacement must leave more than 5% specimen height between nodal planes")
    loading_duration = _number(compression.get("duration_s", .04), "compression.duration_s")
    hold = _number(compression.get("hold_duration_s", 0 if legacy else DEFAULT_CASE["compression"]["hold_duration_s"]), "compression.hold_duration_s", exclusive=False)
    case["compression"] = {"displacement_mm": displacement, "terminal_strain": displacement/height,
                           "loading_duration_s": loading_duration, "hold_duration_s": hold, "duration_s": loading_duration + hold,
                           "platen_mass_kg": _number(compression.get("platen_mass_kg", impact["impactor_mass_kg"]), "compression.platen_mass_kg")}
    contact = deepcopy(request.get("contact", {}))
    _object(contact, "contact", ("platen_friction", "self_friction", "self_contact"))
    friction = _number(request.get("friction_coefficient", .2), "friction_coefficient", exclusive=False)
    if "friction_coefficient" in request and "contact" in request:
        raise ValueError("contact: choose separate contact settings or legacy friction_coefficient")
    case["contact"] = {key: _number(contact.get(key, friction), f"contact.{key}", exclusive=False) for key in ("platen_friction", "self_friction")}
    case["contact"]["self_contact"] = contact.get("self_contact", True)
    if not isinstance(case["contact"]["self_contact"], bool):
        raise ValueError("contact.self_contact: expected a boolean")
    case["friction_coefficient"] = case["contact"]["platen_friction"]
    numerics = deepcopy(request.get("numerics", {}))
    _object(numerics, "numerics", ("shell_damping", "contact_damping"))
    case["numerics"] = {key: _number(numerics.get(key, default), f"numerics.{key}", maximum=1, exclusive=False)
                        for key, default in DEFAULT_CASE["numerics"].items()}
    case["time_step_scale"] = _number(request.get("time_step_scale", .3), "time_step_scale", maximum=.9)
    for key, maximum in (("history_intervals", 100000), ("animation_intervals", 2000)):
        case[key] = _number(request.get(key, DEFAULT_CASE[key]), key, minimum=2, maximum=maximum, exclusive=False, integer=True)
    return case


def get_capabilities():
    """A JSON contract a UI can render without guessing supported solver options."""
    return {"schema_version": 2, "input_schema": input_schema(), "default_case": deepcopy(DEFAULT_CASE),
            "materials": material_catalog(), "topology_default_phases": deepcopy(TOPOLOGY_PHASES),
            "loading_axes": ["x", "y", "z"], "tests": ["impact", "compression"],
            "max_sampling_grid_points": MAX_GRID_POINTS,
            "fixed_solver_choices": {"shell": "DKT18", "thickness_integration_points": 5,
                                     "self_contact": "TYPE25", "gravity_after_initialization": False,
                                     "mass_scaling": False, "fracture": False},
            "mesh_size_definition": "Maximum sampling-grid spacing, not a guaranteed triangle edge length; actual edge lengths are reported",
            "verification": "Numerical acceptance limits are fixed in code; new configurations need their own convergence evidence",
            "units": {"length": "mm", "force": "N", "mass_input": "kg", "density_input": "kg/m^3", "stress": "MPa", "time": "s", "energy_output": "J"}}


def input_schema():
    number = {"type": "number", "exclusiveMinimum": 0}
    nonnegative = {"type": "number", "minimum": 0}
    def obj(properties):
        return {"type": "object", "additionalProperties": False, "properties": properties}
    vector = {"type": "array", "minItems": 3, "maxItems": 3, "items": number}
    exclusive_pairs = lambda a, b: {"not": {"required": [a, b]}}
    specimen = obj({"topology": {"enum": list(TOPOLOGY_PHASES)}, "dimensions_mm": vector, "size_mm": number,
                    "cells_per_axis": {"oneOf": [{"type": "integer", "minimum": 1}, {**vector, "items": {"type": "integer", "minimum": 1}}]},
                    "samples_per_cell": {"type": "integer", "minimum": 6}, "mesh_size_mm": number,
                    "shell_wall_thickness_mm": number, "relative_density": {**number, "maximum": .99},
                    "phase_radians": {**vector, "items": {"type": "number"}}})
    specimen["allOf"] = [exclusive_pairs(a, b) for a, b in (("size_mm", "dimensions_mm"), ("samples_per_cell", "mesh_size_mm"), ("shell_wall_thickness_mm", "relative_density"))]
    impact = obj({"impactor_mass_kg": number, "initial_gap_mm": nonnegative, "duration_s": number,
                  "drop_height_mm": number, "initial_velocity_mm_s": number})
    impact.update(exclusive_pairs("drop_height_mm", "initial_velocity_mm_s"))
    compression = obj({"terminal_strain": {**number, "exclusiveMaximum": .95}, "displacement_mm": number,
                       "duration_s": number, "hold_duration_s": nonnegative, "platen_mass_kg": number})
    compression.update(exclusive_pairs("terminal_strain", "displacement_mm"))
    custom = obj({"id": {"const": "custom"}, "name": {"type": "string", "minLength": 1, "maxLength": 80},
                  "model": {"enum": ["linear_elastic", "elastoplastic"]}, "density_kg_m3": number,
                  "youngs_modulus_mpa": number, "poissons_ratio": {"type": "number", "exclusiveMinimum": -1, "exclusiveMaximum": .5},
                  "plastic_curve": {"type": "array", "minItems": 2, "items": {"type": "array", "minItems": 2, "maxItems": 2, "prefixItems": [nonnegative, number]}}})
    custom["required"] = ["density_kg_m3", "youngs_modulus_mpa", "poissons_ratio"]
    custom["allOf"] = [
        {"if": {"properties": {"model": {"const": "elastoplastic"}}, "required": ["model"]}, "then": {"required": ["plastic_curve"]}},
        {"if": {"properties": {"model": {"const": "linear_elastic"}}, "required": ["model"]}, "then": {"not": {"required": ["plastic_curve"]}}},
    ]
    catalog = obj({"id": {"enum": [m["id"] for m in material_catalog()]}})
    catalog["required"] = ["id"]
    schema = obj({"schema_version": {"const": 2}, "name": {"type": "string", "minLength": 1, "maxLength": 80},
                  "test_type": {"enum": ["impact", "compression"]}, "loading_axis": {"enum": ["x", "y", "z"]},
                  "specimen": specimen, "material": {"oneOf": [catalog, custom]}, "impact": impact, "compression": compression,
                  "contact": obj({"platen_friction": nonnegative, "self_friction": nonnegative, "self_contact": {"type": "boolean"}}),
                  "numerics": obj({k: {**nonnegative, "maximum": 1} for k in DEFAULT_CASE["numerics"]}),
                  "time_step_scale": {**number, "maximum": .9},
                  "history_intervals": {"type": "integer", "minimum": 2, "maximum": 100000},
                  "animation_intervals": {"type": "integer", "minimum": 2, "maximum": 2000}, "friction_coefficient": nonnegative})
    schema["$schema"] = "https://json-schema.org/draft/2020-12/schema"
    schema["title"] = "Local TPMS simulation request v2"
    schema["required"] = ["schema_version"]
    schema.update(exclusive_pairs("contact", "friction_coefficient"))
    return schema
