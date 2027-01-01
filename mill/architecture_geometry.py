# -*- coding: utf-8 -*-
"""GAI-002 deterministic geometry fact extraction.

This module consumes an already-normalized triangle mesh. It does not repair,
split, classify or reinterpret the mesh. Every output is a measurement or a
deterministic descriptor, never a structural-function assertion.
"""
from __future__ import annotations

import hashlib
import json
import math
from collections import Counter


def _finite_vec3(p):
    return (isinstance(p, (list, tuple)) and len(p) == 3
            and all(isinstance(x, (int, float)) and math.isfinite(x) for x in p))


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1],
            a[2] * b[0] - a[0] * b[2],
            a[0] * b[1] - a[1] * b[0])


def _dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def _sub(a, b):
    return tuple(x - y for x, y in zip(a, b))


def _norm(a):
    return math.sqrt(_dot(a, a))


def _jacobi_eigen_symmetric(matrix, sweeps=32):
    """Deterministic Jacobi eigensolver for a real symmetric 3x3 matrix."""
    a = [list(row) for row in matrix]
    v = [[1.0 if i == j else 0.0 for j in range(3)] for i in range(3)]
    for _ in range(sweeps):
        p, q = max(((0, 1), (0, 2), (1, 2)), key=lambda ij: abs(a[ij[0]][ij[1]]))
        if abs(a[p][q]) <= 1e-15 * max(1.0, abs(a[0][0]), abs(a[1][1]), abs(a[2][2])):
            break
        tau = (a[q][q] - a[p][p]) / (2.0 * a[p][q])
        t = (1.0 if tau >= 0 else -1.0) / (abs(tau) + math.sqrt(1.0 + tau * tau))
        c = 1.0 / math.sqrt(1.0 + t * t)
        s = t * c
        app, aqq, apq = a[p][p], a[q][q], a[p][q]
        a[p][p] = app - t * apq
        a[q][q] = aqq + t * apq
        a[p][q] = a[q][p] = 0.0
        for k in range(3):
            if k not in (p, q):
                akp, akq = a[k][p], a[k][q]
                a[k][p] = a[p][k] = c * akp - s * akq
                a[k][q] = a[q][k] = s * akp + c * akq
            vkp, vkq = v[k][p], v[k][q]
            v[k][p] = c * vkp - s * vkq
            v[k][q] = s * vkp + c * vkq
    pairs = []
    for j in range(3):
        axis = [v[i][j] for i in range(3)]
        # Canonical sign: first materially nonzero component is positive.
        for x in axis:
            if abs(x) > 1e-12:
                if x < 0:
                    axis = [-z for z in axis]
                break
        pairs.append((max(0.0, a[j][j]), axis))
    pairs.sort(key=lambda item: item[0], reverse=True)
    return [x[0] for x in pairs], [x[1] for x in pairs]


def _mesh_digest(points, triangles):
    payload = {"points": [[float(x) for x in p] for p in points],
               "triangles": [[int(x) for x in f] for f in triangles]}
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def analyze_triangle_mesh(mesh):
    """Return deterministic geometry descriptors and a diagnostic report.

    Raises ValueError for malformed/non-finite coordinates or invalid indices.
    Degenerate faces are counted and excluded from area/normal calculations;
    they are not silently removed from the input mesh.
    """
    points = mesh.get("points")
    triangles = mesh.get("triangles")
    if not isinstance(points, list) or not points or not all(_finite_vec3(p) for p in points):
        raise ValueError("points must be a non-empty list of finite 3D coordinates")
    if not isinstance(triangles, list) or not triangles:
        raise ValueError("triangles must be a non-empty list")
    n = len(points)
    valid_faces = []
    degenerate = 0
    edge_counts = Counter()
    area = 0.0
    signed_volume = 0.0
    for fi, face in enumerate(triangles):
        if not isinstance(face, (list, tuple)) or len(face) != 3:
            raise ValueError("triangle %d: expected three indices" % fi)
        if any(not isinstance(i, int) or i < 0 or i >= n for i in face):
            raise ValueError("triangle %d: index out of range" % fi)
        a, b, c = (points[i] for i in face)
        ab, ac = _sub(b, a), _sub(c, a)
        cross = _cross(ab, ac)
        twice_area = _norm(cross)
        if twice_area <= 1e-15:
            degenerate += 1
        else:
            area += 0.5 * twice_area
            valid_faces.append(face)
        signed_volume += _dot(a, _cross(b, c)) / 6.0
        for u, v in ((face[0], face[1]), (face[1], face[2]), (face[2], face[0])):
            edge_counts[tuple(sorted((u, v)))] += 1

    lo = [min(p[k] for p in points) for k in range(3)]
    hi = [max(p[k] for p in points) for k in range(3)]
    ext = [hi[k] - lo[k] for k in range(3)]
    diagonal = _norm(ext)
    centroid = [sum(p[k] for p in points) / n for k in range(3)]
    cov = [[sum((p[i] - centroid[i]) * (p[j] - centroid[j]) for p in points) / n
            for j in range(3)] for i in range(3)]
    eigenvalues, axes = _jacobi_eigen_symmetric(cov)
    ratios = ([eigenvalues[i] / sum(eigenvalues) for i in range(3)]
              if sum(eigenvalues) > 1e-30 else [0.0, 0.0, 0.0])
    edge_hist = Counter(edge_counts.values())
    watertight = bool(edge_counts) and all(v == 2 for v in edge_counts.values())
    nonmanifold = sum(1 for v in edge_counts.values() if v > 2)
    open_edges = sum(1 for v in edge_counts.values() if v == 1)
    return {
        "geometry_sha256": _mesh_digest(points, triangles),
        "bbox": {"min": lo, "max": hi},
        "metrics": {
            "vertex_count": n, "face_count": len(triangles),
            "surface_area": area,
            "volume": abs(signed_volume) if watertight and nonmanifold == 0 else None
        },
        "principal_axes": {
            "centroid": centroid, "eigenvalues": eigenvalues,
            "directions": axes, "variance_ratios": ratios
        },
        "shape_descriptors": {
            "extent": ext, "bbox_diagonal": diagonal,
            "extent_sorted_desc": sorted(ext, reverse=True),
            "elongation_ratio": (math.sqrt(eigenvalues[0] / eigenvalues[1])
                                 if eigenvalues[1] > 1e-30 else None),
            "planarity_ratio": (eigenvalues[2] / eigenvalues[0]
                                if eigenvalues[0] > 1e-30 else None)
        },
        "topology": {
            "status": ("watertight" if watertight and nonmanifold == 0
                       else "nonmanifold" if nonmanifold else "open"),
            "unique_edge_count": len(edge_counts), "open_edge_count": open_edges,
            "nonmanifold_edge_count": nonmanifold,
            "degenerate_face_count": degenerate,
            "edge_incidence_histogram": {str(k): edge_hist[k] for k in sorted(edge_hist)}
        },
        "signed_volume": signed_volume,
        "limitations": [
            "PCA axes are geometric principal directions, not architectural orientation.",
            "Watertightness does not establish that the mesh is one real building component.",
            "Contact, support, material, structural role and manufacturing readiness are not inferred."
        ]
    }


def build_geometry_fact(mesh, geometry_id, source_asset_id, source_node_path,
                        unit, coordinate_frame):
    """Build the ArchitectureIR geometry_facts record from measured mesh data."""
    if unit not in ("m", "mm", "cm", "ft", "in", "unknown"):
        raise ValueError("unsupported unit: %r" % unit)
    if not isinstance(coordinate_frame, str) or not coordinate_frame:
        raise ValueError("coordinate_frame must be explicit")
    report = analyze_triangle_mesh(mesh)
    return {
        "geometry_id": geometry_id,
        "source_asset_id": source_asset_id,
        "source_node_path": source_node_path,
        "geometry_sha256": report["geometry_sha256"],
        "unit": unit,
        "coordinate_frame": coordinate_frame,
        "bbox": report["bbox"],
        "metrics": report["metrics"],
        "topology_status": report["topology"]["status"],
        "feature_refs": []
    }, report
