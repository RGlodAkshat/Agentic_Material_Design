"""Local, atomic agent records. The Markdown memory remains human editable."""
from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import threading
import uuid

from .pipeline import _save
from .fileio import read_text

INITIAL_MEMORY = """# TPMS research memory

## Project context
Akshat Kumar, IIT Bombay, DDP - 1; supervisor Prof. Alankar Alankar.
The project studies TPMS compression and drop impact. Impact resistance,
low specimen mass and Y-direction compression performance are research goals.

## Evidence and assumptions
Current material models are isotropic, rate independent and have no fracture
or calibrated damage. PLA catalogue properties are assumed until calibrated.
Mesh preparation is geometry, not a mechanical result. Completed solver jobs
and numerical checks are separate from physical/experimental validation.
Peak internal energy is not automatically irreversible energy absorption.

## Working preferences
Use local files and the material catalogue first. Web research is on demand,
with retained source links. The user selects an objective for each optimisation
campaign. Approve exact batch inputs or a bounded search specification once
before execution. Preserve failed, excluded and cancelled evidence.

## Notes
"""


def now():
    return datetime.now(timezone.utc).isoformat()


def identifier():
    return uuid.uuid4().hex[:12]


def digest(value):
    content = value if isinstance(value, str) else json.dumps(value, sort_keys=True, allow_nan=False)
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


class AgentStore:
    def __init__(self, directory):
        self.root = Path(directory).resolve()
        self.lock = threading.RLock()

    def path(self, kind, key):
        if kind not in ("sessions", "turns", "imports", "campaigns", "research") or not re.fullmatch(r"[a-f0-9]{12}", str(key)):
            raise ValueError("Invalid agent record identifier")
        return self.root / kind / (key + ".json")

    def read(self, kind, key):
        with self.lock:
            path = self.path(kind, key)
            if not path.is_file():
                raise FileNotFoundError("Agent record not found")
            return json.loads(read_text(path))

    def save(self, kind, value):
        with self.lock:
            path = self.path(kind, value["id"])
            path.parent.mkdir(parents=True, exist_ok=True)
            _save(path, value)
            return deepcopy(value)

    def list(self, kind):
        with self.lock:
            result = []
            for path in (self.root / kind).glob("*.json"):
                try:
                    result.append(json.loads(read_text(path)))
                except (OSError, ValueError):
                    continue
            return sorted(result, key=lambda item: item.get("updated_at", item.get("created_at", "")), reverse=True)

    def memory(self):
        with self.lock:
            path = self.root / "memory.md"
            if not path.exists():
                self.root.mkdir(parents=True, exist_ok=True)
                path.write_text(INITIAL_MEMORY, encoding="utf-8")
            text = read_text(path)
            return {"text": text, "revision": digest(text), "path": str(path)}

    def write_memory(self, text, revision):
        if not isinstance(text, str) or len(text.encode("utf-8")) > 65536:
            raise ValueError("Memory must be text of at most 64 KiB")
        with self.lock:
            old = self.memory()
            if old["revision"] != revision:
                raise RuntimeError("Memory changed since it was opened. Reload before saving.")
            archive = self.root / "memory_history"
            archive.mkdir(exist_ok=True)
            (archive / (identifier() + ".md")).write_text(old["text"], encoding="utf-8")
            temporary = self.root / "memory.md.tmp"
            temporary.write_text(text, encoding="utf-8")
            # Same Windows-safe replacement retry as other persisted records.
            import os
            import time
            for attempt in range(10):
                try:
                    temporary.replace(self.root / "memory.md")
                    break
                except PermissionError:
                    if os.name != "nt" or attempt == 9:
                        raise
                    time.sleep(.01 * (attempt + 1))
            return self.memory()

    def remember(self, note, session_id, sources):
        if not isinstance(note, str) or not note.strip() or len(note) > 1500:
            raise ValueError("A memory note must contain 1 to 1500 characters")
        with self.lock:
            memory = self.memory()
            clean = " ".join(note.split())
            entry = f"\n- {now()} — {clean}\n  Session: {session_id}. Evidence: {', '.join(sources) or 'user-provided context; not an independently verified result'}.\n"
            # A repeated tool call should not append the same fact twice.
            if clean in memory["text"]:
                return {"saved": False, "reason": "This note already exists", "revision": memory["revision"]}
            updated = self.write_memory(memory["text"] + entry, memory["revision"])
            return {"saved": True, "revision": updated["revision"]}
