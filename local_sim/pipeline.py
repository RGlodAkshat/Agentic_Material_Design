"""Synchronous backend contract; a future UI can call these functions in a worker."""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
from importlib.metadata import version
import json
import os
from pathlib import Path
import time
from copy import deepcopy

import numpy as np

from .config import resolve_case
from .deck import write_deck
from .geometry import generate_tpms
from .monitoring import record_event, STAGE_MESSAGES
from .cancellation import CancelledError, check_cancelled, commit_completion, current_token


def _save(path, value):
    """Atomic JSON replacement lets a UI poll while a local worker is writing."""
    path = Path(path)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    for attempt in range(10):
        try:
            temporary.replace(path)
            break
        except PermissionError:
            # Windows readers (including HTTP polling and antivirus) can briefly
            # deny replacement. Keep the previous complete JSON visible and retry
            # the atomic rename, without hiding a persistent permissions error.
            if os.name != "nt" or attempt == 9:
                raise
            time.sleep(.01 * (attempt + 1))


def _state(directory, status, *, progress=None, **fields):
    value = {"contract_version": 1, "status": status, "updated_at": datetime.now(timezone.utc).isoformat(), **fields}
    _save(Path(directory) / "status.json", value)
    record_event(directory, status, STAGE_MESSAGES.get(status, status), kind="state", **fields)
    if progress:
        progress(value)
    return value


def _failure(directory, error, progress):
    token = current_token()
    if isinstance(error, CancelledError) or (token is not None and token.event.is_set()):
        _state(directory, "cancelled", progress=progress, cancellation_reason=token.reason if token else str(error),
               numerical_status="not_solved", experimental_validation=False)
        return
    _state(directory, "failed", progress=progress, error={"type": type(error).__name__, "message": str(error)},
           experimental_validation=False)


def prepare_case(request, output_dir, *, test_type=None, progress=None, validated_mesh=None):
    """Save original/resolved inputs, quality-audited mesh and hashed solver decks.

    Existing nonempty directories are protected, including prepared or failed
    jobs. Reproduction uses request.json; case.json contains derived values.
    """
    directory = Path(output_dir).resolve()
    if directory.exists() and any(directory.iterdir()):
        raise RuntimeError("Use a new output directory to preserve previous results and prepared inputs")
    case = resolve_case(request, test_type=test_type)
    directory.mkdir(parents=True, exist_ok=True)
    _state(directory, "preparing", progress=progress)
    try:
        check_cancelled()
        replay = {**request, "test_type": case["test_type"]}
        _save(directory / "request.json", replay)
        record_event(directory, "preparing", "Original inputs validated and saved", kind="detail")
        s = case["specimen"]
        check_cancelled()
        mesh = deepcopy(validated_mesh["mesh"]) if validated_mesh else generate_tpms(topology=s["topology"], dimensions_mm=s["dimensions_mm"], cells_per_axis=s["cells_per_axis"],
                             samples_per_cell=s["samples_per_cell"], relative_density=s.get("relative_density", .3),
                             phase_radians=s["phase_radians"])
        check_cancelled()
        volume = mesh["envelope_volume_mm3"]
        warnings = []
        if "shell_wall_thickness_mm" in s:
            thickness = s["shell_wall_thickness_mm"]
            mesh["shell_wall_thickness_mm"] = thickness
            mesh["estimated_relative_density"] = mesh["surface_area_mm2"] * thickness / volume
            mesh["target_relative_density"] = None
            mesh["conservative_contact_envelope_z_mm"] = [-thickness/2, s["dimensions_mm"][2] + thickness/2]
            mesh["thickness_source"] = "Fixed physical thickness; retained across mesh refinements"
        else:
            mesh["thickness_source"] = "Nominal density converted with this mesh's area; freeze the resolved thickness before a mesh comparison"
            warnings.append(mesh["thickness_source"])
        if not 0 < mesh["estimated_relative_density"] < 1:
            raise ValueError("specimen: thin-shell A*t/V density is outside (0,1); reduce thickness")
        thickness_ratio = mesh["shell_wall_thickness_mm"] / min(d/n for d, n in zip(s["dimensions_mm"], s["cells_per_axis"]))
        if thickness_ratio > .15:
            warnings.append("Wall thickness exceeds 15% of the shortest unit-cell length; thin-shell and finite-thickness geometry accuracy require further assessment")
        if not case["contact"]["self_contact"]:
            warnings.append("Self-contact is disabled; folded sheets can pass through each other during crushing")
        mesh["loading_axis"] = case["loading_axis"]
        points = np.asarray(mesh["vertices_mm"])
        faces = np.asarray(mesh["triangles"]) - 1
        lengths = np.linalg.norm(points[faces[:, [1, 2, 0]]] - points[faces], axis=2).ravel()
        mesh["edge_length_statistics_mm"] = {"minimum": float(lengths.min()), "mean": float(lengths.mean()), "maximum": float(lengths.max())}
        check_cancelled()
        metadata = write_deck(directory, mesh, case, case["test_type"])
        if validated_mesh:
            metadata["mesh_validation_reuse"] = {key: validated_mesh[key] for key in ("validation_id", "mesh_sha256")}
            record_event(directory, "preparing", "Reused hash-verified fully validated mesh; solver decks regenerated for exact submitted inputs", kind="detail")
        check_cancelled()
        record_event(directory, "preparing", f"Generated and audited {s['topology']} mesh: {len(mesh['vertices_mm'])} nodes, {len(mesh['triangles'])} shell triangles", kind="detail")
        metadata["warnings"] = warnings
        metadata["geometry"]["sampling_spacing_mm"] = mesh["spacing_mm"]
        metadata["geometry"]["edge_length_statistics_mm"] = mesh["edge_length_statistics_mm"]
        _save(directory / "mesh.json", mesh)
        _save(directory / "case.json", case)
        for key, name in (("case", "case.json"), ("mesh", "mesh.json"), ("request", "request.json"),
                          ("starter", f"{case['test_type']}_0000.rad"), ("engine", f"{case['test_type']}_0001.rad")):
            metadata[key + "_sha256"] = hashlib.sha256((directory / name).read_bytes()).hexdigest()
        metadata["software_versions"] = {name: version(name) for name in ("numpy", "scipy", "scikit-image")}
        _save(directory / "metadata.json", metadata)
        record_event(directory, "preparing", "Solver decks, resolved inputs and SHA256 provenance saved", kind="detail")
        check_cancelled()
        _state(directory, "prepared", progress=progress, test_type=case["test_type"], warnings=warnings,
               node_count=mesh["quality"]["node_count"], triangle_count=mesh["quality"]["triangle_count"],
               numerical_status="not_solved", experimental_validation=False)
    except Exception as error:
        _failure(directory, error, progress)
        raise
    return directory


def run_prepared(directory, solver, *, progress=None):
    """Execute a prepared job once, extract real solver output and record status."""
    directory = Path(directory).resolve()
    check_cancelled()
    state = get_run_status(directory)
    if state["status"] != "prepared":
        raise RuntimeError("Only a prepared job can run; use a new directory for another attempt")
    # Claim this directory atomically if two UI workers submit the same job.
    with (directory / "execution.lock").open("x") as lock:
        lock.write("One execution attempt per prepared job; use a new output directory to retry.\n")
    try:
        check_cancelled()
        metadata = json.loads((directory / "metadata.json").read_text())
        # The solver also verifies both deck hashes. Check the complete physical
        # inputs here before spending time on a solve.
        for key in ("case", "mesh", "request"):
            if hashlib.sha256((directory / f"{key}.json").read_bytes()).hexdigest() != metadata[key + "_sha256"]:
                raise RuntimeError(f"Prepared {key} input changed before solving")
        _state(directory, "solving", progress=progress, test_type=metadata["test_type"])
        csv_path, frames, execution = solver.solve(directory, metadata["test_type"])
        check_cancelled()
        _save(directory / "execution.json", execution)
        _state(directory, "extracting", progress=progress)
        from .cli import process
        analysis = process(directory, csv_path, frames, execution)
        check_cancelled()
        # Completion records execution separately from scientific acceptance.
        commit_completion(lambda: _state(directory, "completed", progress=progress, numerical_status=analysis["numerical_status"],
                          experimental_validation=False, artifacts=_artifacts(directory)))
        return get_run_result(directory)
    except Exception as error:
        _failure(directory, error, progress)
        raise


def run_case(request, output_dir, solver, *, test_type=None, progress=None):
    return run_prepared(prepare_case(request, output_dir, test_type=test_type, progress=progress), solver, progress=progress)


def get_run_status(directory):
    return json.loads((Path(directory) / "status.json").read_text())


def _artifacts(directory):
    return {name: f"{name}.{extension}" for name, extension in (("request", "json"), ("case", "json"), ("mesh", "json"), ("animation", "json.gz"),
            ("metadata", "json"), ("execution", "json"), ("summary", "json"), ("history", "csv"), ("report", "html"))
            if (Path(directory) / f"{name}.{extension}").exists()}


def get_run_result(directory):
    """Return bounded JSON for a UI; large histories/frames stay separate files."""
    directory = Path(directory)
    state = get_run_status(directory)
    value = {"contract_version": 1, "state": state, "artifacts": _artifacts(directory)}
    if state["status"] == "completed":
        value["summary"] = {k: v for k, v in json.loads((directory / "summary.json").read_text()).items() if k != "traces"}
        value["metadata"] = json.loads((directory / "metadata.json").read_text())
    return value
