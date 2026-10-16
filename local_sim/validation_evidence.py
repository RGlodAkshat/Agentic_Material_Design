"""Read-only, checksum-verified access to the curated validation publication."""
import hashlib
import json
from pathlib import Path

PUBLICATION = "validation_20261016"


def read_index(root):
    path = Path(root)/"results"/PUBLICATION/"validation.json"
    if not path.is_file():
        raise FileNotFoundError("The curated validation study has not been published in this checkout")
    return json.loads(path.read_text(encoding="utf-8"))


def evidence_path(root, relative):
    base = (Path(root)/"results"/PUBLICATION).resolve()
    index = read_index(root)
    if relative not in index["artifact_files"]:
        raise PermissionError("This file is not part of the published validation evidence")
    target = (base/relative).resolve()
    if not target.is_relative_to(base) or not target.is_file():
        raise PermissionError("Invalid validation evidence path")
    if relative == index["bundle"]["path"]:
        expected = index["bundle"]["sha256"]
    elif relative == "evidence_manifest.json":
        expected = index["evidence_manifest_sha256"]
    else:
        contents = (base/"evidence_manifest.json").read_bytes()
        if hashlib.sha256(contents).hexdigest() != index["evidence_manifest_sha256"]:
            raise RuntimeError("Validation evidence manifest checksum mismatch")
        manifest = json.loads(contents)
        expected = manifest["files"][relative]["sha256"]
    if hashlib.sha256(target.read_bytes()).hexdigest() != expected:
        raise RuntimeError("Evidence checksum mismatch. This artifact is not the unchanged published file")
    return target
