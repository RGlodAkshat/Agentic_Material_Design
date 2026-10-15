"""Bounded, read-only progress from lifecycle records and real native logs."""
from __future__ import annotations

from datetime import datetime, timezone
import json
import math
from pathlib import Path
import re

LOG_FILES = ("events.jsonl", "starter.log", "starter.stderr.log", "engine.log", "engine.stderr.log",
             "th_to_csv.log", "th_to_csv.stderr.log", "anim_to_vtk.stderr.log",
             "impact_0000.out", "impact_0001.out", "compression_0000.out", "compression_0001.out")
STAGE_MESSAGES = {
    "preparing": "Preparing and auditing the specimen mesh",
    "prepared": "Mesh and solver inputs are ready",
    "solving": "Executing the native finite-element solver",
    "extracting": "Extracting recorded results and building the report",
    "completed": "Execution completed; results are available",
    "failed": "Execution stopped; inspect the preserved error and logs",
    "cancelling": "Stopping this job and its native processes; saved inputs and logs will be retained",
    "cancelled": "Cancelled by the user; the worker has stopped and saved inputs and logs are retained",
}
NUMBER = r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[EeDd][+-]?\d+)?"


def record_event(directory, stage, message, **details):
    event = {"time": datetime.now(timezone.utc).isoformat(), "stage": stage,
             "message": message, **details}
    with (Path(directory) / "events.jsonl").open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(event, allow_nan=False) + "\n")
    return event


def tail_file(path, limit=65536):
    """Read only a fixed-size suffix, never a whole large solver log."""
    path = Path(path)
    try:
        with path.open("rb") as stream:
            size = stream.seek(0, 2)
            stream.seek(max(0, size - limit))
            data = stream.read(limit)
    except FileNotFoundError:
        return None
    if size > limit:
        # Do not show a clipped first line or invalid leading UTF-8 fragment.
        data = data.split(b"\n", 1)[-1] if b"\n" in data else b""
    return {"text": data.decode("utf-8", errors="replace").replace("\x00", ""),
            "size_bytes": size, "truncated": size > limit}


def _finite(value):
    try:
        number = float(str(value).replace("D", "E").replace("d", "e"))
        return number if math.isfinite(number) else None
    except (TypeError, ValueError):
        return None


def parse_engine_progress(text, duration_s):
    """Engine percentage is physical time / requested duration, not UI fiction."""
    matches = list(re.finditer(r"NC=\s*(\d+)\s+T=\s*(" + NUMBER + r")\s+DT=\s*(" + NUMBER + r")", text))
    result = {"percent": None, "simulated_time_s": None, "target_time_s": _finite(duration_s),
              "cycles": None, "time_step_s": None, "engine_elapsed_s": None, "eta_s": None,
              "normal_termination": "NORMAL TERMINATION" in text.upper()}
    if matches:
        last = matches[-1]
        result.update(cycles=int(last[1]), simulated_time_s=_finite(last[2]), time_step_s=_finite(last[3]))
        if result["target_time_s"] and result["target_time_s"] > 0 and result["simulated_time_s"] is not None:
            result["percent"] = max(0., min(100., result["simulated_time_s"] / result["target_time_s"] * 100))
        # Only use timing attached to the latest cycle record; never carry an
        # older ETA forward when the new record has not been flushed completely.
        timings = re.search(r"ELAPSED TIME=\s*(" + NUMBER + r")\s*s\s+REMAINING TIME=\s*(" + NUMBER + r")\s*s", text[last.end():])
        if timings:
            elapsed, remaining = _finite(timings[1]), _finite(timings[2])
            result["engine_elapsed_s"] = max(0., elapsed) if elapsed is not None else None
            result["eta_s"] = max(0., remaining) if remaining is not None else None
    if result["normal_termination"]:
        result["eta_s"] = None
    return result


def read_events(directory):
    tail = tail_file(Path(directory) / "events.jsonl", limit=2_000_000)
    events = []
    for line in (tail or {}).get("text", "").splitlines():
        try:
            event = json.loads(line)
            if isinstance(event, dict):
                events.append(event)
        except json.JSONDecodeError:
            pass  # A worker may currently be appending the final line.
    return events


def _read_json(path):
    try:
        from .fileio import read_text
        return json.loads(read_text(path))
    except FileNotFoundError:
        return {}


def progress_snapshot(directory, state, *, identifier, request=None):
    directory = Path(directory)
    metadata = _read_json(directory / "metadata.json")
    case = _read_json(directory / "case.json")
    status = state["status"]
    logs = []
    for name in LOG_FILES:
        tail = tail_file(directory / name)
        if tail is not None:
            logs.append({"name": name, **tail,
                         "download": f"/api/runs/{identifier}/artifacts/{name}"})
    events = read_events(directory)
    engine_text = next((log["text"] for log in logs if log["name"] == "engine.log"), "")
    kind = metadata.get("test_type", case.get("test_type", (request or {}).get("test_type", "impact")))
    duration = metadata.get("duration_s", case.get(kind, {}).get("duration_s"))
    engine = parse_engine_progress(engine_text, duration)
    phase, message = status, STAGE_MESSAGES.get(status, "Waiting for the local worker")
    if status == "solving":
        tool_events = [e for e in events if e.get("tool")]
        active = tool_events[-1] if tool_events else {}
        tool = active.get("tool")
        if tool == "starter" and active.get("action") == "started":
            phase, message = "starter", "Checking solver input, contact and runtime libraries"
        elif tool in ("th_to_csv", "anim_to_vtk") or engine["normal_termination"]:
            phase, message = "converting", "Converting recorded histories and animation frames"
        else:
            phase, message = "engine", "Advancing the finite-element simulation"
    if status != "solving" or phase != "engine":
        engine["eta_s"] = None
    if phase == "engine" and engine["percent"] is not None:
        percent, progress_label = engine["percent"], "Solver time advanced"
    elif status in ("prepared", "completed"):
        percent, progress_label = 100., "Preparation complete" if status == "prepared" else "Execution complete"
    else:
        percent, progress_label = None, "Execution stopped" if status in ("failed", "cancelled") else "Stopping the worker" if status == "cancelling" else "Current stage in progress"
    elapsed = None
    phase_started_at = state.get("updated_at")
    if phase in ("starter", "engine"):
        starts = [e for e in events if e.get("tool") == phase and e.get("action") == "started"]
        if starts:
            phase_started_at = starts[-1].get("time", phase_started_at)
    elif phase == "converting":
        starts = [e for e in events if e.get("tool") in ("th_to_csv", "anim_to_vtk") and e.get("action") == "started"]
        if starts:
            phase_started_at = starts[0].get("time", phase_started_at)
    if phase_started_at:
        try:
            start = datetime.fromisoformat(phase_started_at)
            elapsed = max(0., (datetime.now(timezone.utc) - start).total_seconds())
        except (ValueError, TypeError):
            pass
    if status in ("completed", "prepared", "failed", "cancelled"):
        elapsed = None
    geometry = metadata.get("geometry_quality", {})
    return {"id": identifier, "status": status, "phase": phase, "message": message,
            "percent": percent, "progress_label": progress_label, "stage_elapsed_s": elapsed,
            "eta_s": engine["eta_s"], "eta_label": "Engine estimate; excludes conversion and reporting",
            "engine": engine, "events": events[-500:], "logs": logs,
            "outputs": {"node_count": geometry.get("node_count", state.get("node_count")),
                        "triangle_count": geometry.get("triangle_count", state.get("triangle_count")),
                        "vtk_files_written": sum(1 for _ in directory.glob("frame_*.vtk")),
                        "history_available": (directory / "history.csv").is_file(),
                        "report_available": (directory / "report.html").is_file()},
            "error": state.get("error"), "request": request,
            "cancellation_reason": state.get("cancellation_reason"), "worker_stopped": state.get("worker_stopped", status == "cancelled"),
            "updated_at": datetime.now(timezone.utc).isoformat()}
