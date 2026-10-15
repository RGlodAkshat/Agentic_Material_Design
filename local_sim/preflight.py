"""Read-only mesh counts and machine resource observations before job submission.

Counts use the production sampling function. Resource warnings are deliberately
heuristic, and the numeric-data formula is not a peak-memory or output-size model.
"""
from __future__ import annotations

from collections import OrderedDict
from copy import deepcopy
import ctypes
from datetime import datetime, timezone
import hashlib
import itertools
import json
import math
import os
from pathlib import Path
import re
import shutil
import threading

from .config import MAX_GRID_POINTS, resolve_case
from .geometry import sample_mesh_stats
from .monitoring import parse_engine_progress, tail_file


_sampling_gate = threading.Lock()
REFERENCE_NODES = 8688
REFERENCE_TRIANGLES = 16416
CURATED_RUN_IDS = {
    "results/local_v1/impact": "baseline-gyroid",
    "results/local_v1/comparisons/coarse_dt06": "comparison-coarse",
    "results/local_v1/comparisons/coarse_dt03": "comparison-smallstep",
}


class PreflightBusy(RuntimeError):
    """Another preflight is sampling a mesh; the client can retry shortly."""


def canonical_fingerprint(resolved):
    """Match all resolved settings, material and outputs, ignoring only case name."""
    physical = {key: value for key, value in resolved.items() if key != "name"}
    return hashlib.sha256(json.dumps(physical, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def memory_status():
    """Use standard-library OS APIs; return unknown fields rather than inventing."""
    if os.name == "nt":
        class MemoryStatus(ctypes.Structure):
            _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong),
                        ("total_physical", ctypes.c_ulonglong), ("available_physical", ctypes.c_ulonglong),
                        ("total_pagefile", ctypes.c_ulonglong), ("available_pagefile", ctypes.c_ulonglong),
                        ("total_virtual", ctypes.c_ulonglong), ("available_virtual", ctypes.c_ulonglong),
                        ("available_extended", ctypes.c_ulonglong)]
        value = MemoryStatus()
        value.length = ctypes.sizeof(value)
        try:
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(value)):
                return {"memory_total_bytes": int(value.total_physical), "memory_available_bytes": int(value.available_physical),
                        "memory_source": "Windows GlobalMemoryStatusEx; physical RAM at preflight time"}
        except (AttributeError, OSError):
            pass
    else:
        try:
            data = {}
            for line in Path("/proc/meminfo").read_text().splitlines():
                name, value = line.split(":", 1)
                data[name] = int(value.split()[0]) * 1024
            return {"memory_total_bytes": data.get("MemTotal"), "memory_available_bytes": data.get("MemAvailable"),
                    "memory_source": "Linux /proc/meminfo; physical RAM at preflight time"}
        except (OSError, ValueError):
            try:
                page = os.sysconf("SC_PAGE_SIZE")
                return {"memory_total_bytes": int(page * os.sysconf("SC_PHYS_PAGES")),
                        "memory_available_bytes": int(page * os.sysconf("SC_AVPHYS_PAGES")),
                        "memory_source": "POSIX sysconf physical pages; available RAM may be conservative"}
            except (AttributeError, OSError, ValueError):
                pass
    return {"memory_total_bytes": None, "memory_available_bytes": None, "memory_source": "Physical RAM observation unavailable"}


def resource_status(path, solver):
    existing = Path(path).resolve()
    while not existing.exists() and existing.parent != existing:
        existing = existing.parent
    try:
        disk = shutil.disk_usage(existing)
        disk_fields = {"free_disk_bytes": disk.free, "disk_total_bytes": disk.total,
                       "disk_source": f"Free space on the volume containing {existing}"}
    except OSError:
        disk_fields = {"free_disk_bytes": None, "disk_total_bytes": None, "disk_source": "Free disk-space observation unavailable"}
    return {"solver_threads": solver.get("threads", 0), "logical_cores": os.cpu_count(),
            "solver_available": bool(solver.get("available")), "solver_target": solver.get("target"),
            "solver_compute": "CPU / OpenMP", "gpu_role": "Browser WebGL rendering when hardware acceleration is available; no GPU finite-element compute is configured",
            **memory_status(), **disk_fields,
            "observed_at": datetime.now(timezone.utc).isoformat()}


def heuristic_warnings(mesh, outputs, resources, resolved=None):
    warnings = []

    def add(code, level, message, recommendation):
        warnings.append({"code": code, "level": level, "message": message, "recommendation": recommendation})

    grid = mesh["grid_guard_fraction"]
    if grid >= .75:
        add("sampling_budget", "high" if grid >= .9 else "caution",
            f"The sampling grid uses {grid:.0%} of the {MAX_GRID_POINTS:,}-point preparation guard. This is a heuristic workload warning, not a measured memory forecast.",
            "Reduce samples per cell or unit cells per axis, or increase target sampling-grid spacing.")
    ratio = mesh["reference_triangle_ratio"]
    if ratio >= 2:
        add("mesh_size", "high" if ratio >= 8 else "caution",
            f"This mesh has {ratio:.1f} times the triangles of the 16,416-triangle comparison mesh. This is a mesh-size ratio, not a solve-time estimate.",
            "For an initial run, lower samples per cell or cell counts; retain the required physical wall definition when planning later comparisons.")
    if resolved is not None:
        sampling = resolved["specimen"]["samples_per_cell"]
        if sampling >= 10:
            add("fine_sampling", "high" if sampling >= 20 else "caution",
                f"Sampling uses {sampling} intervals per cell, finer than the 8-interval comparison mesh. More elements and potentially smaller stable steps can increase work substantially; this is not a runtime prediction.",
                "Use 8 intervals per cell as a practical full-specimen starting mesh or the separate one-cell 6-interval smoke case for setup checks. Refine only as required by your convergence study.")
        kind = resolved["test_type"]
        total = resolved[kind]["duration_s"]
        if total > .05 or (kind == "impact" and total > .03):
            add("long_simulation_window", "caution",
                f"The requested physical simulation window is {total:g} s. A longer explicit window requires more stable integration steps; output counts alone do not control solve time.",
                "Confirm that the window is needed to capture the physical event and hold/rebound. Shorten only when the required response is still fully captured.")
    frames = outputs["requested_frames"]
    if frames > 120:
        add("animation_count", "high" if frames > 1000 else "caution",
            f"About {frames:,} requested frames increase native conversion, stored data and browser work independently of solver accuracy.",
            "Lower animation intervals for an initial run; keep history intervals appropriate for the response you need to analyze.")
    if outputs["requested_history_records"] > 20001:
        add("history_count", "caution", "The requested history contains more than 20,000 intervals, increasing history and CSV processing.",
            "Reduce history intervals if that temporal output density is unnecessary; this does not change the solver's stable integration time step.")
    numeric = outputs["animation_numeric_bytes"]
    available = resources.get("memory_available_bytes")
    if available and numeric > available * .1:
        fraction = numeric / available
        add("numeric_data_ram", "high" if fraction > .25 else "caution",
            f"Bare animation numbers alone represent {fraction:.0%} of currently available physical RAM. Actual application memory includes substantial additional overhead; this is a heuristic screen, not peak RAM.",
            "Reduce animation intervals and/or mesh resolution, and close memory-heavy applications before a large run.")
    free = resources.get("free_disk_bytes")
    if free and numeric > free * .1:
        fraction = numeric / free
        add("numeric_data_disk", "high" if fraction > .25 else "caution",
            f"Bare animation numbers alone represent {fraction:.0%} of current free disk space. Raw native, VTK and JSON files add overhead; compression changes final sizes.",
            "Reduce animation intervals or mesh resolution, or make more free space on the run volume before starting.")
    if not resources.get("solver_available"):
        add("solver_unavailable", "caution", "A ready native solver is not currently reported. Preflight counts and mesh preparation remain available.",
            "Configure the OpenCourant installation and restart the server before requesting a native solve.")
    threads, cores = resources.get("solver_threads"), resources.get("logical_cores")
    if threads and cores and threads > cores:
        add("thread_oversubscription", "caution", "Configured solver threads exceed the machine's reported logical CPU count.",
            "Restart the server with a lower thread count and compare actual timings for the intended mesh; extra threads may add overhead.")
    if available is None:
        add("memory_unknown", "caution", "Available physical RAM could not be measured, so the RAM resource screen is unavailable.",
            "Inspect the operating system's memory monitor before starting a large run.")
    elif available == 0:
        add("no_available_ram", "high", "The operating system currently reports no available physical RAM.",
            "Close memory-heavy applications and recheck resources before starting a run; this screen does not estimate pagefile capacity.")
    if free == 0:
        add("disk_full", "high", "The run volume reports no free disk space.", "Free disk space before starting a simulation.")
    return warnings


class PreflightService:
    def __init__(self, root, jobs_root, *, cache_size=8, saved_lookup_limit=64):
        self.root = Path(root)
        self.jobs = Path(jobs_root)
        self.cache_size = max(1, min(16, cache_size))
        self.saved_lookup_limit = max(0, min(64, saved_lookup_limit))
        self.cache = OrderedDict()
        self.cache_lock = threading.Lock()

    def _mesh(self, specimen):
        key = json.dumps({name: specimen[name] for name in ("topology", "dimensions_mm", "cells_per_axis", "samples_per_cell", "phase_radians")}, sort_keys=True)
        with self.cache_lock:
            cached = self.cache.get(key)
            if cached is not None:
                self.cache.move_to_end(key)
                return deepcopy(cached), True
        if not _sampling_gate.acquire(blocking=False):
            raise PreflightBusy("Another mesh preflight is being sampled. Retry this review shortly; no job has been created.")
        try:
            # Only retain scalar counts, spacing and small grid descriptors.
            stats = sample_mesh_stats(specimen)
            with self.cache_lock:
                self.cache[key] = deepcopy(stats)
                self.cache.move_to_end(key)
                while len(self.cache) > self.cache_size:
                    self.cache.popitem(last=False)
            return stats, False
        finally:
            _sampling_gate.release()

    def _previous_time(self, fingerprint, threads):
        if not threads or not self.saved_lookup_limit:
            return None
        candidates = itertools.chain(
            self.jobs.glob("*/run/execution.json"),
            (self.root / "results/local_v1/impact/execution.json",),
            (self.root / "results/local_v1/comparisons").glob("*/execution.json"))
        for execution_path in itertools.islice(candidates, self.saved_lookup_limit):
            directory = execution_path.parent
            try:
                paths = [execution_path, directory / "case.json", directory / "summary.json"]
                if any(not path.is_file() or path.stat().st_size > 1_048_576 for path in paths):
                    continue
                status_path = directory / "status.json"
                if status_path.exists() and json.loads(status_path.read_text(encoding="utf-8")).get("status") != "completed":
                    continue
                execution = json.loads(execution_path.read_text(encoding="utf-8"))
                if execution.get("threads") != threads or not execution.get("solver_completed"):
                    continue
                previous_case = json.loads(paths[1].read_text(encoding="utf-8"))
                if canonical_fingerprint(previous_case) != fingerprint:
                    continue
                engines = [record for record in execution.get("runs", []) if record.get("tool") == "engine" and record.get("exit_code") == 0]
                if len(engines) != 1:
                    continue
                elapsed = engines[0].get("elapsed_s")
                if isinstance(elapsed, bool) or not isinstance(elapsed, (int, float)) or not math.isfinite(elapsed) or elapsed < 0:
                    continue
                relative = directory.relative_to(self.root).as_posix() if directory.is_relative_to(self.root) else ""
                identifier = directory.parent.name if directory.name == "run" else CURATED_RUN_IDS.get(relative)
                if identifier is None:
                    continue  # Only link historical evidence exposed by the website.
                return {"engine_elapsed_s": elapsed, "threads": threads,
                        "run_id": identifier,
                        "scope": "Previously measured engine time for the exact resolved settings and thread count; excludes preparation, conversion and reporting. Not a prediction or ETA."}
            except (OSError, ValueError, TypeError, KeyError):
                continue
        return None

    def _previous_progress(self, fingerprint, threads, duration_s):
        """Extrapolate only a matching recorded pace, never an invented new ETA."""
        if not threads or not self.saved_lookup_limit:
            return None
        paths = list(itertools.islice(self.jobs.glob("*/run/case.json"), self.saved_lookup_limit))

        def modified(path):
            try:
                return (path.parent / "engine.log").stat().st_mtime
            except OSError:
                return 0

        for case_path in sorted(paths, key=modified, reverse=True):
            directory = case_path.parent
            try:
                if case_path.stat().st_size > 1_048_576:
                    continue
                case = json.loads(case_path.read_text(encoding="utf-8"))
                if canonical_fingerprint(case) != fingerprint:
                    continue
                state_path = directory / "status.json"
                if not state_path.is_file() or state_path.stat().st_size > 1_048_576:
                    continue
                state = json.loads(state_path.read_text(encoding="utf-8"))
                if state.get("status") not in ("cancelled", "solving", "cancelling"):
                    continue
                log_path = directory / "engine.log"
                with log_path.open("rb") as stream:
                    head = stream.read(65536).decode("utf-8", errors="replace")
                header_threads = set(int(count) for count in re.findall(r"NUMBER OF HMPP PROCESSES\s+(\d+)", head))
                if header_threads != {threads}:
                    continue
                progress = parse_engine_progress((tail_file(log_path) or {}).get("text", ""), duration_s)
                elapsed, simulated = progress["engine_elapsed_s"], progress["simulated_time_s"]
                if progress["normal_termination"] or not progress["cycles"] or progress["cycles"] < 1000 or not elapsed or not simulated or simulated <= 0 or elapsed <= 0 or simulated > duration_s:
                    continue
                return {"run_id": directory.parent.name, "recorded_status": state["status"],
                        "cycles": progress["cycles"], "simulated_time_s": simulated, "time_step_s": progress["time_step_s"],
                        "engine_elapsed_s": elapsed, "coverage_fraction": simulated / duration_s,
                        "projected_engine_total_s": elapsed * duration_s / simulated, "threads": threads,
                        "scope": "Projection of recorded pace for exactly matching resolved inputs and verified thread count; not a current ETA. Excludes preparation, conversion and reporting. Contact, changing stable steps and machine load can change the pace."}
            except (OSError, ValueError, TypeError, KeyError):
                continue
        return None

    def evaluate(self, request, *, solver=None):
        # This guard happens before the sampling helper or any grid allocation.
        resolved = resolve_case(request)
        fingerprint = canonical_fingerprint(resolved)
        mesh, cached = self._mesh(resolved["specimen"])
        mesh.update(grid_points=math.prod(mesh["grid_shape"]), max_grid_points=MAX_GRID_POINTS,
                    grid_guard_fraction=math.prod(mesh["grid_shape"]) / MAX_GRID_POINTS,
                    approximate_shell_dofs=6 * mesh["node_count"],
                    through_thickness_integration_points=5 * mesh["triangle_count"],
                    quality_audit_pending=True,
                    count_method="Exact production scalar-field sampling and marching-cubes node/triangle counts before projection and quality audit",
                    reference_node_ratio=mesh["node_count"] / REFERENCE_NODES,
                    reference_triangle_ratio=mesh["triangle_count"] / REFERENCE_TRIANGLES,
                    reference_node_count=REFERENCE_NODES, reference_triangle_count=REFERENCE_TRIANGLES,
                    sampling_cache_hit=cached)
        frames = resolved["animation_intervals"] + 1
        nodes, triangles = mesh["node_count"], mesh["triangle_count"]
        outputs = {"requested_frames": frames, "requested_history_records": resolved["history_intervals"] + 1,
                   "animation_numeric_bytes": 8 * (frames * (4 * nodes + triangles) + 3 * nodes + 3 * triangles),
                   "animation_numeric_bytes_formula": "8 × [F × (4N + T) + 3N + 3T] bytes; N nodes, T triangles, F requested frames"}
        resources = resource_status(self.jobs, solver or {})
        outputs["numeric_to_available_ram_fraction"] = outputs["animation_numeric_bytes"] / resources["memory_available_bytes"] if resources.get("memory_available_bytes") else None
        outputs["numeric_to_free_disk_fraction"] = outputs["animation_numeric_bytes"] / resources["free_disk_bytes"] if resources.get("free_disk_bytes") else None
        warnings = heuristic_warnings(mesh, outputs, resources, resolved)
        level = "high" if any(warning["level"] == "high" for warning in warnings) else "caution" if warnings else "normal"
        return {"request_fingerprint": fingerprint, "resolved": resolved, "mesh": mesh, "outputs": outputs,
                "resources": resources, "risk": {"level": level, "label": "Heuristic resource screen; not a safety guarantee or runtime forecast"},
                "warnings": warnings, "previous_engine_measurement": self._previous_time(fingerprint, resources["solver_threads"]),
                "previous_engine_progress": self._previous_progress(fingerprint, resources["solver_threads"], resolved[resolved["test_type"]]["duration_s"]),
                "suggested_profiles": [
                    {"id": "quick_setup", "label": "Separate quick setup check", "topology": "gyroid", "dimensions_mm": [20, 20, 20], "cells_per_axis": [1, 1, 1], "samples_per_cell": 6, "node_count": 236, "triangle_count": 368, "suggested_threads": 1,
                     "scope": "A different small specimen for operational checks; it does not replace a full physical experiment or establish accuracy."},
                    {"id": "full_starting_mesh", "label": "Full-specimen starting mesh", "topology": "gyroid", "dimensions_mm": [50, 50, 50], "cells_per_axis": [3, 3, 3], "samples_per_cell": 8, "node_count": 8688, "triangle_count": 16416, "suggested_threads": 4,
                     "scope": "A practical starting mesh and thread count, not an accuracy or speed optimum. Keep physical inputs fixed for numerical comparisons."},
                    {"id": "finer_mesh", "label": "Finer mesh for a justified refinement study", "topology": "gyroid", "dimensions_mm": [50, 50, 50], "cells_per_axis": [3, 3, 3], "samples_per_cell": 10, "node_count": 13800, "triangle_count": 26352, "suggested_threads": 4,
                     "scope": "Higher cost can come from more elements and smaller stable steps. Use recorded timings and convergence requirements; not a default speed recommendation."}
                ],
                "assumptions": [
                    "Preflight creates no job, writes no result files and runs no native solver. Raw geometry counts are exact for the same sampling; Prepare still performs projection, smoothing, connectivity and quality audits and can reject this mesh.",
                    "Approximately six shell degrees of freedom per specimen node before constraints; platen and other auxiliary solver data are excluded. Five through-thickness integration sites per triangle, not multiplied by unknown integration time steps.",
                    "Requested animation frames and history records use intervals + 1 as an output-count expectation. Actual native periodic output counts can differ slightly.",
                    "Animation numeric bytes assume float64 displacement (3N), projected nodal stress (N) and cell stress (T) per frame plus initial coordinates (3N) and triangle indices (3T).",
                    "The numeric-data amount excludes JSON representation, Python objects, solver/native work arrays, converter/VTK files, fixture data, other fields, report copies and compression. It is neither a peak-RAM estimate nor a total-disk forecast.",
                    "Resource readings are a snapshot, not a reservation. Warning thresholds are heuristic: numeric data above 10%/25% of available RAM or free disk, grid above 75%/90% of its guard, mesh above 2×/8× the comparison triangles, and large output counts.",
                    "Explicit solver duration depends on the stable time step, material wave speed, thickness, contact and deformation. Mesh ratios are not runtime ratios. A historical pace projection is shown only for exactly matching resolved settings and a verified thread count; it is not a current ETA.",
                    "Suggested profile counts are measured for their listed Gyroid geometry and topology-default phase. They are starting points, not universal accuracy optima, and never change your physical inputs automatically."
                ]}
