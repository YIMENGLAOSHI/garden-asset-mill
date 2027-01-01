# -*- coding: utf-8 -*-
"""GAI-005 evidence-aware assembly and construction relation graph."""
from __future__ import annotations

import hashlib
import json
from collections import defaultdict, deque


RELATION_TYPES = {
    "part_of", "adjacent_to", "touches", "intersects", "above", "below",
    "contains", "inside", "coincident", "aligned_with", "support_candidate",
    "supported_by", "connected_to", "fastened_to", "rests_on", "braces",
    "installed_before", "accessible_from"
}
STATUS_TYPES = {"observed", "derived", "inferred", "human_confirmed", "verified"}
REVIEW_STATES = {"pending", "accepted", "rejected", "needs_more_evidence"}
STRUCTURAL_RELATIONS = {"supported_by", "rests_on", "braces", "fastened_to"}
DAG_RELATIONS = {"part_of", "installed_before"}


class ArchitectureGraphError(ValueError):
    """Invalid assembly or construction graph."""


def _stable_relation_id(source, target, relation_type, evidence_refs):
    payload = json.dumps(
        [source, target, relation_type, sorted(evidence_refs)],
        ensure_ascii=False, separators=(",", ":")
    ).encode("utf-8")
    return "REL-" + hashlib.sha256(payload).hexdigest()[:20]


def make_relation(source_element, target_element, relation_type,
                  evidence_refs, status="derived", review_state="pending",
                  relation_id=None):
    """Create an ArchitectureIR-compatible relation record.

    Evidence references are mandatory: the graph never invents evidence.
    Structural/construction relations remain hypotheses unless reviewed.
    """
    if relation_type not in RELATION_TYPES:
        raise ArchitectureGraphError("unsupported relation_type: %s" % relation_type)
    if not isinstance(source_element, str) or not source_element:
        raise ArchitectureGraphError("source_element must be non-empty")
    if not isinstance(target_element, str) or not target_element:
        raise ArchitectureGraphError("target_element must be non-empty")
    if source_element == target_element:
        raise ArchitectureGraphError("self relation is not allowed")
    if not isinstance(evidence_refs, (list, tuple)) or not evidence_refs:
        raise ArchitectureGraphError("at least one existing evidence reference is required")
    if any(not isinstance(x, str) or not x for x in evidence_refs):
        raise ArchitectureGraphError("evidence_refs must be non-empty strings")
    if status not in STATUS_TYPES:
        raise ArchitectureGraphError("unsupported relation status")
    if review_state not in REVIEW_STATES:
        raise ArchitectureGraphError("unsupported review_state")
    if relation_type in STRUCTURAL_RELATIONS and status in {"observed", "derived"}:
        # Geometric observation alone cannot assert a structural mechanism.
        raise ArchitectureGraphError(
            "structural/construction relation requires inferred or reviewed status"
        )
    rid = relation_id or _stable_relation_id(
        source_element, target_element, relation_type, list(evidence_refs))
    return {
        "relation_id": rid,
        "source_element": source_element,
        "target_element": target_element,
        "relation_type": relation_type,
        "status": status,
        "evidence_refs": sorted(set(evidence_refs)),
        "review_state": review_state
    }


def _cycle_path(edges):
    """Return one deterministic directed cycle, or None."""
    adjacency = defaultdict(list)
    nodes = set()
    for source, target in edges:
        adjacency[source].append(target)
        nodes.update((source, target))
    for node in adjacency:
        adjacency[node] = sorted(set(adjacency[node]))
    state = {}
    stack = []
    position = {}

    def visit(node):
        state[node] = 1
        position[node] = len(stack)
        stack.append(node)
        for nxt in adjacency[node]:
            if state.get(nxt, 0) == 0:
                found = visit(nxt)
                if found:
                    return found
            elif state.get(nxt) == 1:
                return stack[position[nxt]:] + [nxt]
        stack.pop()
        position.pop(node, None)
        state[node] = 2
        return None

    for node in sorted(nodes):
        if state.get(node, 0) == 0:
            found = visit(node)
            if found:
                return found
    return None


def topological_order(nodes, edges):
    """Deterministic Kahn order; raises if a directed cycle exists."""
    node_set = set(nodes)
    indegree = {node: 0 for node in node_set}
    adjacency = defaultdict(set)
    for source, target in edges:
        if source not in node_set or target not in node_set:
            raise ArchitectureGraphError("DAG edge references unknown node")
        if target not in adjacency[source]:
            adjacency[source].add(target)
            indegree[target] += 1
    ready = deque(sorted(node for node, degree in indegree.items() if degree == 0))
    ordered = []
    while ready:
        node = ready.popleft()
        ordered.append(node)
        for nxt in sorted(adjacency[node]):
            indegree[nxt] -= 1
            if indegree[nxt] == 0:
                ready.append(nxt)
        ready = deque(sorted(ready))
    if len(ordered) != len(node_set):
        raise ArchitectureGraphError("directed cycle: %r" % (_cycle_path(edges),))
    return ordered


def validate_architecture_graph(elements, relations, evidence_ids):
    """Validate relation references, evidence, hierarchy and install-order DAGs.

    Returns a deterministic list of errors. Relation semantics are not inferred
    from graph shape; this is a consistency check, not structural analysis.
    """
    errors = []
    element_ids = set()
    for element in elements:
        eid = element.get("element_id")
        if not isinstance(eid, str) or not eid:
            errors.append("element: missing element_id")
        elif eid in element_ids:
            errors.append("element: duplicate element_id %s" % eid)
        element_ids.add(eid)
    evidence_ids = set(evidence_ids)
    relation_ids = set()
    hierarchy_edges = []
    install_edges = []
    for i, rel in enumerate(relations):
        rid = rel.get("relation_id")
        if not isinstance(rid, str) or not rid:
            errors.append("relations[%d]: missing relation_id" % i)
        elif rid in relation_ids:
            errors.append("relations[%d]: duplicate relation_id %s" % (i, rid))
        relation_ids.add(rid)
        source, target = rel.get("source_element"), rel.get("target_element")
        if source not in element_ids:
            errors.append("relations[%d]: unknown source element" % i)
        if target not in element_ids:
            errors.append("relations[%d]: unknown target element" % i)
        if source == target:
            errors.append("relations[%d]: self relation" % i)
        if rel.get("relation_type") not in RELATION_TYPES:
            errors.append("relations[%d]: unsupported relation_type" % i)
        if rel.get("status") not in STATUS_TYPES:
            errors.append("relations[%d]: unsupported status" % i)
        refs = rel.get("evidence_refs")
        if not isinstance(refs, list) or not refs:
            errors.append("relations[%d]: evidence_refs must be non-empty" % i)
        else:
            for ref in refs:
                if ref not in evidence_ids:
                    errors.append("relations[%d]: unresolved evidence %r" % (i, ref))
        if rel.get("relation_type") in STRUCTURAL_RELATIONS and rel.get("status") in {"observed", "derived"}:
            errors.append("relations[%d]: structural relation cannot be observation-only" % i)
        if rel.get("relation_type") in DAG_RELATIONS and source in element_ids and target in element_ids:
            if rel.get("relation_type") == "part_of":
                hierarchy_edges.append((source, target))
            else:
                install_edges.append((source, target))
    for label, edges in (("part_of", hierarchy_edges), ("installed_before", install_edges)):
        try:
            topological_order(element_ids, edges)
        except ArchitectureGraphError as exc:
            errors.append("%s graph: %s" % (label, exc))
    return errors


def graph_summary(elements, relations, evidence_ids):
    """Return counts and a construction order when the install DAG is valid."""
    errors = validate_architecture_graph(elements, relations, evidence_ids)
    if errors:
        raise ArchitectureGraphError("; ".join(errors))
    ids = [e["element_id"] for e in elements]
    install_edges = [
        (r["source_element"], r["target_element"])
        for r in relations if r["relation_type"] == "installed_before"
    ]
    return {
        "node_count": len(ids),
        "relation_count": len(relations),
        "evidence_count": len(set(evidence_ids)),
        "relation_type_counts": {
            kind: sum(1 for r in relations if r["relation_type"] == kind)
            for kind in sorted(RELATION_TYPES)
            if any(r["relation_type"] == kind for r in relations)
        },
        "construction_order": topological_order(ids, install_edges),
        "construction_order_is_unique": False,
        "limitations": [
            "Topological order is one valid order, not a prescribed schedule.",
            "Independent tasks may be parallel; resource and temporary-support constraints are not modelled.",
            "A geometric contact relation does not prove load transfer or a structural connection.",
            "No structural adequacy, code compliance or construction safety is assessed."
        ]
    }
