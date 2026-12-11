"""Loopback-only website and local worker for the existing simulation pipeline.

Run ``python -m local_sim.web``. No database, build tools, CDN or hosting account
is required. Curated results are read-only; new jobs live under runs/web/.
"""
from __future__ import annotations

import argparse
import base64
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import csv
import errno
from datetime import datetime, timezone
import gzip
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
import os
from pathlib import Path
import platform
import re
import socket
import subprocess
import threading
import time
from urllib.parse import unquote, urlsplit
import uuid

from .config import get_capabilities, resolve_case
from .monitoring import LOG_FILES, progress_snapshot
from .pipeline import _save, _state, get_run_status, prepare_case, run_prepared
from .solver import Solver
from .preflight import PreflightService
from .fileio import read_text


ROOT = Path(__file__).resolve().parents[1]
PROJECT = {
    "title": "Virtual Simulation of TPMS Lattice Structures Under Compression and Drop Impact",
    "subtitle": "Dual Degree Project Simulation Report",
    "author": "Akshat Kumar", "roll_number": "22B4513", "supervisor": "Prof. Alankar",
    "department": "Department of Mechanical Engineering", "institution": "Indian Institute of Technology Bombay",
    "report_date": "July 31, 2026", "status": "Simulation-only preliminary report",
    "material_note": "Material parameters are assumed until calibrated against printed PLA controls.",
}
from .cancellation import CancellationToken, CancelledError, CancellationConflict, cancellation_scope, check_cancelled, commit_completion

TERMINAL = {"prepared", "completed", "failed", "cancelled"}
ARTIFACT_NAMES = {"request.json", "case.json", "mesh.json", "metadata.json", "execution.json", "status.json",
                  "history.csv", "summary.json", "animation.json.gz", "report.html", "verification.json",
                  "starter.log", "engine.log", "starter.stderr.log", "engine.stderr.log"}
ARTIFACT_NAMES.update(LOG_FILES)
ARTIFACT_NAMES |= {f"{kind}_{stage}.{extension}" for kind in ("impact", "compression") for stage in ("0000", "0001") for extension in ("rad", "out")}


def _json(path, default=None):
    return json.loads(read_text(path)) if path.is_file() else deepcopy(default)


def replay_request(case, mesh=None):
    """Convert legacy/derived inputs to editable schema 2, retaining actual values."""
    mesh = mesh or {}
    if case.get("schema_version") == 2 and "sampling_grid_points" not in case.get("specimen", {}):
        return deepcopy(case)
    resolved = resolve_case(case) if "schema_version" not in case else case
    specimen = resolved["specimen"]
    request = {key: deepcopy(resolved[key]) for key in ("name", "test_type", "loading_axis", "contact", "numerics",
                                                       "time_step_scale", "history_intervals", "animation_intervals")}
    request["schema_version"] = 2
    request["specimen"] = {key: deepcopy(specimen[key]) for key in ("topology", "dimensions_mm", "cells_per_axis",
                                                                  "phase_radians")}
    if "mesh_size_mm" in specimen:
        request["specimen"]["mesh_size_mm"] = specimen["mesh_size_mm"]
    else:
        request["specimen"]["samples_per_cell"] = specimen["samples_per_cell"]
    # Legacy fixed-thickness specimens must never switch back to density mode.
    wall_key = "shell_wall_thickness_mm" if "shell_wall_thickness_mm" in specimen else "relative_density"
    request["specimen"][wall_key] = specimen[wall_key]
    material = resolved["material"]
    request["material"] = {key: deepcopy(material[key]) for key in ("name", "model", "density_kg_m3", "youngs_modulus_mpa", "poissons_ratio", "plastic_curve") if key in material}
    request["material"]["id"] = "custom"
    impact = resolved["impact"]
    request["impact"] = {key: impact[key] for key in ("impactor_mass_kg", "initial_gap_mm", "duration_s")}
    speed_key = "drop_height_mm" if "drop_height_mm" in impact else "initial_velocity_mm_s"
    request["impact"][speed_key] = impact[speed_key]
    compression = resolved["compression"]
    request["compression"] = {"displacement_mm": compression["displacement_mm"],
                              "duration_s": compression["loading_duration_s"],
                              "hold_duration_s": compression["hold_duration_s"], "platen_mass_kg": compression["platen_mass_kg"]}
    return request


class SimulationApp:
    def __init__(self, root=ROOT, *, solver=None, solver_message=None, jobs_root=None):
        self.root = Path(root).resolve()
        self.web = self.root / "web"
        self.jobs = Path(jobs_root).resolve() if jobs_root is not None else self.root / "runs" / "web"
        self.preflight = PreflightService(self.root, self.jobs)
        self.solver = solver
        self.solver_message = solver_message
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="simulation")
        self.lock = threading.Lock()
        self.active_job_id = None
        self.cancellations = {}
        self.submissions = {}
        self._agent = None
        self._agent_init_lock = threading.Lock()
        self._printing = None
        self._printing_init_lock = threading.Lock()
        self._solver_status_cache = (0, None)
        self.curated = {}
        for identifier, name, relative in (
            ("baseline-gyroid", "Verified Gyroid · PLA · drop impact", "results/local_v1/impact"),
            ("comparison-coarse", "Gyroid · coarse mesh · time step 0.6", "results/local_v1/comparisons/coarse_dt06"),
            ("comparison-smallstep", "Gyroid · coarse mesh · time step 0.3", "results/local_v1/comparisons/coarse_dt03"),
        ):
            directory = self.root / relative
            if (directory / "summary.json").is_file():
                self.curated[identifier] = (name, directory)
        self._recover_jobs()

    def _recover_jobs(self):
        # Graceful shutdown waits for a worker. An abrupt exit must not leave
        # a stale "running" badge or imply that its incomplete output is usable.
        for manifest in self.jobs.glob("*/job.json"):
            job = _json(manifest)
            if job.get("submission_key"):
                self.submissions[job["submission_key"]] = job["id"]
            run = manifest.parent / "run"
            state = _json(run / "status.json", job)
            if state.get("status") not in TERMINAL:
                error = {"type": "InterruptedJob", "message": "The local server stopped before this job finished. Review its logs and create a new run."}
                job.update(status="failed", error=error)
                _save(manifest, job)
                if (run / "status.json").exists():
                    _state(run, "failed", error=error, experimental_validation=False)

    def close(self):
        if self._agent is not None:
            self._agent.close()
        self.executor.shutdown(wait=True)
        if self._printing is not None:
            self._printing.close()

    @property
    def printing(self):
        with self._printing_init_lock:
            if self._printing is None:
                from .printing import PrintExportService
                self._printing = PrintExportService(self)
            return self._printing

    @property
    def agent(self):
        with self._agent_init_lock:
            if self._agent is None:
                from .agent import AgentService
                self._agent = AgentService(self, self.jobs / "_agent")
            return self._agent

    def find_submission(self, key):
        return self.submissions.get(key)

    def solver_status(self):
        now, cached = self._solver_status_cache
        if time.monotonic() - now < 3 and cached is not None:
            return {**cached, "active_job_id": self.active_job_id}
        status = {"configured": self.solver is not None, "available": False,
                  "message": self.solver_message or "No solver configured. Mesh preparation and saved results are available.",
                  "threads": getattr(self.solver, "threads", 0), "target": getattr(self.solver, "target", None)}
        if self.solver:
            try:
                for name in ("starter", "engine", "th_to_csv", "anim_to_vtk"):
                    self.solver._executable(name)
                if self.solver.lima_instance:
                    check = subprocess.run([self.solver.limactl, "list", "--json", self.solver.lima_instance], capture_output=True, text=True, timeout=5)
                    records = [json.loads(line) for line in check.stdout.splitlines() if line.strip()]
                    ready = check.returncode == 0 and any(record.get("status") == "Running" for record in records)
                    status.update(available=ready, message=("Existing Mac solver VM is running." if ready else "Start the existing Mac solver VM to run simulations. Mesh preparation and saved results work now."))
                else:
                    status.update(available=True, message="Native solver ready. New simulations run on the CPU.")
            except (OSError, ValueError, subprocess.TimeoutExpired) as error:
                status["message"] = f"Solver unavailable: {error}. Mesh preparation and saved results work now."
        self._solver_status_cache = (time.monotonic(), status)
        return {**status, "active_job_id": self.active_job_id}

    def directory(self, identifier):
        if identifier in self.curated:
            return self.curated[identifier][1]
        if not re.fullmatch(r"[a-f0-9]{12}", identifier):
            raise FileNotFoundError("Unknown simulation run")
        directory = self.jobs / identifier
        if not (directory / "job.json").is_file():
            raise FileNotFoundError("Unknown simulation run")
        return directory / "run"

    def state(self, identifier):
        directory = self.directory(identifier)
        if identifier in self.curated:
            summary = _json(directory / "summary.json")
            return {"status": "completed", "numerical_status": summary["numerical_status"], "experimental_validation": False}
        job = _json(directory.parent / "job.json")
        state = _json(directory / "status.json", {"status": job["status"], "error": job.get("error")})
        token = self.cancellations.get(identifier)
        state["worker_stopped"] = self.active_job_id != identifier
        if token is not None and token.event.is_set() and self.active_job_id == identifier:
            state.update(status="cancelling", cancellation_reason=token.reason, worker_stopped=False)
        return state

    def run_detail(self, identifier):
        directory = self.directory(identifier)
        readonly = identifier in self.curated
        job = {} if readonly else _json(directory.parent / "job.json")
        case = _json(directory / "case.json")
        request = _json(directory / "request.json", job.get("request"))
        if request is None and case:
            request = replay_request(case)
        metadata = _json(directory / "metadata.json", {})
        if case and "geometry" not in metadata:
            specimen = case["specimen"]
            metadata["geometry"] = {"topology": specimen.get("topology", "gyroid"),
                                    "dimensions_mm": specimen.get("dimensions_mm", [specimen.get("size_mm")] * 3),
                                    "cells_per_axis": specimen["cells_per_axis"], "samples_per_cell": specimen["samples_per_cell"]}
        def artifact_key(name):
            if name.endswith(".log"):
                return name.replace(".stderr.log", "_stderr").replace(".log", "_log")
            if name.endswith(".rad"):
                return name.replace(".", "_")
            return name.split(".")[0]
        artifacts = {artifact_key(name): f"/api/runs/{identifier}/artifacts/{name}" for name in sorted(ARTIFACT_NAMES) if (directory / name).is_file()}
        return {"id": identifier, "name": self.curated[identifier][0] if readonly else job["name"],
                "read_only": readonly, "state": self.state(identifier), "request": request, "case": case,
                "metadata": metadata, "summary": _json(directory / "summary.json"), "artifacts": artifacts,
                "created_at": datetime.fromtimestamp((directory / "summary.json").stat().st_mtime, timezone.utc).isoformat() if readonly else job["created_at"]}

    def list_runs(self):
        identifiers = list(self.curated) + [p.parent.name for p in sorted(self.jobs.glob("*/job.json"), key=lambda p: p.stat().st_mtime, reverse=True)]
        runs = []
        for identifier in identifiers:
            detail = self.run_detail(identifier)
            case = detail.get("request") or detail.get("case") or {}
            quality = detail["metadata"].get("geometry_quality", {})
            runs.append({key: detail[key] for key in ("id", "name", "read_only", "created_at")}
                        | {"status": detail["state"]["status"], "numerical_status": detail["state"].get("numerical_status", "not_solved"),
                           "test_type": case.get("test_type", detail["metadata"].get("test_type", "impact")),
                           "topology": case.get("specimen", {}).get("topology", "gyroid"), "node_count": quality.get("node_count")})
        return runs

    def bootstrap(self):
        examples = [{"id": p.stem, "name": p.stem.replace("_", " ").capitalize(), "request": _json(p)}
                    for p in sorted((self.root / "params" / "local_simulation").glob("*.json"))]
        return {"project": PROJECT, "capabilities": get_capabilities(), "solver": self.solver_status(),
                "examples": examples, "runs": self.list_runs()}

    def submit(self, request, action, *, submission_key=None):
        if action not in ("prepare", "run"):
            raise ValueError("action: choose prepare or run")
        resolved = resolve_case(request)
        if action == "run" and not self.solver_status()["available"]:
            raise RuntimeError(self.solver_status()["message"])
        with self.lock:
            if submission_key:
                if not re.fullmatch(r"campaign:[a-f0-9]{12}:\d{1,2}", submission_key):
                    raise ValueError("Invalid campaign submission key")
                existing = self.find_submission(submission_key)
                if existing:
                    old = _json(self.directory(existing).parent / "job.json")
                    if old["action"] != action or old["request"] != request:
                        raise RuntimeError("This submission key already refers to different inputs")
                    return {"id": existing, "state": self.state(existing), "reused": True}
            if self.active_job_id:
                raise RuntimeError("Another job is in progress. Wait for it to finish before starting a new one.")
            identifier = uuid.uuid4().hex[:12]
            directory = self.jobs / identifier
            directory.mkdir(parents=True)
            _save(directory / "job.json", {"id": identifier, "name": resolved["name"], "action": action,
                  "created_at": datetime.now(timezone.utc).isoformat(), "request": deepcopy(request), "status": "queued",
                  **({"submission_key": submission_key} if submission_key else {})})
            if submission_key:
                self.submissions[submission_key] = identifier
            self.active_job_id = identifier
            self.cancellations[identifier] = CancellationToken()
            try:
                self.executor.submit(self._work, identifier, action)
            except Exception as error:
                self.active_job_id = None
                self.cancellations.pop(identifier, None)
                job = _json(directory / "job.json")
                job.update(status="failed", error={"type": type(error).__name__, "message": str(error)})
                _save(directory / "job.json", job)
                raise
        return {"id": identifier, "state": {"status": "queued"}}

    def solve_prepared(self, identifier):
        if identifier in self.curated:
            raise ValueError("Curated runs are read-only. Load their inputs to create a new run.")
        if self.state(identifier)["status"] != "prepared":
            raise ValueError("Only a prepared job can be solved")
        if not self.solver_status()["available"]:
            raise RuntimeError(self.solver_status()["message"])
        with self.lock:
            if self.active_job_id:
                raise RuntimeError("Another job is in progress. Wait for it to finish.")
            # Cancellation can mark an inactive prepared run while the caller
            # checks solver availability. Recheck under the same admission lock.
            if self.state(identifier)["status"] != "prepared":
                raise ValueError("Only a prepared job can be solved")
            self.active_job_id = identifier
            self.cancellations[identifier] = CancellationToken()
            try:
                self.executor.submit(self._work, identifier, "solve")
            except Exception:
                self.active_job_id = None
                self.cancellations.pop(identifier, None)
                raise
        return {"id": identifier, "state": {"status": "queued"}}

    def cancel(self, identifier):
        """Request cancellation; a running worker owns final cleanup and status."""
        directory = self.directory(identifier)
        if identifier in self.curated:
            raise PermissionError("Curated reference runs are read-only and cannot be cancelled")
        with self.lock:
            state = self.state(identifier)
            if state["status"] == "cancelled":
                return {"id": identifier, "state": state, "active_job_id": self.active_job_id,
                        "message": "This run is already cancelled; its saved evidence is retained."}
            if state["status"] in ("completed", "failed"):
                raise CancellationConflict(f"This run is already {state['status']}. Its recorded result is retained; reset the form to begin a new case.")
            token = self.cancellations.get(identifier)
            if self.active_job_id == identifier and token is not None:
                if self.solver and self.solver.lima_instance and state["status"] in ("solving", "extracting"):
                    raise CancellationConflict("Cancellation of a remote Lima solver process is not supported; allow that remote job to finish. Native Windows cancellation is available.")
                if not token.request():
                    raise CancellationConflict("This operation has already finished. Refresh its final state before resetting the form.")
                return {"id": identifier, "state": self.state(identifier), "active_job_id": identifier,
                        "message": "Cancellation requested. Waiting for the worker and its native process tree to stop; inputs and logs will be retained."}
            if state["status"] != "prepared":
                raise CancellationConflict("This run has no active worker to cancel. Refresh its saved state.")
            _state(directory, "cancelled", cancellation_reason="Prepared case cancelled by the user. Mesh, inputs and logs are retained.",
                   numerical_status="not_solved", experimental_validation=False)
            manifest = directory.parent / "job.json"
            job = _json(manifest)
            job["status"] = "cancelled"
            _save(manifest, job)
            return {"id": identifier, "state": self.state(identifier), "active_job_id": self.active_job_id,
                    "message": "Prepared case cancelled. Its saved inputs and mesh remain in the archive."}

    def _work(self, identifier, action):
        directory = self.directory(identifier)
        manifest = directory.parent / "job.json"
        job = _json(manifest)
        token = self.cancellations[identifier]
        try:
            with cancellation_scope(token):
                try:
                    check_cancelled()
                    if action != "solve":
                        loader = getattr(self, "validated_mesh_loader", None)
                        cached = loader(job["request"]) if loader else None
                        if cached:
                            prepare_case(job["request"], directory, validated_mesh=cached)
                        else:
                            prepare_case(job["request"], directory)
                    check_cancelled()
                    if action != "prepare":
                        run_prepared(directory, self.solver)
                    else:
                        commit_completion(lambda: None)
                except Exception as error:
                    directory.mkdir(exist_ok=True)
                    if isinstance(error, CancelledError) or token.event.is_set():
                        _state(directory, "cancelled", cancellation_reason=token.reason, numerical_status="not_solved", experimental_validation=False)
                    elif not (directory / "status.json").exists() or _json(directory / "status.json").get("status") != "failed":
                        _state(directory, "failed", error={"type": type(error).__name__, "message": str(error)}, experimental_validation=False)
        finally:
            with self.lock:
                state = _json(directory / "status.json", {"status": "failed"})
                job.update(status=state["status"])
                if state.get("error"):
                    job["error"] = state["error"]
                try:
                    _save(manifest, job)
                finally:
                    self.cancellations.pop(identifier, None)
                    if self.active_job_id == identifier:
                        self.active_job_id = None

    def animation(self, identifier):
        directory = self.directory(identifier)
        if (directory / "animation.json.gz").is_file():
            return (directory / "animation.json.gz").read_bytes()
        report = directory / "report.html"
        if not report.is_file():
            raise FileNotFoundError("Actual solver animation is unavailable for this run")
        # The original curated report already contains actual, validated solver
        # frames. Read its payload without inventing frames or rerunning physics.
        document = report.read_text(encoding="utf-8")
        match = re.search(r'<script type="application/json" id="payload">(.*?)</script>', document, re.DOTALL)
        if not match:
            raise FileNotFoundError("Actual solver animation payload is unavailable")
        encoded = json.loads(match[1])
        if encoded.get("encoding") != "gzip-base64":
            raise ValueError("Unsupported animation encoding")
        original = json.loads(gzip.decompress(base64.b64decode(encoded["data"])))
        animation = original.get("animation")
        if not animation:
            raise FileNotFoundError("No recorded animation frames")
        frames = {k: v for k, v in animation.items() if k not in ("vertices", "triangles")}
        return gzip.compress(json.dumps({"contract_version": 1, "mesh_file": "mesh.json", "mesh_index_base": 1,
                                        "frame_fixture_index_base": 0, "frames": frames}, separators=(",", ":")).encode(), compresslevel=1, mtime=0)


class Handler(BaseHTTPRequestHandler):
    server_version = "TPMSLocal/1"

    @property
    def app(self):
        return self.server.app

    def _trusted(self):
        target = urlsplit("http://" + self.headers.get("Host", ""))
        if target.hostname not in ("127.0.0.1", "localhost", "::1") or target.username is not None or target.password is not None:
            raise PermissionError("This application accepts localhost requests only")
        origin = self.headers.get("Origin")
        if origin:
            source = urlsplit(origin)
            # SSH forwarding can expose this server on a different laptop port.
            # Compare the browser origin with its requested localhost authority,
            # not the port on the remote listening socket. Host remains loopback
            # only, and a different browser host or port is still rejected.
            if (source.scheme != "http" or source.hostname != target.hostname or
                    (source.port if source.port is not None else 80) !=
                    (target.port if target.port is not None else 80)):
                raise PermissionError("Cross-origin requests are not allowed")

    def _body(self):
        if self.headers.get("Content-Type", "").split(";")[0] != "application/json":
            raise ValueError("Send application/json")
        size = int(self.headers.get("Content-Length", "0"))
        if not 0 < size <= 1_048_576:
            raise ValueError("JSON request must be between 1 byte and 1 MB")
        value = json.loads(self.rfile.read(size))
        if not isinstance(value, dict):
            raise ValueError("Expected a JSON object")
        return value

    def _send(self, data, content_type="application/json", *, status=200, encoding=None, attachment=None):
        if not isinstance(data, bytes):
            data = json.dumps(data, allow_nan=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-cache")
        if encoding:
            self.send_header("Content-Encoding", encoding)
        if attachment:
            self.send_header("Content-Disposition", f'attachment; filename="{attachment}"')
        self.end_headers()
        self.wfile.write(data)

    def _file(self, path, *, attachment=False):
        if not path.is_file():
            raise FileNotFoundError("File unavailable")
        mime = "text/javascript" if path.suffix == ".js" else mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        self._send(path.read_bytes(), mime, attachment=path.name if attachment else None)

    def _error(self, error):
        code = 403 if isinstance(error, PermissionError) else 404 if isinstance(error, FileNotFoundError) else 400 if isinstance(error, (ValueError, KeyError, TypeError)) else 409 if isinstance(error, RuntimeError) else 500
        message = str(error) if code != 500 else "The local server could not complete this request. Inspect its terminal log."
        if code == 500:
            import traceback
            traceback.print_exc()
        self._send({"error": {"type": type(error).__name__, "message": message}}, status=code)

    def _turn_stream(self, key):
        # Validate before committing SSE headers, including on reconnect.
        agent = self.app.agent
        agent.turn_snapshot(key)
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-cache, no-transform")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Accel-Buffering", "no")
        self.end_headers()
        previous, heartbeat = None, time.monotonic()
        deadline = time.monotonic() + 1800
        self.connection.settimeout(5)
        try:
            while time.monotonic() < deadline:
                snapshot = agent.turn_snapshot(key)
                # Full context remains available via the JSON endpoint. Avoid
                # retransmitting its scientific snapshot on every text delta.
                snapshot.pop("selected_run_context", None)
                payload = json.dumps(snapshot, allow_nan=False)
                if payload != previous:
                    self.wfile.write(("event: turn\ndata: " + payload + "\n\n").encode("utf-8"))
                    self.wfile.flush()
                    previous, heartbeat = payload, time.monotonic()
                elif time.monotonic() - heartbeat >= 10:
                    self.wfile.write(b": heartbeat\n\n")
                    self.wfile.flush()
                    heartbeat = time.monotonic()
                if snapshot["worker_stopped"]:
                    break
                time.sleep(.12)
        except (OSError, TimeoutError):
            # Closing a tab only detaches its stream; the user's worker survives.
            pass
        finally:
            self.close_connection = True

    def do_GET(self):
        try:
            self._trusted()
            path = unquote(urlsplit(self.path).path)
            if path in ("/", "/index.html", "/setup", "/results"):
                return self._file(self.app.web / "index.html")
            if path == "/agent":
                return self._file(self.app.web / "agent.html")
            if path in ("/guide", "/guide/inputs", "/guide/mathematics", "/guide/implementation", "/guide/validation", "/guide/experiments"):
                return self._file(self.app.web / "guide.html")
            if path.startswith("/assets/"):
                target = (self.app.web / path[8:]).resolve()
                if not target.is_relative_to(self.app.web.resolve()):
                    raise PermissionError("Invalid asset path")
                return self._file(target)
            if path == "/api/bootstrap":
                return self._send(self.app.bootstrap())
            printing = re.fullmatch(r"/api/printing/exports/([a-f0-9]{24})(?:/([^/]+))?", path)
            if printing:
                key, name = printing.groups()
                if name is None:
                    return self._send(self.app.printing.status(key))
                target = self.app.printing.file(key, name)
                if name == "printing-package.zip":
                    run_id = self.app.printing.status(key)["run_id"]
                    filename = "tpms-" + re.sub(r"[^a-zA-Z0-9_-]", "_", run_id) + "-" + key[:8] + ".zip"
                    return self._send(target.read_bytes(), "application/zip", attachment=filename)
                return self._file(target, attachment=name not in ("preview.svg", "section.svg"))
            if path == "/api/runs":
                return self._send({"runs": self.app.list_runs(), "solver": self.app.solver_status()})
            if path == "/api/references":
                return self._send(_json(self.app.root / "results/parameter_pipeline/reference_suite/suite.json", {"cases": [], "passed": None}))
            if path == "/api/validation":
                from .validation_evidence import read_index
                return self._send(read_index(self.app.root))
            if path.startswith("/api/validation/artifacts/"):
                from .validation_evidence import evidence_path
                target = evidence_path(self.app.root, path[len("/api/validation/artifacts/"):])
                return self._file(target, attachment=target.suffix not in (".html", ".png", ".svg"))
            if path.startswith("/api/agent/"):
                stream = re.fullmatch(r"/api/agent/turns/([a-f0-9]{12})/stream", path)
                if stream:
                    return self._turn_stream(stream[1])
                return self._send(self.app.agent.get(path[len("/api/agent/"):]))
            match = re.fullmatch(r"/api/runs/([^/]+)(?:/(.*))?", path)
            if not match:
                raise FileNotFoundError("Unknown route")
            identifier, item = match.groups()
            directory = self.app.directory(identifier)
            if item is None:
                return self._send(self.app.run_detail(identifier))
            if item == "progress":
                detail = self.app.run_detail(identifier)
                return self._send(progress_snapshot(directory, detail["state"], identifier=identifier, request=detail.get("request")))
            if item == "printing-exports":
                return self._send(self.app.printing.list_for_run(identifier))
            if item == "mesh":
                return self._file(directory / "mesh.json")
            if item == "animation":
                if self.app.state(identifier)["status"] != "completed":
                    raise FileNotFoundError("Animation is available after the simulation completes")
                return self._send(self.app.animation(identifier), encoding="gzip")
            if item == "history":
                if self.app.state(identifier)["status"] != "completed":
                    raise FileNotFoundError("History is available after the simulation completes")
                if not (directory / "history.csv").is_file():
                    raise FileNotFoundError("A completed solver history is unavailable")
                with (directory / "history.csv").open(newline="") as file:
                    reader = csv.DictReader(file)
                    columns = {name: [] for name in reader.fieldnames}
                    for row in reader:
                        for name in columns:
                            columns[name].append(float(row[name]))
                return self._send({"columns": columns})
            if item.startswith("artifacts/") and item[10:] in ARTIFACT_NAMES:
                return self._file(directory / item[10:], attachment=item[10:] != "report.html")
            raise FileNotFoundError("Unknown result artifact")
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as error:
            self._error(error)

    def do_POST(self):
        try:
            try:
                self._trusted()
            except PermissionError:
                # HTTPConnection sends headers and body separately. Closing an
                # HTTP/1.0 socket with unread request bytes can reset the Windows
                # connection before its 403 reaches the client. Drain only a
                # bounded declared payload; never parse or dispatch rejected data.
                previous_timeout = self.connection.gettimeout()
                try:
                    size = int(self.headers.get("Content-Length", "0"))
                    if 0 < size <= 1_048_576 and not self.headers.get("Transfer-Encoding"):
                        self.connection.settimeout(1)
                        self.rfile.read(size)
                except (ValueError, OSError):
                    pass
                finally:
                    self.connection.settimeout(previous_timeout)
                raise
            body = self._body()
            path = urlsplit(self.path).path
            if path.startswith("/api/agent/"):
                result = self.app.agent.post(path[len("/api/agent/"):], body)
                return self._send(result, status=HTTPStatus.ACCEPTED if path in ("/api/agent/chat", "/api/agent/research") else HTTPStatus.OK)
            if path == "/api/validate":
                resolved = resolve_case(body["request"])
                warnings = []
                if "relative_density" in resolved["specimen"]:
                    warnings.append("Density mode derives thickness from the mesh. Fix thickness before comparing mesh resolutions.")
                if not resolved["contact"]["self_contact"]:
                    warnings.append("Self-contact is disabled; folded sheets can interpenetrate.")
                return self._send({"resolved": resolved, "warnings": warnings})
            if path == "/api/preflight":
                return self._send(self.app.preflight.evaluate(body["request"], solver=self.app.solver_status()))
            if path == "/api/jobs":
                return self._send(self.app.submit(body["request"], body.get("action", "prepare")), status=HTTPStatus.ACCEPTED)
            match = re.fullmatch(r"/api/runs/([^/]+)/printing-export", path)
            if match:
                return self._send(self.app.printing.submit(match[1], body), status=HTTPStatus.ACCEPTED)
            match = re.fullmatch(r"/api/runs/([^/]+)/solve", path)
            if match:
                return self._send(self.app.solve_prepared(match[1]), status=HTTPStatus.ACCEPTED)
            match = re.fullmatch(r"/api/runs/([^/]+)/cancel", path)
            if match:
                result = self.app.cancel(match[1])
                return self._send(result, status=HTTPStatus.ACCEPTED if result["state"]["status"] == "cancelling" else HTTPStatus.OK)
            raise FileNotFoundError("Unknown route")
        except Exception as error:
            self._error(error)


class LocalHTTPServer(ThreadingHTTPServer):
    # Windows SO_REUSEADDR can let two processes serve the same address. A
    # refreshed browser can then reach the older process and its missing routes.
    allow_reuse_address = os.name != "nt"

    def server_bind(self):
        if os.name == "nt":
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def create_server(app, port=8765):
    server = LocalHTTPServer(("127.0.0.1", port), Handler)
    server.app = app
    return server


def main(argv=None):
    parser = argparse.ArgumentParser(description="Local TPMS research website")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--solver-root", default=os.environ.get("OPENCOURANT_PATH"))
    parser.add_argument("--threads", type=int, default=4 if os.name == "nt" else 2)
    parser.add_argument("--jobs-root", help="Separate saved-job directory for an independent workspace instance")
    parser.add_argument("--lima-instance", default=os.environ.get("TPMS_LIMA_INSTANCE"))
    parser.add_argument("--limactl", default=os.environ.get("TPMS_LIMACTL", "limactl"))
    args = parser.parse_args(argv)
    if not 0 < args.port < 65536:
        parser.error("port must be between 1 and 65535")
    # Reserve the port before startup recovers saved jobs. A duplicate launch
    # must never mark the first server's still-running jobs as interrupted.
    try:
        server = create_server(None, args.port)
    except OSError as error:
        if error.errno in (errno.EADDRINUSE, errno.EACCES) or getattr(error, "winerror", None) in (10048, 10013):
            parser.exit(2, f"Port {args.port} is already in use. Stop the existing website before restarting it, "
                          "or use scripts/start_windows.ps1 -Restart on Windows.\n")
        raise
    try:
        _serve(args, server)
    finally:
        server.server_close()


def _serve(args, server):
    solver = None
    message = None
    candidate = Path(args.solver_root) if args.solver_root else ROOT / ".tools/OpenCourant"
    if platform.system() == "Darwin" and not args.solver_root and not candidate.exists():
        candidate = Path("/tmp/ddp-v1-tools/solver/OpenCourant")
        if candidate.exists() and not args.lima_instance:
            args.lima_instance = "ddp-v1"
            args.limactl = "/tmp/ddp-v1-tools/lima/bin/limactl"
    if candidate.exists():
        try:
            solver = Solver(candidate, threads=args.threads, lima_instance=args.lima_instance, limactl=args.limactl)
        except (RuntimeError, ValueError) as error:
            message = str(error)
    app = SimulationApp(solver=solver, solver_message=message, jobs_root=args.jobs_root)
    server.app = app
    print(f"TPMS Research Workspace: http://localhost:{args.port}", flush=True)
    print("Local files only. Press Ctrl+C to stop (an active worker is allowed to finish).", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        app.close()


if __name__ == "__main__":
    main()
