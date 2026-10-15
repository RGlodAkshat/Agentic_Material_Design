"""Parse supplied configuration files without executing any uploaded content."""
from __future__ import annotations

import csv
import io
import json
from pathlib import PurePosixPath, PureWindowsPath
import re

from .config import resolve_case
from .agent_storage import digest, identifier, now

MAX_CASES = 20


def nested_set(target, key, value):
    if not re.fullmatch(r"[a-zA-Z_][a-zA-Z0-9_]*(?:\.[a-zA-Z_][a-zA-Z0-9_]*){0,3}", key):
        raise ValueError(f"Invalid configuration column: {key}")
    parts = key.split(".")
    for part in parts[:-1]:
        child = target.setdefault(part, {})
        if not isinstance(child, dict):
            raise ValueError(f"Conflicting configuration columns: {key}")
        target = child
    if parts[-1] in target:
        raise ValueError(f"Duplicate configuration field: {key}")
    target[parts[-1]] = value


def scalar(text):
    try:
        return json.loads(text)
    except ValueError:
        return text


def parse_cases(filename, text):
    """Return (cases, format); unknown prose/datasets remain readable knowledge."""
    extension = filename.rsplit(".", 1)[-1].lower()
    stripped = text.strip()
    if extension == "jsonl":
        return [json.loads(line) for line in text.splitlines() if line.strip()], "JSONL configurations"
    if extension == "json" or stripped.startswith(("{", "[")):
        obj = json.loads(stripped)
        if isinstance(obj, list):
            return obj, "JSON configurations"
        if isinstance(obj, dict):
            for field in ("configurations", "cases", "requests"):
                if field in obj:
                    if not isinstance(obj[field], list):
                        raise ValueError(f"{field}: expected a list")
                    return obj[field], "JSON configurations"
            if "specimen" in obj or "test_type" in obj:
                return [obj], "JSON configuration"
        return [], "JSON knowledge"
    if extension == "csv":
        reader = csv.DictReader(io.StringIO(text))
        names = reader.fieldnames or []
        if not names or len(names) != len(set(names)):
            raise ValueError("CSV needs unique column names")
        if not any(name.startswith("specimen.") for name in names):
            return [], "CSV dataset"
        cases = []
        for row in reader:
            if None in row:
                raise ValueError("CSV has extra values; quote JSON arrays containing commas")
            candidate = {}
            for key, value in row.items():
                if value is not None and value.strip():
                    nested_set(candidate, key.strip(), scalar(value.strip()))
            if candidate:
                cases.append(candidate)
            if len(cases) > MAX_CASES:
                raise ValueError(f"Import at most {MAX_CASES} configurations at a time")
        return cases, "CSV configurations"
    # Simple TXT supports dotted assignments, with --- between candidates.
    lines = [line for line in text.splitlines() if line.strip() and not line.lstrip().startswith("#")]
    if lines and all("=" in line or re.fullmatch(r"\s*-{3,}\s*", line) for line in lines):
        cases, candidate = [], {}
        for line in lines + ["---"]:
            if re.fullmatch(r"\s*-{3,}\s*", line):
                if candidate:
                    cases.append(candidate)
                    candidate = {}
            else:
                key, value = line.split("=", 1)
                nested_set(candidate, key.strip(), scalar(value.strip()))
        return cases, "TXT dotted assignments"
    return [], "Text knowledge"


def import_document(store, filename, text):
    if not isinstance(filename, str) or len(filename) > 120 or filename != PureWindowsPath(filename).name or filename != PurePosixPath(filename).name:
        raise ValueError("Supply a plain filename without directories")
    if filename.startswith(".") or filename.rsplit(".", 1)[-1].lower() not in ("json", "jsonl", "csv", "txt", "md"):
        raise ValueError("Import JSON, JSONL, CSV, TXT or Markdown files")
    if not isinstance(text, str) or not text.strip() or len(text.encode("utf-8")) > 262144:
        raise ValueError("Imports must contain 1 byte to 256 KiB of UTF-8 text")
    if "\x00" in text:
        raise ValueError("Binary files are not supported")
    cases, format_name = [], "Unresolved text"
    notes = []
    try:
        cases, format_name = parse_cases(filename, text)
        if len(cases) > MAX_CASES:
            raise ValueError(f"Import at most {MAX_CASES} configurations at a time")
    except (ValueError, TypeError, KeyError) as error:
        cases = []
        notes.append(str(error))
    validations = []
    for index, case in enumerate(cases):
        try:
            resolved = resolve_case(case)
            validations.append({"index": index, "valid": True, "name": resolved["name"], "resolved": resolved})
        except (ValueError, TypeError, KeyError) as error:
            validations.append({"index": index, "valid": False, "error": str(error)})
    record = {"id": identifier(), "filename": filename, "created_at": now(), "format": format_name,
              "content": text, "sha256": digest(text), "cases": cases, "validations": validations, "notes": notes,
              "source_status": "User supplied; material/experimental claims are not independently verified"}
    return store.save("imports", record)


def import_summary(record):
    return {key: record[key] for key in ("id", "filename", "created_at", "format", "sha256", "notes", "source_status")} | {
        "case_count": len(record["cases"]), "valid_count": sum(item["valid"] for item in record["validations"])}
