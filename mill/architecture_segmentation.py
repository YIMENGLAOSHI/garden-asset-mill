# -*- coding: utf-8 -*-
"""GAI-004 audited, non-destructive triangle-mesh segmentation."""
from __future__ import annotations

import hashlib
import json
from collections import defaultdict, deque

from mill.architecture_geometry import analyze_triangle_mesh


class SegmentationError(ValueError):
    """Invalid or unsafe segmentation request."""


def _canonical_id(source_geometry_id, method, face_indices):
    payload = json.dumps(
        [source_geometry_id, method, sorted(face_indices)],
        separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()[:16]


def connected_face_groups(mesh):
    """Find face components connected through shared undirected mesh edges.

    Faces touching only at a single vertex remain separate components.
    Non-manifold edges connect all incident faces; this is reported by the
    caller's audit and is not interpreted as a physical joint.
    """
    triangles = mesh.get("triangles")
    if not isinstance(triangles, list) or not triangles:
        raise SegmentationError("mesh must contain a non-empty triangles list")
    edge_faces = defaultdict(list)
    for fi, face in enumerate(triangles):
        if not isinstance(face, (list, tuple)) or len(face) != 3:
            raise SegmentationError("face %d is not a triangle" % fi)
        for u, v in ((face[0], face[1]), (face[1], face[2]), (face[2], face[0])):
            edge_faces[tuple(sorted((u, v)))].append(fi)
    neighbours = [set() for _ in triangles]
    for incident in edge_faces.values():
        for fi in incident:
            neighbours[fi].update(other for other in incident if other != fi)
    seen = set()
    groups = []
    for start in range(len(triangles)):
        if start in seen:
            continue
        queue = deque([start])
        seen.add(start)
        group = []
        while queue:
            current = queue.popleft()
            group.append(current)
            for nxt in sorted(neighbours[current]):
                if nxt not in seen:
                    seen.add(nxt)
                    queue.append(nxt)
        groups.append(sorted(group))
    return sorted(groups, key=lambda g: g[0])


def _extract_submesh(mesh, face_indices):
    source_faces = mesh["triangles"]
    used_vertices = sorted({v for fi in face_indices for v in source_faces[fi]})
    remap = {old: new for new, old in enumerate(used_vertices)}
    points = [list(mesh["points"][i]) for i in used_vertices]
    triangles = [[remap[v] for v in source_faces[fi]] for fi in face_indices]
    return {
        "points": points,
        "triangles": triangles,
        "source_vertex_indices": used_vertices,
        "source_face_indices": list(face_indices)
    }


def segment_triangle_mesh(mesh, source_geometry_id, method="connected_components",
                          face_groups=None, require_complete=True):
    """Split mesh into child mesh payloads and a full conservation/lineage audit.

    Methods:
      - connected_components: shared-edge connected components.
      - explicit_face_groups: caller-supplied disjoint face-index groups.

    No source mesh mutation occurs. Unassigned faces are either rejected
    (require_complete=True) or retained in the audit as unassigned.
    """
    # Validate the complete source before deriving any children.
    source_report = analyze_triangle_mesh(mesh)
    face_count = len(mesh["triangles"])
    if method == "connected_components":
        groups = connected_face_groups(mesh)
    elif method == "explicit_face_groups":
        if not isinstance(face_groups, list) or not face_groups:
            raise SegmentationError("explicit_face_groups requires non-empty face_groups")
        groups = []
        for gi, group in enumerate(face_groups):
            if not isinstance(group, (list, tuple)) or not group:
                raise SegmentationError("face group %d must be non-empty" % gi)
            normalized = sorted(group)
            if any(not isinstance(i, int) or i < 0 or i >= face_count for i in normalized):
                raise SegmentationError("face group %d contains invalid face index" % gi)
            if len(set(normalized)) != len(normalized):
                raise SegmentationError("face group %d contains duplicate face index" % gi)
            groups.append(normalized)
        groups.sort(key=lambda g: g[0])
    else:
        raise SegmentationError("unsupported segmentation method: %s" % method)

    owners = {}
    for gi, group in enumerate(groups):
        for fi in group:
            if fi in owners:
                raise SegmentationError("face %d assigned to multiple groups" % fi)
            owners[fi] = gi
    unassigned = sorted(set(range(face_count)) - set(owners))
    if require_complete and unassigned:
        raise SegmentationError("segmentation leaves %d faces unassigned" % len(unassigned))

    children = []
    child_area = 0.0
    child_degenerate = 0
    lineage = []
    for group in groups:
        submesh = _extract_submesh(mesh, group)
        report = analyze_triangle_mesh({
            "points": submesh["points"], "triangles": submesh["triangles"]
        })
        child_id = "SEG-" + _canonical_id(source_geometry_id, method, group)
        child = {
            "geometry_id": child_id,
            "mesh": {"points": submesh["points"], "triangles": submesh["triangles"]},
            "source_face_indices": submesh["source_face_indices"],
            "source_vertex_indices": submesh["source_vertex_indices"],
            "geometry_sha256": report["geometry_sha256"],
            "metrics": report["metrics"],
            "topology": report["topology"]
        }
        children.append(child)
        child_area += report["metrics"]["surface_area"]
        child_degenerate += report["topology"]["degenerate_face_count"]
        lineage.append({
            "child_geometry_id": child_id,
            "parent_geometry_id": source_geometry_id,
            "method": method,
            "source_face_indices": list(group),
            "source_vertex_indices": list(submesh["source_vertex_indices"]),
            "geometry_sha256": report["geometry_sha256"]
        })

    source_area = source_report["metrics"]["surface_area"]
    area_delta = child_area - source_area
    tolerance = max(1e-10, abs(source_area) * 1e-9)
    assigned_count = sum(len(g) for g in groups)
    audit = {
        "source_geometry_id": source_geometry_id,
        "method": method,
        "source_face_count": face_count,
        "assigned_face_count": assigned_count,
        "unassigned_face_indices": unassigned,
        "overlap_count": 0,
        "child_count": len(children),
        "source_surface_area": source_area,
        "children_surface_area_sum": child_area,
        "surface_area_delta": area_delta,
        "surface_area_within_tolerance": abs(area_delta) <= tolerance,
        "source_degenerate_face_count": source_report["topology"]["degenerate_face_count"],
        "children_degenerate_face_count_sum": child_degenerate,
        "source_topology_status": source_report["topology"]["status"],
        "volume_conservation": {
            "status": "not_evaluated",
            "reason": "surface partitions may be open; signed/absolute shell volumes are not generally additive"
        },
        "lineage_complete": not unassigned and assigned_count == face_count,
        "limitations": [
            "A connected component is a geometric partition, not a verified building element.",
            "Shared-edge connectivity can merge touching but distinct parts.",
            "Vertex-only contact does not connect components in this algorithm.",
            "Surface-area accounting does not establish solid-volume conservation or physical validity.",
            "Explicit groups are caller-defined and require independent semantic review."
        ]
    }
    return {"children": children, "lineage": lineage, "audit": audit}
