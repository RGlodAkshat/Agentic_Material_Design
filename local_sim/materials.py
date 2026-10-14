"""Selectable constitutive inputs; catalog entries are not calibrated print data."""
from __future__ import annotations

from copy import deepcopy
import math


CATALOG = {
    "pla_assumed": {
        "name": "PLA_ASSUMED_UNCALIBRATED", "model": "elastoplastic",
        "density_kg_m3": 1240.0, "youngs_modulus_mpa": 3000.0, "poissons_ratio": .36,
        "plastic_curve": [[0.0, 52.0], [.02, 55.0], [1.0, 55.0]],
    },
    "aluminium_elastic_reference": {
        "name": "ALUMINIUM_ELASTIC_REFERENCE", "model": "linear_elastic",
        "density_kg_m3": 2700.0, "youngs_modulus_mpa": 69000.0, "poissons_ratio": .33,
    },
    "steel_elastic_reference": {
        "name": "STEEL_ELASTIC_REFERENCE", "model": "linear_elastic",
        "density_kg_m3": 7850.0, "youngs_modulus_mpa": 210000.0, "poissons_ratio": .30,
    },
}
STATUS = "ASSUMED_UNCALIBRATED_NOT_EXPERIMENTALLY_VALIDATED"


def material_catalog():
    return [resolve_material({"id": key}) for key in CATALOG]


def resolve_material(value):
    """Resolve a catalog ID or explicit custom properties without hidden overrides."""
    if not isinstance(value, dict):
        raise ValueError("material: expected an object")
    allowed = {"id", "name", "model", "density_kg_m3", "youngs_modulus_mpa", "poissons_ratio", "plastic_curve"}
    unknown = set(value) - allowed
    if unknown:
        raise ValueError(f"material: unknown fields {sorted(unknown)}")
    if "id" in value and value["id"] != "custom":
        if value["id"] not in CATALOG:
            raise ValueError(f"material.id: choose {list(CATALOG)} or custom")
        if set(value) != {"id"}:
            raise ValueError("material: catalog selection accepts only id; use id=custom for changed properties")
        result = deepcopy(CATALOG[value["id"]])
        result["id"] = value["id"]
    else:
        result = deepcopy(value)
        result["id"] = "custom"
        result.setdefault("name", "CUSTOM_UNCALIBRATED")
        result.setdefault("model", "elastoplastic" if "plastic_curve" in result else "linear_elastic")
    if not isinstance(result["name"], str) or not result["name"].strip() or any(ord(c) < 32 or ord(c) > 126 for c in result["name"]):
        raise ValueError("material.name: use a nonempty printable ASCII name")
    if len(result["name"]) > 80:
        raise ValueError("material.name: maximum 80 characters")
    if result["model"] not in ("linear_elastic", "elastoplastic"):
        raise ValueError("material.model: choose linear_elastic or elastoplastic")
    for key in ("density_kg_m3", "youngs_modulus_mpa", "poissons_ratio"):
        number = result.get(key)
        if isinstance(number, bool) or not isinstance(number, (int, float)) or not math.isfinite(number):
            raise ValueError(f"material.{key}: expected a finite number")
        if (not -1 < number < .5) if key == "poissons_ratio" else number <= 0:
            raise ValueError(f"material.{key}: outside physical range")
        result[key] = float(number)
    if result["model"] == "linear_elastic":
        if "plastic_curve" in result:
            raise ValueError("material.plastic_curve: not used by linear_elastic; remove it")
    else:
        curve = result.get("plastic_curve")
        if not isinstance(curve, list) or len(curve) < 2:
            raise ValueError("material.plastic_curve: at least two [plastic_strain, stress_mpa] points required")
        previous = -1.0
        for i, point in enumerate(curve):
            if not isinstance(point, (list, tuple)) or len(point) != 2 or any(isinstance(n, bool) or not isinstance(n, (int, float)) or not math.isfinite(n) for n in point):
                raise ValueError(f"material.plastic_curve[{i}]: expected two finite numbers")
            strain, stress = point
            if strain <= previous or strain < 0 or stress <= 0 or (i == 0 and strain != 0):
                raise ValueError("material.plastic_curve: start at zero plastic strain, strictly increase strain, use positive stresses")
            if i and stress < curve[i-1][1]:
                raise ValueError("material.plastic_curve: softening needs an objective damage model and is not supported")
            previous = strain
        result["plastic_curve"] = [[float(a), float(b)] for a, b in curve]
    result["calibration_status"] = STATUS
    result["experimental_validation"] = False
    result["source"] = "Project reference inputs; not an alloy certificate or measured printed-material curve"
    return result
