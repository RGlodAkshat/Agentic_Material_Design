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
import subprocess
import threading
import time
from urllib.parse import unquote, urlsplit
import uuid

from .config import get_capabilities, resolve_case
from .pipeline import _save, _state, get_run_status, prepare_case, run_prepared
from .solver import Solver


ROOT = Path(__file__).resolve().parents[1]
PROJECT = {
    "title": "Virtual Simulation of TPMS Lattice Structures Under Compression and Drop Impact",
    "subtitle": "Dual Degree Project Simulation Report",
    "author": "Akshat Kumar", "roll_number": "22B4513", "supervisor": "Prof. Alankar",
    "department": "Department of Mechanical Engineering", "institution": "Indian Institute of Technology Bombay",
    "report_date": "July 31, 2026", "status": "Simulation-only preliminary report",
    "material_note": "Material parameters are assumed until calibrated against printed PLA controls.",
}
TERMINAL = {"prepared", "completed", "failed"}
ARTIFACT_NAMES = {"request.json", "case.json", "mesh.json", "metadata.json", "execution.json", "status.json",
                  "history.csv", "summary.json", "animation.json.gz", "report.html", "verification.json",
                  "starter.log", "engine.log", "starter.stderr.log", "engine.stderr.log"}
ARTIFACT_NAMES |= {f"{kind}_{stage}.{extension}" for kind in ("impact", "compression") for stage in ("0000", "0001") for extension in ("rad", "out")}


def _json(path, default=None):
    return json.loads(path.read_text()) if path.is_file() else deepcopy(default)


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
    def __init__(self, root=ROOT, *, solver=None, solver_message=None):
        self.root = Path(root).resolve()
        self.web = self.root / "web"
        self.jobs = self.root / "runs" / "web"
        self.solver = solver
        self.solver_message = solver_message
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="simulation")
        self.lock = threading.Lock()
        self.active_job_id = None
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
            run = manifest.parent / "run"
            state = _json(run / "status.json", job)
            if state.get("status") not in TERMINAL:
                error = {"type": "InterruptedJob", "message": "The local server stopped before this job finished. Review its logs and create a new run."}
                job.update(status="failed", error=error)
                _save(manifest, job)
                if (run / "status.json").exists():
                    _state(run, "failed", error=error, experimental_validation=False)

    def close(self):
        self.executor.shutdown(wait=True)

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
        return _json(directory / "status.json", {"status": job["status"], "error": job.get("error")})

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

    def submit(self, request, action):
        if action not in ("prepare", "run"):
            raise ValueError("action: choose prepare or run")
        resolved = resolve_case(request)
        if action == "run" and not self.solver_status()["available"]:
            raise RuntimeError(self.solver_status()["message"])
        with self.lock:
            if self.active_job_id:
                raise RuntimeError("Another job is in progress. Wait for it to finish before starting a new one.")
            identifier = uuid.uuid4().hex[:12]
            directory = self.jobs / identifier
            directory.mkdir(parents=True)
            _save(directory / "job.json", {"id": identifier, "name": resolved["name"], "action": action,
                  "created_at": datetime.now(timezone.utc).isoformat(), "request": deepcopy(request), "status": "queued"})
            self.active_job_id = identifier
            self.executor.submit(self._work, identifier, action)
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
            self.active_job_id = identifier
            self.executor.submit(self._work, identifier, "solve")
        return {"id": identifier, "state": {"status": "queued"}}

    def _work(self, identifier, action):
        directory = self.directory(identifier)
        manifest = directory.parent / "job.json"
        job = _json(manifest)
        try:
            if action != "solve":
                prepare_case(job["request"], directory)
            if action != "prepare":
                run_prepared(directory, self.solver)
        except Exception as error:
            job.update(status="failed", error={"type": type(error).__name__, "message": str(error)})
            _save(manifest, job)
            if not (directory / "status.json").exists():
                directory.mkdir(exist_ok=True)
                _state(directory, "failed", error=job["error"], experimental_validation=False)
        finally:
            with self.lock:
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
        document = report.read_text()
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
        host = urlsplit("http://" + self.headers.get("Host", "")).hostname
        if host not in ("127.0.0.1", "localhost", "::1"):
            raise PermissionError("This application accepts localhost requests only")
        origin = self.headers.get("Origin")
        if origin:
            source = urlsplit(origin)
            if source.scheme != "http" or source.hostname not in ("127.0.0.1", "localhost", "::1") or source.port != self.server.server_port:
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

    def do_GET(self):
        try:
            self._trusted()
            path = unquote(urlsplit(self.path).path)
            if path in ("/", "/index.html"):
                return self._file(self.app.web / "index.html")
            if path.startswith("/assets/"):
                target = (self.app.web / path[8:]).resolve()
                if not target.is_relative_to(self.app.web.resolve()):
                    raise PermissionError("Invalid asset path")
                return self._file(target)
            if path == "/api/bootstrap":
                return self._send(self.app.bootstrap())
            if path == "/api/runs":
                return self._send({"runs": self.app.list_runs(), "solver": self.app.solver_status()})
            if path == "/api/references":
                return self._send(_json(self.app.root / "results/parameter_pipeline/reference_suite/suite.json", {"cases": [], "passed": None}))
            match = re.fullmatch(r"/api/runs/([^/]+)(?:/(.*))?", path)
            if not match:
                raise FileNotFoundError("Unknown route")
            identifier, item = match.groups()
            directory = self.app.directory(identifier)
            if item is None:
                return self._send(self.app.run_detail(identifier))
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
            self._trusted()
            body = self._body()
            path = urlsplit(self.path).path
            if path == "/api/validate":
                resolved = resolve_case(body["request"])
                warnings = []
                if "relative_density" in resolved["specimen"]:
                    warnings.append("Density mode derives thickness from the mesh. Fix thickness before comparing mesh resolutions.")
                if not resolved["contact"]["self_contact"]:
                    warnings.append("Self-contact is disabled; folded sheets can interpenetrate.")
                return self._send({"resolved": resolved, "warnings": warnings})
            if path == "/api/jobs":
                return self._send(self.app.submit(body["request"], body.get("action", "prepare")), status=HTTPStatus.ACCEPTED)
            match = re.fullmatch(r"/api/runs/([^/]+)/solve", path)
            if match:
                return self._send(self.app.solve_prepared(match[1]), status=HTTPStatus.ACCEPTED)
            raise FileNotFoundError("Unknown route")
        except Exception as error:
            self._error(error)


def create_server(app, port=8765):
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.app = app
    return server


def main(argv=None):
    parser = argparse.ArgumentParser(description="Local TPMS research website")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--solver-root", default=os.environ.get("OPENCOURANT_PATH"))
    parser.add_argument("--threads", type=int, default=4 if os.name == "nt" else 2)
    parser.add_argument("--lima-instance", default=os.environ.get("TPMS_LIMA_INSTANCE"))
    parser.add_argument("--limactl", default=os.environ.get("TPMS_LIMACTL", "limactl"))
    args = parser.parse_args(argv)
    if not 0 < args.port < 65536:
        parser.error("port must be between 1 and 65535")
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
    app = SimulationApp(solver=solver, solver_message=message)
    server = create_server(app, args.port)
    print(f"TPMS Research Workspace: http://localhost:{args.port}", flush=True)
    print("Local files only. Press Ctrl+C to stop (an active worker is allowed to finish).", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        app.close()


if __name__ == "__main__":
    main()
