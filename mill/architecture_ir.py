# -*- coding: utf-8 -*-
"""ArchitectureIR v0.1: evidence-preserving architectural model envelope.

The module deliberately validates referential integrity without requiring
jsonschema at runtime. Geometry measurements are facts; semantic classes and
construction relations remain explicit, reviewable interpretations.
"""
from __future__ import annotations

import hashlib
import json
import re
from typing import Any, Dict, Iterable, List

SCHEMA_VERSION = "0.1.0"
_SHA256 = re.compile(r"^[a-fA-F0-9]{64}$")


class ArchitectureIRValidationError(ValueError):
    """Raised when an ArchitectureIR document violates core invariants."""


def canonical_json_digest(document: Dict[str, Any]) -> str:
    """Stable digest; timestamps and filesystem ordering are not injected."""
    payload = json.dumps(
        document, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _unique_ids(items: Iterable[dict], key: str, label: str, errors: List[str]) -> set:
    found = set()
    for index, item in enumerate(items):
        value = item.get(key)
        if not isinstance(value, str) or not value:
            errors.append(f"{label}[{index}].{key}: required non-empty string")
        elif value in found:
            errors.append(f"{label}[{index}].{key}: duplicate id {value!r}")
        else:
            found.add(value)
    return found


def validate_architecture_ir(document: Dict[str, Any]) -> List[str]:
    """Return deterministic validation errors; empty list means core-valid.

    This is an invariant validator, not a substitute for full JSON Schema
    validation or engineering review.
    """
    errors: List[str] = []
    if not isinstance(document, dict):
        return ["document: expected object"]
    required = ("schema_version", "project", "source_assets",
                "geometry_facts", "elements", "relations", "evidence")
    for key in required:
        if key not in document:
            errors.append(f"document.{key}: missing required field")
    if errors:
        return errors
    if document["schema_version"] != SCHEMA_VERSION:
        errors.append(f"schema_version: expected {SCHEMA_VERSION}")
    if not isinstance(document["project"], dict):
        errors.append("project: expected object")
        return errors

    collections = ("source_assets", "geometry_facts", "elements", "relations", "evidence")
    for name in collections:
        if not isinstance(document[name], list):
            errors.append(f"{name}: expected array")
    if errors:
        return errors

    assets = _unique_ids(document["source_assets"], "source_asset_id", "source_assets", errors)
    geometries = _unique_ids(document["geometry_facts"], "geometry_id", "geometry_facts", errors)
    elements = _unique_ids(document["elements"], "element_id", "elements", errors)
    _unique_ids(document["relations"], "relation_id", "relations", errors)
    evidence = _unique_ids(document["evidence"], "evidence_id", "evidence", errors)

    for i, asset in enumerate(document["source_assets"]):
        if not _SHA256.fullmatch(str(asset.get("sha256", ""))):
            errors.append(f"source_assets[{i}].sha256: expected 64-char SHA-256")

    for i, fact in enumerate(document["geometry_facts"]):
        if fact.get("source_asset_id") not in assets:
            errors.append(f"geometry_facts[{i}].source_asset_id: unknown source asset")
        if not _SHA256.fullmatch(str(fact.get("geometry_sha256", ""))):
            errors.append(f"geometry_facts[{i}].geometry_sha256: expected 64-char SHA-256")
        if fact.get("unit") not in {"m", "mm", "cm", "ft", "in", "unknown"}:
            errors.append(f"geometry_facts[{i}].unit: unsupported or missing unit")
        bbox = fact.get("bbox", {})
        if not isinstance(bbox, dict) or not all(k in bbox for k in ("min", "max")):
            errors.append(f"geometry_facts[{i}].bbox: min/max required")
        elif not all(isinstance(bbox[k], list) and len(bbox[k]) == 3 for k in ("min", "max")):
            errors.append(f"geometry_facts[{i}].bbox: min/max must be vec3")

    for i, element in enumerate(document["elements"]):
        refs = element.get("geometry_refs", [])
        if not isinstance(refs, list) or not refs:
            errors.append(f"elements[{i}].geometry_refs: at least one geometry ref required")
        else:
            for ref in refs:
                if ref not in geometries:
                    errors.append(f"elements[{i}].geometry_refs: unknown geometry {ref!r}")
        for j, candidate in enumerate(element.get("class_candidates", [])):
            for ref in candidate.get("evidence_refs", []):
                if ref not in evidence:
                    errors.append(f"elements[{i}].class_candidates[{j}]: unknown evidence {ref!r}")
            confidence = candidate.get("confidence")
            if confidence is not None and (not isinstance(confidence, (int, float)) or not 0 <= confidence <= 1):
                errors.append(f"elements[{i}].class_candidates[{j}].confidence: expected [0,1]")

    for i, relation in enumerate(document["relations"]):
        if relation.get("source_element") not in elements:
            errors.append(f"relations[{i}].source_element: unknown element")
        if relation.get("target_element") not in elements:
            errors.append(f"relations[{i}].target_element: unknown element")
        if relation.get("source_element") == relation.get("target_element"):
            errors.append(f"relations[{i}]: self relation is not allowed")
        for ref in relation.get("evidence_refs", []):
            if ref not in evidence:
                errors.append(f"relations[{i}]: unknown evidence {ref!r}")

    return errors


def assert_valid_architecture_ir(document: Dict[str, Any]) -> None:
    errors = validate_architecture_ir(document)
    if errors:
        raise ArchitectureIRValidationError("; ".join(errors))


def example_document() -> Dict[str, Any]:
    """Small synthetic example for tests and documentation; not a real building."""
    return {
        "schema_version": SCHEMA_VERSION,
        "project": {
            "project_id": "GAI-EXAMPLE",
            "name": "Synthetic post-and-beam sample",
            "coordinate_frame": "building-local:+Z-up"
        },
        "source_assets": [{
            "source_asset_id": "SRC-001",
            "uri": "fixture://synthetic-frame",
            "sha256": "a" * 64,
            "format": "synthetic",
            "license_status": "cleared",
            "license_ref": "fixture"
        }],
        "geometry_facts": [{
            "geometry_id": "GEO-001",
            "source_asset_id": "SRC-001",
            "source_node_path": "/Frame/Post-A",
            "geometry_sha256": "b" * 64,
            "unit": "m",
            "coordinate_frame": "building-local:+Z-up",
            "bbox": {"min": [0.0, 0.0, 0.0], "max": [0.2, 0.2, 3.0]},
            "metrics": {"vertex_count": 8, "face_count": 12, "surface_area": 3.0, "volume": 0.12},
            "topology_status": "watertight",
            "feature_refs": []
        }],
        "elements": [{
            "element_id": "EL-001",
            "geometry_refs": ["GEO-001"],
            "class_candidates": [{
                "class": "structural_column",
                "status": "candidate",
                "evidence_refs": ["EV-001"],
                "confidence": 0.72
            }],
            "storey_ref": "F1",
            "review_state": "pending",
            "notes": "Synthetic fixture; candidate is not a confirmed structural role."
        }],
        "relations": [],
        "evidence": [{
            "evidence_id": "EV-001",
            "evidence_type": "geometric_measurement",
            "source_ref": "GEO-001",
            "method": "principal_axis_fixture",
            "rule_id": "GAI-GEOM-AXIS-001",
            "rule_version": "0.1.0",
            "result": {"axis_direction": [0.0, 0.0, 1.0]},
            "status": "derived",
            "reviewer": None,
            "reviewed_at": None
        }]
    }
