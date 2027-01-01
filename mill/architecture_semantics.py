# -*- coding: utf-8 -*-
"""GAI-003 explainable architectural semantic candidate ranking.

The rules rank geometric hypotheses only. They do not certify structural
function, material, construction role, or historical identity.
"""
from __future__ import annotations

import math


DEFAULT_RULES = {
    "version": "0.1.0",
    "elongated_ratio_min": 3.0,
    "plate_thickness_ratio_max": 0.12,
    "vertical_alignment_min": 0.82,
    "horizontal_alignment_max": 0.35,
    "minimum_score": 0.20,
}


def _unit(vector):
    if not isinstance(vector, (list, tuple)) or len(vector) != 3:
        raise ValueError("up_axis must be a 3D vector")
    values = [float(x) for x in vector]
    if not all(math.isfinite(x) for x in values):
        raise ValueError("up_axis must be finite")
    norm = math.sqrt(sum(x * x for x in values))
    if norm <= 1e-12:
        raise ValueError("up_axis must be non-zero")
    return [x / norm for x in values]


def _dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def _clamp01(value):
    return max(0.0, min(1.0, float(value)))


def rank_architectural_candidates(geometry_report, geometry_id,
                                  up_axis=(0.0, 0.0, 1.0), rules=None):
    """Return (candidate_records, evidence_records, diagnostics).

    Scores are deterministic rule-ranking scores, not calibrated probabilities.
    The caller supplies the building-local up axis; it is never guessed from PCA.
    """
    cfg = dict(DEFAULT_RULES)
    if rules:
        cfg.update(rules)
    up = _unit(up_axis)
    axes = geometry_report.get("principal_axes", {}).get("directions")
    ratios = geometry_report.get("principal_axes", {}).get("variance_ratios")
    extents = geometry_report.get("shape_descriptors", {}).get("extent")
    if not (isinstance(axes, list) and len(axes) == 3 and
            isinstance(ratios, list) and len(ratios) == 3 and
            isinstance(extents, list) and len(extents) == 3):
        raise ValueError("geometry report lacks PCA axes, variance ratios or extents")
    if any(not math.isfinite(float(x)) for x in ratios + extents):
        raise ValueError("geometry report contains non-finite descriptors")
    if any(float(x) < 0 for x in extents):
        raise ValueError("geometry extents cannot be negative")

    major = [float(x) for x in axes[0]]
    alignment = abs(_dot(major, up))
    sorted_ext = sorted((float(x) for x in extents), reverse=True)
    long_ratio = sorted_ext[0] / max(sorted_ext[1], 1e-12)
    thin_ratio = sorted_ext[2] / max(sorted_ext[0], 1e-12)
    planarity = float(ratios[2]) / max(float(ratios[0]), 1e-12)

    scores = {
        "column_like": _clamp01((long_ratio - 1.0) / (cfg["elongated_ratio_min"] - 1.0))
                       * _clamp01((alignment - cfg["horizontal_alignment_max"]) /
                                  (1.0 - cfg["horizontal_alignment_max"])),
        "beam_like": _clamp01((long_ratio - 1.0) / (cfg["elongated_ratio_min"] - 1.0))
                     * _clamp01((cfg["vertical_alignment_min"] - alignment) /
                                cfg["vertical_alignment_min"]),
        "plate_like": _clamp01((cfg["plate_thickness_ratio_max"] - thin_ratio) /
                               cfg["plate_thickness_ratio_max"])
                      * _clamp01((0.35 - planarity) / 0.35),
    }
    # A low-score "unresolved" hypothesis prevents false certainty for compact,
    # irregular, or geometrically ambiguous objects.
    ranked = sorted(scores.items(), key=lambda item: (-item[1], item[0]))
    candidates = []
    evidence = []
    for class_name, score in ranked:
        if score < float(cfg["minimum_score"]):
            continue
        evidence_id = "%s:%s:%s" % (geometry_id, class_name, cfg["version"])
        candidates.append({
            "class": class_name,
            "status": "candidate",
            "evidence_refs": [evidence_id],
            "confidence": round(score, 6)
        })
        evidence.append({
            "evidence_id": evidence_id,
            "evidence_type": "rule_evaluation",
            "source_ref": geometry_id,
            "method": "GAI-003 geometric heuristic ranking",
            "rule_id": "GAI-SEMANTIC-SHAPE-001",
            "rule_version": str(cfg["version"]),
            "result": {
                "candidate_class": class_name,
                "ranking_score": round(score, 6),
                "score_is_probability": False,
                "major_axis_up_alignment": round(alignment, 6),
                "elongation_ratio": round(long_ratio, 6),
                "thinness_ratio": round(thin_ratio, 6),
                "pca_planarity_ratio": round(planarity, 6),
                "up_axis": up
            },
            "status": "derived",
            "reviewer": None,
            "reviewed_at": None
        })

    diagnostics = {
        "geometry_id": geometry_id,
        "rule_version": str(cfg["version"]),
        "major_axis_up_alignment": round(alignment, 6),
        "elongation_ratio": round(long_ratio, 6),
        "thinness_ratio": round(thin_ratio, 6),
        "pca_planarity_ratio": round(planarity, 6),
        "candidate_count": len(candidates),
        "interpretation": "geometric shape hypotheses only",
        "limitations": [
            "column_like and beam_like are shape labels, not verified structural roles",
            "plate_like does not distinguish wall, floor, roof, panel or decoration",
            "decorative and structural members can share the same geometry",
            "building-local up_axis must be supplied by a trusted coordinate-frame source"
        ]
    }
    return candidates, evidence, diagnostics
