"""Extract genuine OpenCourant N–mm–s–tonne outputs into SI-energy histories.

``extract_outputs(csv_path, vtk_paths, mesh, metadata)`` returns normalized numpy
histories, JSON-compatible animation frames, and updated provenance metadata.
Mesh is the geometry module's dictionary (vertices_mm, triangles, index_base).
Metadata supplies initial_gap_mm, test_type, impactor_mass_kg and material.

Native anim_to_vtk exports deformed points in a reordered NODE_ID sequence, with
dummy zero-ID wall drawing nodes/cells. We map specimen identities explicitly,
validate connectivity, and accept the converter's duplicated-fourth-node shell
triangles. No remeshing, synthetic deformation, force magnitude maximization,
silent unit inference, or replacement of missing energy outputs is performed.
"""

from __future__ import annotations

import csv
import re
from pathlib import Path

import numpy as np

from .results import loading_axis
from .cancellation import check_cancelled


def _csv_columns(path):
    with Path(path).open(newline="", encoding="utf-8-sig") as stream:
        reader = csv.reader(stream)
        labels = next(reader)
        if any(any(char in label for char in ("\x04", "\x1e")) for label in labels):
            raise ValueError("Uncorrected converter control suffix: wall values may still be impulses; normalize through Solver first")
        headers = [h.strip() for h in labels]
        if len(set(headers)) != len(headers):
            raise ValueError("History CSV has ambiguous duplicate column titles")
        rows = [[float(x) for x in row] for row in reader if row and any(x.strip() for x in row)]
    values = np.asarray(rows, dtype=float)
    if values.ndim != 2 or values.shape[1] != len(headers) or len(values) < 2 or not np.isfinite(values).all():
        raise ValueError("History CSV must have at least two finite aligned records")
    return {key: values[:, i] for i, key in enumerate(headers)}


def _find(columns, *, exact=None, contains=None, suffix=None, required=False):
    matches = [key for key in columns
               if (exact is None or key.casefold() == exact.casefold())
               and (contains is None or contains.casefold() in key.casefold())
               and (suffix is None or re.search(r"(?:^|\s)" + re.escape(suffix) + r"$", key, re.I))]
    if len(matches) > 1:
        raise ValueError(f"Ambiguous CSV column: {exact or contains or suffix}: {matches}")
    if not matches:
        if required:
            raise ValueError(f"Missing CSV column: {exact or contains or suffix}")
        return None, None
    return columns[matches[0]], matches[0]


def read_native_vtk(path):
    """Read only the legacy ASCII dialect emitted by native anim_to_vtk.

    Unlike a general VTK reader, this handles triangle cells declared as type 5
    but containing four indices with a duplicate last node. Unsupported tokens
    fail explicitly. Returned numeric fields retain their original names.
    """
    check_cancelled()
    lines = Path(path).read_text(encoding="utf-8").splitlines()
    if len(lines) < 4 or lines[2].strip() != "ASCII" or lines[3].strip() != "DATASET UNSTRUCTURED_GRID":
        raise ValueError("Expected native legacy ASCII UNSTRUCTURED_GRID VTK")
    tokens = " ".join(lines[4:]).split()
    cursor = 0
    output = {"field_data": {}, "point_data": {}, "cell_data": {}}
    destination, count = "field_data", None

    def take(n):
        nonlocal cursor
        if cursor + n > len(tokens):
            raise ValueError("Truncated native VTK record")
        items = tokens[cursor:cursor + n]
        cursor += n
        return items

    def numeric(n):
        values = np.asarray(take(n), dtype=float)
        if not np.isfinite(values).all():
            raise ValueError("VTK contains nonfinite solver fields")
        return values

    while cursor < len(tokens):
        check_cancelled()
        keyword = take(1)[0]
        if keyword == "FIELD":
            _, number = take(2)
            for _ in range(int(number)):
                name, components, tuples, _ = take(4)
                values = numeric(int(components) * int(tuples)).reshape(int(tuples), int(components))
                output[destination][name] = values.squeeze(axis=1) if int(components) == 1 else values
        elif keyword == "POINTS":
            number, _ = take(2)
            output["points"] = numeric(int(number) * 3).reshape(int(number), 3)
        elif keyword == "CELLS":
            number, total = map(int, take(2))
            begin = cursor
            cells = []
            for _ in range(number):
                n = int(take(1)[0])
                cells.append(np.asarray(take(n), dtype=int))
            if cursor - begin != total:
                raise ValueError("VTK cell connectivity count does not match its declaration")
            output["cells"] = cells
        elif keyword == "CELL_TYPES":
            n = int(take(1)[0])
            output["cell_types"] = np.asarray(take(n), dtype=int)
        elif keyword in ("POINT_DATA", "CELL_DATA"):
            destination = "point_data" if keyword == "POINT_DATA" else "cell_data"
            count = int(take(1)[0])
        elif keyword == "SCALARS":
            name, _ = take(2)
            components = int(take(1)[0]) if tokens[cursor] != "LOOKUP_TABLE" else 1
            table, _ = take(2)
            if table != "LOOKUP_TABLE" or count is None:
                raise ValueError("Malformed native VTK scalar field")
            values = numeric(count * components).reshape(count, components)
            output[destination][name] = values[:, 0] if components == 1 else values
        elif keyword in ("VECTORS", "TENSORS"):
            name, _ = take(2)
            if count is None:
                raise ValueError("VTK data count missing before field")
            components = 3 if keyword == "VECTORS" else 9
            output[destination][name] = numeric(count * components).reshape(count, components)
        else:
            raise ValueError(f"Unsupported native VTK keyword: {keyword}")
    if "TIME" not in output["field_data"] or "points" not in output:
        raise ValueError("VTK has no actual solver time or coordinates")
    output["time_s"] = float(output["field_data"]["TIME"].item())
    return output


def _identity_rows(ids, required_ids, kind):
    if ids is None or not np.equal(ids, np.floor(ids)).all():
        raise ValueError(f"Missing or invalid VTK {kind} identity field")
    required_ids = np.asarray(required_ids, dtype=int)
    desired = set(required_ids.tolist())
    positions = {}
    for row, identity in enumerate(np.asarray(ids, dtype=int)):
        if identity in desired:
            if identity in positions:
                raise ValueError(f"Duplicate required {kind} ID: {identity}")
            positions[identity] = row
    if len(positions) != len(required_ids):
        raise ValueError(f"VTK omits specimen {kind} identities")
    return np.asarray([positions[i] for i in required_ids], dtype=int)


def _extract_frames(paths, mesh):
    if not paths:
        return None, {"animation": "Unavailable: no solver VTK frames supplied"}
    vertices = np.asarray(mesh["vertices_mm"], dtype=float)
    triangles = np.asarray(mesh["triangles"], dtype=int) - int(mesh.get("index_base", 1))
    node_ids = np.arange(1, len(vertices) + 1)
    element_ids = np.arange(1, len(triangles) + 1)
    expected_ids = node_ids[triangles]
    area = np.linalg.norm(np.cross(vertices[triangles[:, 1]] - vertices[triangles[:, 0]],
                                   vertices[triangles[:, 2]] - vertices[triangles[:, 0]]), axis=1) / 2
    weights = np.zeros(len(vertices))
    np.add.at(weights, triangles.ravel(), np.repeat(area, 3))
    if np.any(weights <= 0):
        raise ValueError("Mesh has nodes without positive incident triangle area")
    records, stress_names = [], set()
    fixture_indices = fixture_triangles = fixture_parts = None
    fixture_raw_connectivity = None
    max_displacement_difference = 0.0
    for path in paths:
        check_cancelled()
        raw = read_native_vtk(path)
        raw_node_ids = raw["point_data"].get("NODE_ID", raw["point_data"].get("NUM_ID"))
        nrows = _identity_rows(raw_node_ids, node_ids, "node")
        erows = _identity_rows(raw["cell_data"].get("ELEMENT_ID"), element_ids, "element")
        # Native converter marks rigid-wall drawing quads by ELEMENT_ID=0;
        # their PART_ID is the wall ID, and all drawing NODE_ID values are zero.
        # Degenerate repeated-point marker quads are intentionally not drawn.
        wall_rows = [i for i, identity in enumerate(raw["cell_data"]["ELEMENT_ID"])
                     if identity == 0 and raw["cell_types"][i] == 9 and len(np.unique(raw["cells"][i])) == 4]
        connectivity = [raw["cells"][i].tolist() for i in wall_rows]
        parts = [int(raw["cell_data"].get("PART_ID", np.zeros(len(raw["cells"])))[i]) for i in wall_rows]
        if fixture_raw_connectivity is None:
            fixture_raw_connectivity = (connectivity, parts)
            fixture_indices = np.unique(np.asarray(connectivity, dtype=int)).astype(int) if wall_rows else np.empty(0, dtype=int)
            index_map = {int(index): i for i, index in enumerate(fixture_indices)}
            fixture_triangles, fixture_parts = [], []
            for quad, part in zip(connectivity, parts):
                local = [index_map[i] for i in quad]
                fixture_triangles.extend([[local[0], local[1], local[2]], [local[0], local[2], local[3]]])
                fixture_parts.extend([part, part])
        elif fixture_raw_connectivity != (connectivity, parts):
            raise ValueError("Native rigid-wall drawing topology changed between frames")
        if len(fixture_indices) and np.any(np.asarray(raw_node_ids)[fixture_indices] != 0):
            raise ValueError("Rigid-wall drawing points unexpectedly refer to specimen node identities")
        fixture_points = raw["points"][fixture_indices]
        for i, row in enumerate(erows):
            connectivity = raw["cells"][row]
            if raw["cell_types"][row] != 5 or len(np.unique(connectivity)) != 3:
                raise ValueError("Specimen output cell is not a triangular shell")
            actual = np.asarray(raw_node_ids, dtype=int)[np.unique(connectivity)]
            if not np.array_equal(np.sort(actual), np.sort(expected_ids[i])):
                raise ValueError(f"VTK shell connectivity differs from original mesh at element {i + 1}")
        displacement = raw["points"][nrows] - vertices
        direct = raw["point_data"].get("Displacement")
        if direct is not None:
            error = float(np.max(np.abs(displacement - direct[nrows])))
            max_displacement_difference = max(max_displacement_difference, error)
            if error > 0.001:
                raise ValueError("Deformed VTK points disagree with actual displacement vectors (>0.001 mm)")
        stress_fields = [name for name, values in raw["cell_data"].items()
                         if "vonmises" in re.sub(r"[^a-z]", "", name.casefold())
                         and values.ndim == 1]
        stress_names.update(stress_fields)
        cell_stress = np.max([raw["cell_data"][name][erows] for name in stress_fields], axis=0) if stress_fields else None
        nodal_stress = None
        if cell_stress is not None:
            nodal_stress = np.zeros(len(vertices))
            np.add.at(nodal_stress, triangles.ravel(), np.repeat(area * cell_stress, 3))
            nodal_stress /= weights
        records.append((raw["time_s"], displacement, cell_stress, nodal_stress, fixture_points))
    records.sort(key=lambda record: record[0])
    times = np.asarray([r[0] for r in records])
    if np.any(np.diff(times) <= 0):
        raise ValueError("Native solver frame times are duplicated or not increasing")
    frames = {"time_s": times.tolist(), "displacement_mm": [r[1].tolist() for r in records]}
    if fixture_triangles:
        frames["fixture_vertices_mm"] = [r[4].tolist() for r in records]
        frames["fixture_triangles"] = fixture_triangles
        frames["fixture_part_ids"] = fixture_parts
    if all(r[2] is not None for r in records):
        frames["cell_von_mises_mpa"] = [r[2].tolist() for r in records]
        frames["nodal_stress_mpa"] = [r[3].tolist() for r in records]
        has_surface_stress = any("upper" in name.casefold() or "lower" in name.casefold() for name in stress_names)
        frames["nodal_stress_label"] = ("Reference-area averaged nodal projection of maximum exported shell von Mises stress (MPa)" if has_surface_stress
                                         else "Reference-area averaged exported scalar von Mises stress (MPa); upper/lower stress unavailable")
    return frames, {"animation": "Deformed native VTK POINTS reordered by specimen NODE_ID; actual frames only",
                    "animation_frame_count": len(records), "animation_time_range_s": [float(times[0]), float(times[-1])],
                    "animation_displacement_crosscheck_max_mm": max_displacement_difference,
                    "fixture_animation": "Actual zero-element-ID rigid-wall drawing quads; finite drawing extents represent the solver's infinite nodal-contact planes; no invented solid impactor geometry",
                    "stress_source_fields": sorted(stress_names),
                    "stress_scope": ("Only scalar Von_Mises export available; upper/lower stress not exported; this does not assess bending failure"
                                     if stress_names and not any("upper" in name.casefold() or "lower" in name.casefold() for name in stress_names)
                                     else "Only actual exported stress fields are displayed; no material failure validation"),
                    "stress_projection": "Maximum of available exported shell von Mises scalars, projected using original triangle area; not a direct nodal stress output. Through-thickness locations are recognized only when explicitly labelled upper/lower by the export."}


def extract_outputs(csv_path, vtk_paths, mesh, metadata):
    """Return (history, actual_frames_or_None, provenance_metadata).

    Required titles identify the moving platen's D/V and wall FN components
    along metadata.loading_axis (or geometry.loading_axis; legacy default Z).
    part_history_name identifies the sole specimen part (legacy Gyroid PLA).
    The top wall's signed normal force is used as supplied, not max(|top|,|bottom|).
    Global energies use exact titles; part energy uses the unique specimen title.
    ``elastic_energy_j`` is an explicitly labelled IE−PW estimate for this v1's
    sole elastoplastic material without damage; it is not a solver-provided split.
    Self-contact CE_FRIC excludes platen friction. Both global and part hourglass
    outputs are retained even if they disagree. No source value is clamped.
    """
    check_cancelled()
    meta = dict(metadata)
    axis = loading_axis(meta)
    component = axis.upper()
    part_name = meta.get("part_history_name", "Gyroid PLA")
    if not isinstance(part_name, str) or not part_name.strip():
        raise ValueError("part_history_name must be a nonempty string")
    columns = _csv_columns(csv_path)
    history, provenance = {}, {}

    def assign(key, exact=None, contains=None, suffix=None, factor=1, required=False):
        values, name = _find(columns, exact=exact, contains=contains, suffix=suffix, required=required)
        if values is not None:
            history[key] = values * factor
            provenance[key] = {"source_column": name, "conversion_factor": factor}
        return values

    assign("time_s", exact="time", required=True)
    assign("contact_force_n", contains="Guided top", suffix="FN" + component, required=True)
    assign("bottom_reaction_force_n", contains="Fixed bottom", suffix="FN" + component, factor=-1)
    assign("platen_displacement_mm", contains="Top platen node", suffix="D" + component, factor=-1, required=True)
    history["platen_displacement_mm"] -= float(meta["initial_gap_mm"])
    provenance["platen_displacement_mm"]["subtract_initial_gap_mm"] = float(meta["initial_gap_mm"])
    assign("platen_velocity_mm_s", contains="Top platen node", suffix="V" + component, factor=-1, required=True)
    assign("platen_acceleration_mm_s2", contains="Top platen node", suffix="A" + component, factor=-1)
    energy_titles = {"internal_energy_j": "INTERNAL ENERGY", "kinetic_energy_j": "KINETIC ENERGY",
                     "rotation_energy_j": "ROTATION ENERGY", "external_work_j": "EXTERNAL WORK",
                     "spring_energy_j": "SPRING ENERGY", "contact_energy_j": "CONTACT ENERGY",
                     "artificial_energy_j": "HOURGLASS ENERGY", "plastic_energy_j": "PLASTIC WORK",
                     "elastic_contact_energy_j": "ELASTIC CONTACT ENERGY",
                     "global_friction_contact_energy_j": "FRICTIONAL CONTACT ENERGY",
                     "global_contact_damping_energy_j": "DAMPING CONTACT ENERGY"}
    for key, title in energy_titles.items():
        assign(key, exact=title, factor=.001)
    assign("global_mass_kg", exact="MASS", factor=1000)
    assign("added_mass_kg", exact="ADDED MASS", factor=1000)
    assign("part_mass_kg", contains=part_name, suffix="MASS", factor=1000)
    assign("part_artificial_energy_j", contains=part_name, suffix="HE", factor=.001)
    assign("part_internal_energy_j", contains=part_name, suffix="IE", factor=.001)
    assign("part_kinetic_energy_j", contains=part_name, suffix="KE", factor=.001)
    assign("part_plastic_energy_j", contains=part_name, suffix="PW", factor=.001)
    assign("friction_energy_j", contains="Self contact", suffix="CE_FRIC", factor=.001)
    assign("self_contact_elastic_energy_j", contains="Self contact", suffix="CE_ELAST", factor=.001)
    assign("self_contact_damping_energy_j", contains="Self contact", suffix="CE_DAMP", factor=.001)

    stored_terms = ["internal_energy_j", "kinetic_energy_j", "rotation_energy_j", "contact_energy_j",
                    "artificial_energy_j", "spring_energy_j"]
    if all(key in history for key in stored_terms):
        history["accounted_balance_energy_j"] = np.sum([history[key] for key in stored_terms], axis=0)
        provenance["accounted_balance_energy_j"] = {"derived_sum_of_source_histories": stored_terms,
                                                    "external_work_is_separate": True}
        meta["energy_balance_terms"] = ["accounted_balance_energy_j"]
    material = meta.get("material", {})
    model = material.get("model") if isinstance(material, dict) else None
    if model == "linear_elastic" and "internal_energy_j" in history:
        history["elastic_energy_j"] = history["internal_energy_j"].copy()
        provenance["elastic_energy_j"] = {"derived": "global internal energy for the sole linear-elastic specimen",
                                           "assumption": "No constitutive plastic, damage, thermal or other material dissipation; derived recoverable estimate"}
    elif isinstance(material, dict) and (model == "elastoplastic" or model is None and material.get("plastic_curve")) and "internal_energy_j" in history and "plastic_energy_j" in history:
        history["elastic_energy_j"] = history["internal_energy_j"] - history["plastic_energy_j"]
        provenance["elastic_energy_j"] = {"derived": "global internal energy minus global plastic work",
                                           "assumption": "Sole elastoplastic specimen material; no damage, thermal or other constitutive dissipation; derived recoverable estimate"}
    if meta.get("impactor_mass_kg"):
        history["impactor_kinetic_energy_j"] = float(meta["impactor_mass_kg"]) * (history["platen_velocity_mm_s"] / 1000) ** 2 / 2
        provenance["impactor_kinetic_energy_j"] = {"derived": "0.5 × impactor_mass_kg × (actual platen velocity mm/s / 1000)^2"}
    frames, frame_provenance = _extract_frames(list(vtk_paths), mesh)
    meta["output_provenance"] = {"history_csv": str(Path(csv_path)), "source_units": "N, mm, s, tonne; energy=Nmm",
                                 "loading_axis": axis, "part_history_name": part_name,
                                 "columns": provenance, **frame_provenance}
    meta["energy_component_provenance"] = {
        "elastic_energy_j": ("Derived IE recoverable estimate for the sole linear-elastic specimen; not a separate solver elastic-energy output" if model == "linear_elastic"
                             else "Derived IE − PW recoverable estimate; not a direct solver elastic-energy output") if "elastic_energy_j" in history else "Unavailable",
        "plastic_energy_j": "Direct global plastic work, not damage/fracture energy" if "plastic_energy_j" in history else "Unavailable",
        "friction_energy_j": "Direct self-contact CE_FRIC only; platen friction excluded" if "friction_energy_j" in history else "Unavailable",
        "artificial_energy_j": "Direct global hourglass output; part hourglass retained separately in part_artificial_energy_j",
    }
    if "part_mass_kg" in history:
        meta["solver_specimen_mass_kg"] = float(history["part_mass_kg"][0])
    if "part_artificial_energy_j" in history and "artificial_energy_j" in history:
        meta["global_part_hourglass_discrepancy_j"] = float(np.max(np.abs(history["part_artificial_energy_j"] - history["artificial_energy_j"])))
        meta["hourglass_accounting_note"] = "Global and part hourglass outputs are preserved separately. The source global stored-energy accounting uses global HE; disagreement must be inspected, not concealed."
    meta["recorded_history_end_s"] = float(history["time_s"][-1])
    meta["recorded_duration_fraction"] = float(history["time_s"][-1] / meta["duration_s"]) if meta.get("duration_s") else None
    # VTK times may be rounded by converter formatting; do not synthesize a last frame.
    return history, frames, meta
