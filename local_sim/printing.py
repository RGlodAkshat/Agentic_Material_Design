"""On-demand manufacturing exports of saved shell meshes; never run a solver.

The saved triangulated midsurface is thickened along area-weighted vertex normals.
This is a faceted normal-offset approximation, not an analytic CAD offset. Measured
face-normal separations and boundary extensions are reported explicitly. No faces
are deleted, remeshed or repaired to make a rejected part appear printable.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
from html import escape
import io
import json
import logging
import math
from pathlib import Path
import re
import shutil
import struct
import threading
import time
import uuid
import zipfile
import xml.etree.ElementTree as ET

import numpy as np
from scipy.spatial import cKDTree
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

VERSION = "saved-shell-normal-offset-1"
MAX_SOURCE_BYTES = 50 * 1024 * 1024
MAX_VERTICES = 60_000
MAX_TRIANGLES = 100_000
MAX_PAIRS = 2_000_000
MAX_SECONDS = 120
FILES = {"specimen.stl", "specimen.3mf", "design_parameters.json", "manufacturing_report.pdf",
         "manufacturing_report.html", "preview.svg", "section.svg", "README_PRINTING.md", "manifest.json"}
LOG = logging.getLogger(__name__)


def now():
    return datetime.now(timezone.utc).isoformat()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def save(path, value):
    path = Path(path)
    temporary = path.with_name(path.name + "." + uuid.uuid4().hex + ".tmp")
    try:
        temporary.write_text(json.dumps(value, indent=2, allow_nan=False), encoding="utf-8")
        # Windows readers, antivirus and OneDrive may briefly deny replacement.
        # Preserve atomic writes, retry sharing violations, and never truncate
        # the previous record as a fallback.
        for attempt in range(8):
            try:
                temporary.replace(path)
                break
            except PermissionError:
                if attempt == 7:
                    raise
                time.sleep(min(.02 * 2**attempt, .5))
    finally:
        try:
            temporary.unlink(missing_ok=True)
        except OSError:
            pass


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def options(value=None):
    value = {} if value is None else value
    if not isinstance(value, dict) or set(value) - {"nozzle_diameter_mm", "nozzle_confirmed"}:
        raise ValueError("Printing options: nozzle_diameter_mm and nozzle_confirmed only")
    nozzle = value.get("nozzle_diameter_mm", .4)
    confirmed = value.get("nozzle_confirmed", False)
    if isinstance(nozzle, bool) or not isinstance(nozzle, (int, float)) or nozzle not in (.2, .4, .6, .8):
        raise ValueError("Select an H2S nozzle: 0.2, 0.4, 0.6 or 0.8 mm")
    if not isinstance(confirmed, bool):
        raise ValueError("nozzle_confirmed must be true or false")
    return {"printer": "Bambu Lab H2S AMS Combo", "build_volume_mm": [340, 320, 340],
            "nozzle_diameter_mm": float(nozzle), "nozzle_confirmed": confirmed,
            "slicer": "Bambu Studio", "sliced": False}


def _triangles(vertices, faces):
    p = vertices[faces]
    return np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])


def _edges(faces):
    directed = np.concatenate([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]])
    edges, inverse, counts = np.unique(np.sort(directed, axis=1), axis=0, return_inverse=True, return_counts=True)
    orientation = np.bincount(inverse, weights=np.where(directed[:, 0] < directed[:, 1], 1, -1))
    return directed, inverse, counts, orientation


def thicken(mesh):
    vertices = np.asarray(mesh["vertices_mm"], dtype=float)
    raw = np.asarray(mesh["triangles"])
    if vertices.ndim != 2 or vertices.shape[1] != 3 or len(vertices) < 3 or not np.isfinite(vertices).all():
        raise ValueError("Saved mesh has invalid vertices")
    if len(vertices) > MAX_VERTICES or len(raw) > MAX_TRIANGLES:
        raise ValueError(f"Export budget: at most {MAX_VERTICES:,} source nodes and {MAX_TRIANGLES:,} triangles")
    if raw.ndim != 2 or raw.shape[1] != 3 or not np.issubdtype(raw.dtype, np.integer) or len(raw) == 0:
        raise ValueError("Saved mesh has invalid triangle indices")
    faces = raw.astype(np.int64) - mesh.get("index_base", 1)
    if faces.min() < 0 or faces.max() >= len(vertices):
        raise ValueError("Saved mesh triangle index is outside its vertices")
    thickness = mesh.get("shell_wall_thickness_mm")
    if isinstance(thickness, bool) or not isinstance(thickness, (int, float)) or not math.isfinite(thickness) or thickness <= 0:
        raise ValueError("Saved resolved shell thickness is unavailable or invalid")
    cross = _triangles(vertices, faces)
    area2 = np.linalg.norm(cross, axis=1)
    if np.any(area2 < 1e-12):
        raise ValueError("Saved mesh has degenerate triangles")
    if len(np.unique(vertices, axis=0)) != len(vertices) or len(np.unique(np.sort(faces, axis=1), axis=0)) != len(faces):
        raise ValueError("Saved mesh contains duplicate vertices or triangles")
    directed, inverse, counts, orientation = _edges(faces)
    if np.any(counts > 2) or np.any(orientation[counts == 2] != 0):
        raise ValueError("Saved midsurface is non-manifold or inconsistently oriented")
    normals = np.zeros_like(vertices)
    for k in range(3):
        np.add.at(normals, faces[:, k], cross)
    magnitude = np.linalg.norm(normals, axis=1)
    if np.any(magnitude < 1e-12):
        raise ValueError("Saved mesh has undefined vertex normals")
    normals /= magnitude[:, None]
    n = len(vertices)
    solid = np.concatenate([vertices + thickness / 2 * normals, vertices - thickness / 2 * normals])
    boundary = directed[counts[inverse] == 1]
    caps = np.array([[v, u, u+n] for u, v in boundary] + [[v, u+n, v+n] for u, v in boundary], dtype=np.int64).reshape(-1, 3)
    triangles = np.concatenate([faces, faces[:, [0, 2, 1]] + n, caps])
    # A local fold caused by offsetting is rejected, not silently repaired.
    for offset in (solid[:n], solid[n:]):
        if np.any(np.einsum("ij,ij->i", _triangles(offset, faces), cross) <= 0):
            raise ValueError("Thickness offsets turn a wall triangle over; this design needs CAD review")
    separation = thickness * np.einsum("ij,ij->i", normals[faces].mean(axis=1), cross / area2[:, None])
    stats = {"method": VERSION, "source_node_count": n, "source_triangle_count": len(faces),
             "boundary_edge_count": len(boundary), "nominal_thickness_mm": float(thickness),
             "nodal_offset_pair_distance_mm": float(thickness),
             "source_face_normal_separation_mm": {"minimum": float(separation.min()), "median": float(np.median(separation)), "maximum": float(separation.max())},
             "source_surface_area_mm2": float(area2.sum()/2),
             "boundary_treatment": "Offset wall cut edges are closed with side faces; no end plates or clipping are added",
             "approximation": "Faceted saved-mesh normal offsets. Face-normal separation varies with curvature; this is not an exact analytic constant-thickness offset."}
    return solid, triangles, stats


def _intersects(a, b, tolerance):
    """Vectorised separating-axis triangle/triangle test, including coplanarity."""
    ea = np.roll(a, -1, axis=1) - a
    eb = np.roll(b, -1, axis=1) - b
    na = np.cross(ea[:, 0], ea[:, 1]); nb = np.cross(eb[:, 0], eb[:, 1])
    axes = np.concatenate([na[:, None], nb[:, None],
                           np.cross(ea[:, :, None], eb[:, None, :]).reshape(-1, 9, 3),
                           np.cross(na[:, None], ea), np.cross(nb[:, None], eb)], axis=1)
    norms = np.linalg.norm(axes, axis=2)
    axes /= np.maximum(norms[:, :, None], 1e-30)
    pa = np.einsum("nvi,nai->nav", a, axes); pb = np.einsum("nvi,nai->nav", b, axes)
    separated = (pa.max(axis=2) < pb.min(axis=2)-tolerance) | (pb.max(axis=2) < pa.min(axis=2)-tolerance)
    return ~np.any(separated & (norms > 1e-14), axis=1)


def audit_solid(vertices, faces, progress=None):
    if np.any(np.linalg.norm(_triangles(vertices, faces), axis=1) < 1e-12):
        raise ValueError("Solid construction produced a degenerate triangle")
    directed, inverse, counts, orientation = _edges(faces)
    if np.any(counts != 2) or np.any(orientation != 0):
        raise ValueError("Export is not a consistently oriented watertight two-manifold")
    graph = coo_matrix((np.ones(len(directed)), (directed[:, 0], directed[:, 1])), shape=(len(vertices), len(vertices)))
    components = connected_components(graph, directed=False, return_labels=False)
    if components != 1:
        raise ValueError("Export contains disconnected material components")
    shifted = vertices - vertices.mean(axis=0)
    p = shifted[faces]
    volume = float(np.einsum("ij,ij->i", p[:, 0], np.cross(p[:, 1], p[:, 2])).sum()/6)
    if not math.isfinite(volume) or volume <= 1e-10:
        raise ValueError("Solid has non-positive enclosed volume")
    # Broad phase is bounded in memory; exact SAT checks use all non-neighbour pairs.
    p = vertices[faces]
    lo, hi, centres = p.min(axis=1), p.max(axis=1), p.mean(axis=1)
    radius = np.linalg.norm(p-centres[:, None], axis=2).max(axis=1)
    tree = cKDTree(centres)
    max_radius = float(radius.max())
    tolerance = max(1e-8, float(np.ptp(vertices, axis=0).max())*1e-9)
    checked = 0; shared_checked = 0; started = time.monotonic()
    deadline = started + MAX_SECONDS; last_progress = started - 1
    if progress:
        progress(55, f"Intersection audit: 0/{len(faces):,} faces", activity={
            "completed": 0, "total": len(faces), "unit": "faces", "eta_seconds": None,
            "scope": "Intersection audit; file generation follows", "pairs_checked": 0})
    for start in range(0, len(faces), 128):
        if time.monotonic() > deadline:
            raise ValueError("Intersection-check time budget exceeded; export requires offline CAD review")
        search_radius = radius[start:start+128]+max_radius+tolerance
        candidate_count = tree.query_ball_point(centres[start:start+128], search_radius, return_length=True)
        if int(candidate_count.sum()) > MAX_PAIRS:
            raise ValueError("Intersection broad-phase memory budget exceeded; export requires offline CAD review")
        neighbours = tree.query_ball_point(centres[start:start+128], search_radius)
        left, right, trim = [], [], []
        for i, candidates in enumerate(neighbours, start):
            js = np.asarray([j for j in candidates if j > i], dtype=np.int64)
            if not len(js):
                continue
            js = js[np.all(lo[js] <= hi[i]+tolerance, axis=1) & np.all(hi[js] >= lo[i]-tolerance, axis=1)]
            if not len(js):
                continue
            shared = np.any(faces[js, :, None] == faces[i][None, None, :], axis=(1, 2))
            left.extend([i]*len(js)); right.extend(js.tolist()); trim.extend(shared.tolist())
        checked += len(left)
        if checked > MAX_PAIRS:
            raise ValueError("Intersection candidate budget exceeded; export requires offline CAD review")
        if left:
            a, b = np.array(left), np.array(right)
            aa, bb = p[a].copy(), p[b].copy()
            shared = np.array(trim, dtype=bool)
            shared_checked += int(shared.sum())
            # Trim only the legitimate shared vertex/edge contacts, retaining
            # tests for overlapping interiors of adjacent triangles.
            for triangle in (aa, bb):
                triangle[shared] += 1e-6 * (triangle[shared].mean(axis=1)[:, None] - triangle[shared])
            hits = _intersects(aa, bb, tolerance)
            if np.any(hits):
                k = int(np.flatnonzero(hits)[0])
                raise ValueError(f"Offset solid has an intersection between faces {a[k]} and {b[k]}; no print model released")
        clock = time.monotonic()
        done = min(start + 128, len(faces))
        if progress and (clock - last_progress >= .4 or done == len(faces)):
            elapsed = clock - started
            eta = elapsed * (len(faces)-done) / done if elapsed >= .5 else None
            progress(55 + int(20*done/len(faces)), f"Intersection audit: {done:,}/{len(faces):,} faces", activity={
                "completed": done, "total": len(faces), "unit": "faces", "eta_seconds": eta,
                "scope": "Intersection audit; file generation follows", "pairs_checked": checked,
                "rate_per_second": done / max(elapsed, 1e-9)})
            last_progress = clock
    # Shared topology is trimmed by a relative 1e-6 before testing interiors.
    # This finite-tolerance numerical check is not a CAD-kernel certificate.
    return {"watertight": True, "consistent_orientation": True, "connected_components": int(components),
            "positive_volume": True, "volume_mm3": volume,
            "vertex_count": len(vertices), "triangle_count": len(faces),
            "non_neighbour_intersection_check": "passed", "intersection_pairs_checked": checked,
            "shared_contact_pairs_checked": shared_checked,
            "intersection_scope": "All AABB-overlapping triangle pairs. Shared-vertex/edge pairs are shrunk toward face centroids by 1e-6 to exclude legitimate topology contacts; intersections below this trimming scale/tolerance are unresolved. Local offset triangle inversion is checked separately.",
            "self_intersection_certified": False}


def write_stl(path, vertices, faces):
    tri = vertices[faces].astype("<f4")
    normal = np.cross(tri[:, 1]-tri[:, 0], tri[:, 2]-tri[:, 0])
    if np.any(np.linalg.norm(normal, axis=1) == 0):
        raise ValueError("STL float32 precision collapses a triangle; no print model released")
    normal /= np.linalg.norm(normal, axis=1)[:, None]
    records = np.zeros(len(faces), dtype=[("normal", "<f4", (3,)), ("vertices", "<f4", (3, 3)), ("attribute", "<u2")])
    records["normal"] = normal; records["vertices"] = tri
    path.write_bytes(b"TPMS manufacturing export; units=millimetres".ljust(80, b" ") + struct.pack("<I", len(faces)) + records.tobytes())


def write_3mf(path, vertices, faces, title):
    ns = "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"
    ET.register_namespace("", ns)
    model = ET.Element(f"{{{ns}}}model", {"unit": "millimeter", "{http://www.w3.org/XML/1998/namespace}lang": "en-US"})
    ET.SubElement(model, f"{{{ns}}}metadata", {"name": "Title"}).text = title
    resources = ET.SubElement(model, f"{{{ns}}}resources")
    obj = ET.SubElement(resources, f"{{{ns}}}object", {"id": "1", "type": "model"})
    mesh = ET.SubElement(obj, f"{{{ns}}}mesh")
    vs = ET.SubElement(mesh, f"{{{ns}}}vertices")
    # Translate into non-negative print coordinates; source transformation is recorded.
    for v in vertices - vertices.min(axis=0):
        ET.SubElement(vs, f"{{{ns}}}vertex", dict(zip(("x", "y", "z"), (f"{x:.9g}" for x in v))))
    fs = ET.SubElement(mesh, f"{{{ns}}}triangles")
    for face in faces:
        ET.SubElement(fs, f"{{{ns}}}triangle", dict(zip(("v1", "v2", "v3"), map(str, face))))
    build = ET.SubElement(model, f"{{{ns}}}build")
    ET.SubElement(build, f"{{{ns}}}item", {"objectid": "1"})
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", '<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/></Types>')
        z.writestr("_rels/.rels", '<?xml version="1.0"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Target="/3D/3dmodel.model" Id="rel0" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/></Relationships>')
        z.writestr("3D/3dmodel.model", ET.tostring(model, encoding="utf-8", xml_declaration=True))


def preview_svg(vertices, faces, *, section=False):
    if section:
        p = vertices[faces]; z = float((vertices[:, 2].min()+vertices[:, 2].max())/2)
        segments = []
        for k in range(3):
            a, b = p[:, k], p[:, (k+1)%3]
            mask = (a[:, 2] > z) != (b[:, 2] > z)
            points = a[mask] + ((z-a[mask, 2])/(b[mask, 2]-a[mask, 2]))[:, None]*(b[mask]-a[mask])
            for index, point in zip(np.flatnonzero(mask), points):
                segments.append((int(index), point[:2]))
        by_face = {}
        for index, point in segments: by_face.setdefault(index, []).append(point)
        shape = [(np.array(v), "none") for v in by_face.values() if len(v) == 2]
        label = f"Mid-height section at source Z = {z:.4g} mm"
    else:
        basis = np.array([[.7071, -.7071, 0], [.4082, .4082, -.8165]])
        projected = vertices @ basis.T
        direction = np.array([1., 1., 1.])
        normals = _triangles(vertices, faces)
        order = np.argsort(vertices[faces].mean(axis=1) @ direction)
        shape = [(projected[faces[i]], "#7cbfb1") for i in order if normals[i] @ direction > 0]
        label = "Undeformed solid / assigned source orientation"
    if not shape:
        raise ValueError("Could not construct an export preview")
    points = np.concatenate([x for x, _ in shape]); lo, hi = points.min(axis=0), points.max(axis=0)
    scale = 630/max(float(np.ptp(points, axis=0).max()), 1e-9)
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 760 760"><title>{escape(label)}</title><rect width="760" height="760" fill="#f6f5f0"/><text x="30" y="40" font-family="Arial" font-size="17" fill="#183847">{escape(label)}</text>']
    for p, color in shape:
        q = (p-(lo+hi)/2)*scale + [380, 400]
        pts = " ".join(f"{x:.3f},{y:.3f}" for x, y in q)
        parts.append(f'<polyline points="{pts}" fill="{color}" stroke="#225b59" stroke-width="0.45"/>' if section else f'<polygon points="{pts}" fill="{color}" stroke="#447f76" stroke-width="0.15"/>')
    parts.append('</svg>')
    return "\n".join(parts)


def write_pdf(path, lines):
    """Portable one-page lab sheet with standard PDF fonts; no extra dependency."""
    import textwrap
    rendered = []
    for value in lines:
        rendered += textwrap.wrap(str(value), width=96) or [""]
    rendered = rendered[:65]
    commands = ["BT /F1 10 Tf 13 TL 36 800 Td"]
    for i, line in enumerate(rendered):
        text = line.encode("ascii", "replace").decode().replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        commands.append(("T* " if i else "") + f"({text}) Tj")
    commands.append("ET"); stream = "\n".join(commands).encode("ascii")
    objects = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
               b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
               b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>", b"<< /Length "+str(len(stream)).encode()+b" >>\nstream\n"+stream+b"\nendstream"]
    data = bytearray(b"%PDF-1.4\n"); offsets = [0]
    for i, obj in enumerate(objects, 1):
        offsets.append(len(data)); data += f"{i} 0 obj\n".encode()+obj+b"\nendobj\n"
    start = len(data); data += f"xref\n0 {len(objects)+1}\n0000000000 65535 f \n".encode()
    for offset in offsets[1:]: data += f"{offset:010} 00000 n \n".encode()
    data += f"trailer << /Size 6 /Root 1 0 R >>\nstartxref\n{start}\n%%EOF\n".encode()
    path.write_bytes(data)


class PrintExportService:
    def __init__(self, app):
        self.app = app
        self.root = app.jobs / "_printing"
        self.root.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock(); self.active = None
        self.records = {}
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="printing-export")
        for path in self.root.glob("*/status.json"):
            try:
                data = read(path)
                if data["status"] not in ("completed", "failed"):
                    data.update(status="failed", stage="Export interrupted", finished_at=now(), updated_at=now(),
                                error="Export interrupted by a server restart; generate it again.")
                self.records[data["id"]] = data
                if data["status"] == "failed":
                    try:
                        self._persist(data["id"], data)
                    except OSError:
                        LOG.exception("Could not persist recovered printing export %s", data["id"])
            except (ValueError, KeyError, OSError):
                continue

    def close(self):
        self.executor.shutdown(wait=True)

    def directory(self, key):
        if not isinstance(key, str) or not re.fullmatch(r"[a-f0-9]{24}", key):
            raise FileNotFoundError("Unknown printing export")
        path = self.root / key
        if key not in self.records and not (path / "status.json").is_file():
            raise FileNotFoundError("Unknown printing export")
        return path

    def status(self, key):
        with self.lock:
            self.directory(key)
            if key not in self.records:
                self.records[key] = read(self.root / key / "status.json")
            value = deepcopy(self.records[key])
            busy = value["status"] not in ("completed", "failed")
            if busy and self.active != key:
                value.update(status="failed", stage="Export worker stopped", finished_at=now(), updated_at=now(),
                             error="The export worker stopped before completion. Generate the package again.")
                try:
                    self._persist(key, value)
                except OSError:
                    LOG.exception("Could not persist failed printing export %s", key)
                busy = False
            clock = datetime.now(timezone.utc)
            end = datetime.fromisoformat(value.get("finished_at", clock.isoformat()))
            begin = datetime.fromisoformat(value["created_at"])
            updated = datetime.fromisoformat(value.get("updated_at", value["created_at"]))
            value["timing"] = {"elapsed_seconds": max(0, (end-begin).total_seconds()),
                               "last_activity_seconds": max(0, (clock-updated).total_seconds()),
                               "worker_alive": busy and self.active == key,
                               "eta_scope": "Current intersection audit only; packaging follows"}
            return value

    def _persist(self, key, value):
        # GET polling reads a locked memory snapshot, not the file being replaced.
        # Keep failures visible even if Windows also denies the failure write.
        value.pop("persistence_warning", None)
        self.records[key] = deepcopy(value)
        try:
            save(self.root / key / "status.json", value)
        except OSError as error:
            value["persistence_warning"] = "Could not save export status to disk: " + str(error)[:600]
            self.records[key] = deepcopy(value)
            raise

    def list_for_run(self, run_id):
        self.app.directory(run_id)
        values = []
        with self.lock:
            for key in list(self.records):
                value = self.status(key)
                if value.get("run_id") == run_id:
                    values.append({k: v for k, v in value.items() if k not in ("events", "report")})
        return {"exports": sorted(values, key=lambda x: x["created_at"], reverse=True)[:5]}

    def file(self, key, name):
        directory = self.directory(key)
        if self.status(key)["status"] != "completed":
            raise FileNotFoundError("Printing package is available after export completes")
        if name == "printing-package.zip":
            path = directory / name
            if sha(path.read_bytes()) != self.status(key)["package_sha256"]:
                raise RuntimeError("Printing package checksum changed; generate the export again")
            return path
        if name not in FILES:
            raise FileNotFoundError("Unknown printing artifact")
        path = directory / name
        manifest_path = directory / "manifest.json"
        if sha(manifest_path.read_bytes()) != self.status(key)["manifest_sha256"]:
            raise RuntimeError("Printing manifest checksum changed; generate the export again")
        expected = read(manifest_path).get("files", {}).get(name)
        if name != "manifest.json" and (not expected or sha(path.read_bytes()) != expected):
            raise RuntimeError("Printing artifact checksum changed; generate the export again")
        return path

    def submit(self, run_id, supplied=None):
        profile = options(supplied)
        detail = self.app.run_detail(run_id)
        if detail["state"]["status"] not in ("prepared", "completed"):
            raise ValueError("Choose a prepared or completed saved run for printing export")
        source = self.app.directory(run_id) / "mesh.json"
        if not source.is_file():
            raise ValueError("This run has no saved mesh; prepare a separate case first")
        if source.stat().st_size > MAX_SOURCE_BYTES:
            raise ValueError("Saved mesh exceeds the 50 MiB printing export input budget")
        raw = source.read_bytes(); mesh = json.loads(raw.decode("utf-8-sig"))
        if len(mesh.get("vertices_mm", [])) > MAX_VERTICES or len(mesh.get("triangles", [])) > MAX_TRIANGLES:
            raise ValueError("Saved mesh exceeds the printing export node/triangle budget")
        case_path = source.parent / "case.json"
        fingerprint = {"run_id": run_id, "mesh_sha256": sha(raw), "request": detail.get("request"),
                       "case_sha256": sha(case_path.read_bytes()) if case_path.is_file() else None,
                       "profile": profile, "version": VERSION, "implementation_sha256": sha(Path(__file__).read_bytes())}
        key = sha(json.dumps(fingerprint, sort_keys=True, allow_nan=False).encode())[:24]
        with self.lock:
            directory = self.root / key
            if (directory / "status.json").is_file():
                previous = self.status(key)
                if previous["status"] == "completed":
                    try:
                        self.file(key, "printing-package.zip")
                        for name in FILES:
                            self.file(key, name)
                        return previous | {"reused": True}
                    except (RuntimeError, OSError):
                        pass
                if self.active == key:
                    return previous | {"reused": True}
            if self.active:
                raise RuntimeError("Another printing export is running. Wait for it to finish; simulations remain independent.")
            if shutil.disk_usage(self.root).free < 256*1024*1024:
                raise RuntimeError("Printing export needs at least 256 MiB free disk space")
            directory.mkdir(exist_ok=True)
            record = {"id": key, "kind": "printing_export", "run_id": run_id, "name": detail["name"],
                      "status": "queued", "progress_percent": 0, "stage": "Queued", "created_at": now(),
                      "profile": profile, "events": [], "status_url": f"/api/printing/exports/{key}"}
            self._persist(key, record); self.active = key
            try:
                self.executor.submit(self._work, key, mesh, fingerprint, deepcopy(detail))
            except Exception:
                self.active = None
                record.update(status="failed", error="Could not start the printing export worker")
                self._persist(key, record)
                raise
            return record

    def _update(self, key, status, percent, stage, **fields):
        with self.lock:
            self.directory(key); value = deepcopy(self.records[key])
            clock = now()
            if value["status"] != status:
                value["stage_started_at"] = clock
                value.pop("activity", None)
            if status in ("completed", "failed"):
                value["finished_at"] = clock
            value.update(status=status, progress_percent=percent, stage=stage, updated_at=now(), **fields)
            elapsed = (datetime.fromisoformat(clock)-datetime.fromisoformat(value["created_at"])).total_seconds()
            value["events"] = [*value["events"][-35:], {"time": clock, "elapsed_seconds": elapsed, "stage": stage}]
            self._persist(key, value)

    def _work(self, key, mesh, fingerprint, detail):
        try:
            directory = self.directory(key)
            self._update(key, "generating", 10, "Constructing wall offsets and closed cut edges")
            vertices, faces, construction = thicken(mesh)
            self._update(key, "validating", 50, "Checking closed geometry and triangle intersections")
            audit = audit_solid(vertices, faces, lambda p, s, **fields: self._update(key, "validating", p, s, **fields))
            density = (detail.get("case") or {}).get("material", {}).get("density_kg_m3")
            if density is None:
                from .config import resolve_case
                density = resolve_case(detail["request"])["material"]["density_kg_m3"]
            density = float(density)
            if not math.isfinite(density) or density <= 0:
                raise ValueError("Saved material density is invalid")
            profile = fingerprint["profile"]
            dims = np.ptp(vertices, axis=0)
            if np.any(dims > profile["build_volume_mm"]):
                raise ValueError("Exported solid exceeds the H2S build volume")
            solid_mass = audit["volume_mm3"]*density/1e9
            shell_mass = construction["source_surface_area_mm2"]*construction["nominal_thickness_mm"]*density/1e9
            warnings = [construction["approximation"],
                        "Slicer paths, overhangs, support removal and real printing are not verified by these geometry checks.",
                        "Offset cut edges can extend outside the simulated midsurface envelope; exported dimensions and transformation are recorded.",
                        "The 3MF is a geometry file with millimetre units, not a configured Bambu Studio project or sliced machine instructions.",
                        "Intersection checks use finite tolerances and trimmed shared contacts; specialist CAD/slicer review remains required."]
            if not profile["nozzle_confirmed"]: warnings.append("Nozzle diameter is assumed; confirm the installed nozzle before slicing.")
            if construction["nominal_thickness_mm"] < 2*profile["nozzle_diameter_mm"]:
                warnings.append("Thin wall relative to nozzle diameter: inspect every sliced layer; this is not an automatic printability failure.")
            separation = construction["source_face_normal_separation_mm"]
            if separation["minimum"] < .9*construction["nominal_thickness_mm"]:
                warnings.append("Some faceted wall-normal separations are more than 10% below nominal thickness; review the geometry before manufacture.")
            report = {"schema_version": 1, "source": fingerprint, "created_at": now(), "source_name": detail["name"],
                      "source_case": deepcopy(detail.get("case")),
                      "geometry_status": "checks_passed_review_required", "slicing_status": "not_sliced", "trial_print_status": "not_verified",
                      "construction": construction, "checks": audit, "warnings": warnings,
                      "outer_dimensions_mm": dims.tolist(), "source_coordinate_bounds_mm": [vertices.min(axis=0).tolist(), vertices.max(axis=0).tolist()],
                      "export_translation_mm": (-vertices.min(axis=0)).tolist(),
                      "orientation": "Source X/Y/Z retained; translation only. No automatic rotation or scaling.",
                      "loading_axis": mesh.get("loading_axis", (detail.get("case") or {}).get("loading_axis", "z")),
                      "density_kg_m3": density, "solid_estimated_mass_kg": solid_mass,
                      "shell_area_thickness_estimated_mass_kg": shell_mass,
                      "solid_vs_shell_mass_difference_percent": 100*(solid_mass/shell_mass-1),
                      "resolved_geometry": {k: mesh.get(k) for k in ("topology", "dimensions_mm", "cells_per_axis", "phase_radians", "samples_per_cell", "shell_wall_thickness_mm")}}
            self._update(key, "packaging", 80, "Writing STL, millimetre 3MF, previews and manufacturing report")
            # Both formats use exactly the same coordinates after the recorded translation.
            translated = vertices - vertices.min(axis=0)
            write_stl(directory / "specimen.stl", translated, faces)
            write_3mf(directory / "specimen.3mf", translated, faces, detail["name"])
            save(directory / "design_parameters.json", report)
            (directory / "preview.svg").write_text(preview_svg(vertices, faces), encoding="utf-8")
            (directory / "section.svg").write_text(preview_svg(vertices, faces, section=True), encoding="utf-8")
            self._update(key, "packaging", 90, "Creating manufacturing report and source manifest", phase="files")
            lines = ["TPMS MANUFACTURING EXPORT - GEOMETRY REVIEW SHEET", "", f"Run: {fingerprint['run_id']} | {detail['name']}",
                     f"Printer: {profile['printer']} | Nozzle: {profile['nozzle_diameter_mm']} mm ({'confirmed' if profile['nozzle_confirmed'] else 'assumed'})",
                     f"Solid dimensions (mm): {' x '.join(f'{x:.4f}' for x in dims)}",
                     f"Nominal wall thickness: {construction['nominal_thickness_mm']:.6g} mm",
                     f"Face-normal separations (mm): min {separation['minimum']:.5g}, median {separation['median']:.5g}, max {separation['maximum']:.5g}",
                     f"Solid volume: {audit['volume_mm3']:.5g} mm3 | Estimated mass: {solid_mass*1000:.5g} g",
                     f"Thin-shell estimate: {shell_mass*1000:.5g} g | Difference: {report['solid_vs_shell_mass_difference_percent']:.3f}%",
                     f"Triangles: {len(faces):,} | Components: 1 | Watertight and oriented: passed",
                     f"Non-neighbour intersection candidate pairs checked: {audit['intersection_pairs_checked']:,}",
                     f"Source loading axis: {report['loading_axis']} | Orientation: source axes retained",
                     f"Source mesh SHA-256: {fingerprint['mesh_sha256']}", "", "REVIEW REQUIRED", *warnings,
                     "", "Open specimen.3mf in Bambu Studio. Select the installed H2S nozzle, exact filament and build plate.",
                     "Confirm scale, orientation, continuous walls, supports and estimated material use. Save a printer project.",
                     "Inspect the sliced layers before generating machine-specific instructions and conducting a trial print."]
            write_pdf(directory / "manufacturing_report.pdf", lines)
            (directory / "manufacturing_report.html").write_text('<!doctype html><meta charset="utf-8"><title>Manufacturing review</title><style>body{font:16px system-ui;max-width:960px;margin:40px auto;line-height:1.6}img{width:48%}pre{white-space:pre-wrap}</style><h1>Manufacturing export</h1><pre>'+escape("\n".join(lines))+'</pre><img src="preview.svg" alt="Solid geometry"><img src="section.svg" alt="Mid-height cross-section">', encoding="utf-8")
            instructions = """# TPMS printing geometry package

1. Open `specimen.3mf` in Bambu Studio, or import `specimen.stl` explicitly in millimetres.
2. Select the installed **H2S nozzle**, exact filament, build plate and approved process profile.
3. Read `manufacturing_report.pdf` and `design_parameters.json`. Nominal assigned shell thickness and faceted face-normal separation are both reported.
4. Keep 100% scale. The saved source axes and loading direction are recorded; translation only has been applied. Record any subsequent print rotation.
5. Inspect sliced wall continuity, unsupported surfaces, first-layer adhesion and removable supports. Use the explicit lattice geometry; ordinary slicer gyroid infill is a different specimen.
6. Save your Bambu Studio project and review the sliced layer paths before exporting a printer-specific plate file.
7. Trial-print and measure mass, dimensions and accessible walls before making repeat laboratory specimens.

The ZIP contains **geometry and research provenance**, not G-code, a ready-configured slicer project or a guarantee of printability. No end plates, extra material, automatic repairs, scaling or remeshing have been added. Saved simulation inputs and outputs are unchanged.

STL and 3MF share the same solid mesh. 3MF declares millimetre units. The saved simulation uses a shell approximation; the exported solid has explicitly measured boundary extensions and volume. Slicer changes, added caps or thickness changes require a documented new design for a matched simulation comparison.
"""
            (directory / "README_PRINTING.md").write_text(instructions, encoding="utf-8")
            manifest = {"version": VERSION, "run_id": fingerprint["run_id"], "source_mesh_sha256": fingerprint["mesh_sha256"],
                        "files": {name: sha((directory/name).read_bytes()) for name in sorted(FILES-{"manifest.json"})}}
            save(directory / "manifest.json", manifest)
            archive = directory / "printing-package.zip"
            temporary = directory / "printing-package.tmp.zip"
            self._update(key, "packaging", 95, "Compressing checked files into the downloadable ZIP", phase="zip")
            with zipfile.ZipFile(temporary, "w", zipfile.ZIP_DEFLATED) as z:
                for name in sorted(FILES): z.write(directory / name, name)
            temporary.replace(archive)
            self._update(key, "completed", 100, "Geometry package ready — slicer review required", report=report,
                         download_url=f"/api/printing/exports/{key}/printing-package.zip",
                         preview_url=f"/api/printing/exports/{key}/preview.svg",
                         report_url=f"/api/printing/exports/{key}/manufacturing_report.pdf",
                         manifest_sha256=sha((directory / "manifest.json").read_bytes()),
                         package_sha256=sha(archive.read_bytes()), package_bytes=archive.stat().st_size)
        except Exception as error:
            LOG.exception("Printing export %s failed", key)
            try:
                self._update(key, "failed", 100, "Printing export failed", error=str(error)[:2000])
            except OSError:
                LOG.exception("Printing export %s failure is available in memory; status persistence failed", key)
        finally:
            with self.lock: self.active = None
