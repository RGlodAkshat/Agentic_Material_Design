"""Repair a proven th_to_csv Windows impulse-conversion defect, without fitting.

Pinned upstream C source reads ten bytes into ``char buffer[11]`` without setting
buffer[10] to NUL. Observed bytes EOT (0x04) and RS (0x1e) appear immediately after
the ten-character CSV variable label and prevents every strcmp impulse selector
from matching. Such force-labelled columns still contain cumulative impulses.

Repair is limited to these exact observed suffixes and matching /TH/TITLE identities.
The upstream finite-difference formula is applied once. Raw bytes, source hashes,
corrected identities, and a warning remain available beside the normalized CSV.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import warnings
from pathlib import Path

import numpy as np


SOURCE_COMMIT = "c58c805696f7364f0efe80b5dd1585f70670232e"
SOURCE_URL = f"https://github.com/OpenCourant/Tools/blob/{SOURCE_COMMIT}/output_converters/th_to_csv/src/th_to_csv.c"
# The v1 decks only request these force/reaction quantities. New force channels
# require a source-backed extension rather than an inferred numerical unit.
SUPPORTED_IMPULSE_FIELDS = {prefix + axis: {101, 102} for prefix in ("FN", "FT") for axis in "XYZ"}
SUPPORTED_IMPULSE_FIELDS.update({"REAC" + axis: {0} for axis in "XYZ"})
DIRECT_FIELDS = {prefix + axis: {0} for prefix in ("D", "V", "A") for axis in "XYZ"}
DIRECT_FIELDS.update({"CE_ELAST": {101}, "CE_FRIC": {101}, "CE_DAMP": {101}})
OBSERVED_SUFFIXES = {"\x04", "\x1e"}


def _digest(data):
    return hashlib.sha256(data).hexdigest()


def _titles(data):
    lines = data.decode("ascii").splitlines()
    if not lines or len(lines) % 2:
        raise ValueError("Matching _TITLES must contain type/variable pairs")
    identities = []
    for kind, variable in zip(lines[::2], lines[1::2]):
        if len(kind) != 10 or not re.fullmatch(r" *\d+", kind) or len(variable) != 10:
            raise ValueError("Malformed fixed-width _TITLES identity")
        identities.append((int(kind), variable))
    return identities


def _upstream_derivative(impulse, times):
    """Source-equivalent float32 central differences and one-sided endpoints."""
    impulse, times = np.asarray(impulse, dtype=np.float32), np.asarray(times, dtype=np.float32)
    if len(times) < 3 or not np.all(np.diff(times) > 0):
        raise ValueError("Impulse correction requires at least three increasing float32 times")
    force = np.empty_like(impulse)
    force[0] = (impulse[1] - impulse[0]) / (times[1] - times[0])
    force[1:-1] = (impulse[2:] - impulse[:-2]) / (times[2:] - times[:-2])
    force[-1] = (impulse[-1] - impulse[-2]) / (times[-1] - times[-2])
    if not np.isfinite(force).all():
        raise ValueError("Impulse differentiation produced nonfinite forces")
    return force


def normalize_native_history(csv_path, titles_path=None):
    """Normalize this known defect and return explicit correction provenance.

    ``titles_path`` must be the exact binary-history filename plus ``_TITLES``.
    With no observed defect, native numerical values and CSV bytes remain untouched.
    Unknown suffixes or unsupported affected fields are rejected before writing.
    Repeated calls verify hashes and never differentiate already-corrected forces.
    """
    path = Path(csv_path)
    if not path.name.endswith(".csv"):
        raise ValueError("Expected a native converter CSV filename")
    expected_titles = Path(str(path)[:-4] + "_TITLES")
    title_path = expected_titles if titles_path is None else Path(titles_path)
    if title_path.resolve() != expected_titles.resolve():
        raise ValueError("Impulse repair requires the exact matching _TITLES filename")
    raw, title_bytes = path.read_bytes(), title_path.read_bytes()
    provenance_path = Path(str(path) + ".conversion.json")
    if provenance_path.exists():
        existing = json.loads(provenance_path.read_text())
        if existing["normalized_csv_sha256"] != _digest(raw) or existing["titles_sha256"] != _digest(title_bytes):
            raise ValueError("Normalized history or title evidence changed after conversion")
        if existing.get("raw_csv"):
            backup = path.parent / existing["raw_csv"]
            if _digest(backup.read_bytes()) != existing["raw_csv_sha256"]:
                raise ValueError("Preserved raw history changed after conversion")
        return existing
    identities = _titles(title_bytes)
    rows = list(csv.reader(io.StringIO(raw.decode("utf-8-sig"))))
    if len(rows) < 4:
        raise ValueError("Native CSV has insufficient history records")
    headings = rows[0]
    if len(headings) <= len(identities) or headings[0].strip() != "time":
        raise ValueError("Native CSV cannot be aligned to matching _TITLES")
    if any(len(row) != len(headings) for row in rows[1:]):
        raise ValueError("Native CSV records do not match their column count")
    values = np.array([[float(value) for value in row] for row in rows[1:]], dtype=float)
    if not np.isfinite(values).all() or not np.all(np.diff(values[:, 0]) > 0):
        raise ValueError("Native CSV requires finite fields and increasing times")
    begin = len(headings) - len(identities)
    corrected = []
    affected = []
    observed = set()
    for offset, (kind, variable) in enumerate(identities):
        column = begin + offset
        heading = headings[column]
        # Native fprintf adds a separator before the padded variable and a final
        # space. Known bytes must follow those ten bytes, not occur elsewhere.
        suffix = re.search(re.escape(variable) + r"(?P<defect>[\x04\x1e])? $", heading)
        if suffix is None or any(char in OBSERVED_SUFFIXES for char in heading[:suffix.start()]):
            raise ValueError("Native group title differs from matching _TITLES or has an unknown suffix")
        if any(ord(char) < 32 and char not in OBSERVED_SUFFIXES for char in heading):
            raise ValueError("Native group title contains an unknown control character")
        marker = suffix.group("defect")
        if marker is None:
            continue
        label = variable.rstrip()
        affected.append(column)
        observed.add(ord(marker))
        if label in SUPPORTED_IMPULSE_FIELDS:
            if kind not in SUPPORTED_IMPULSE_FIELDS[label]:
                raise ValueError(f"Unsupported control-suffix impulse identity: type={kind}, variable={label}")
            derivative = _upstream_derivative(values[:, column], values[:, 0])
            for row, force in zip(rows[1:], derivative):
                row[column] = format(float(force), ".9g")
            corrected.append({"column_index": column, "native_header": heading, "variable": label,
                              "output_type": kind, "from": "cumulative impulse", "to": "force"})
        elif label not in DIRECT_FIELDS or kind not in DIRECT_FIELDS[label]:
            raise ValueError(f"Unknown control-suffix identity requires explicit review: type={kind}, variable={label}")
        headings[column] = heading.replace(marker, "")
    if any(char in OBSERVED_SUFFIXES for heading in headings for char in heading):
        raise ValueError("Observed defective control byte exists outside an identified native group field")
    message = None
    backup = None
    if affected:
        backup = Path(str(path) + ".raw")
        if backup.exists():
            raise FileExistsError(f"Untracked raw history backup already exists: {backup}")
        output = io.StringIO(newline="")
        csv.writer(output, lineterminator="\n").writerows(rows)
        normalized = output.getvalue().encode("utf-8")
        backup.write_bytes(raw)
        path.write_bytes(normalized)
        message = (("Known th_to_csv control-suffix defect: force columns retained cumulative impulses; "
                    "matching title identities were differentiated once using the upstream formula. ") if corrected else
                   "Known th_to_csv control-suffix defect: affected direct-field label suffixes were removed; their numeric values are unchanged. ") + "Raw CSV and correction provenance are preserved."
        warnings.warn(message, RuntimeWarning, stacklevel=2)
    else:
        normalized = raw
    provenance = {
        "status": "corrected_known_control_suffix_defect" if affected else "unmodified_native_converter",
        "observed_suffix_bytes": sorted(observed),
        "source_commit": SOURCE_COMMIT, "source_url": SOURCE_URL,
        "diagnosis": ("Non-NUL buffer[10] emitted an observed ASCII EOT/RS suffix and prevented upstream strcmp impulse selectors"
                      if affected else "No observed defective suffix; native CSV bytes and numeric values are unchanged"),
        "method": "float32 upstream central difference; one-sided endpoints; no fitting or unit scaling",
        "warning": message, "corrected_impulse_columns": corrected,
        "normalized_label_columns": affected,
        "raw_csv": backup.name if backup is not None else None,
        "raw_csv_sha256": _digest(raw), "normalized_csv_sha256": _digest(normalized),
        "titles_file": title_path.name, "titles_sha256": _digest(title_bytes),
        "precision_limit": "Differentiates printed native CSV values; six-digit export rounding can add derivative noise",
    }
    provenance_path.write_text(json.dumps(provenance, indent=2) + "\n")
    return provenance
