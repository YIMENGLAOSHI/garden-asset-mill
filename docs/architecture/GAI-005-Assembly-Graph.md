# GAI-005 — Evidence-aware Assembly and Construction Graph

## Purpose

Represent architectural elements as nodes and explicit, evidence-backed relations as edges. Keep geometric observations separate from construction and structural interpretations.

## Relation families

- Geometry/spatial: `adjacent_to`, `touches`, `intersects`, `above`, `below`, `contains`, `inside`, `coincident`, `aligned_with`.
- Assembly: `part_of`, `connected_to`, `fastened_to`.
- Structural/construction hypotheses: `support_candidate`, `supported_by`, `rests_on`, `braces`.
- Process/access: `installed_before`, `accessible_from`.

Every relation requires existing evidence references. Structural/construction relations cannot be created with observation-only or derived-only status. This is a conservative gate, not a claim that documentary evidence alone proves engineering adequacy.

## Graph checks

- Element and relation identities are unique.
- Both relation endpoints must exist.
- Evidence references must resolve.
- Self-relations are rejected.
- `part_of` hierarchy must be acyclic.
- `installed_before` dependencies must be acyclic.
- A deterministic topological order is returned for the installation dependency DAG.

The construction order is one valid topological order, not a complete schedule. Parallelism, crews, equipment, temporary supports, lift plans, curing times and site constraints are outside this version.

## Critical semantic boundary

A geometric `touches` edge is not a `supported_by` edge. Contact alone cannot prove load transfer, fastening, structural continuity or construction intent. No structural analysis or code compliance is performed.

## Tests

Evidence enforcement, unresolved references, relation endpoints, structural relation gate, hierarchy cycle, installation cycle, deterministic topological ordering and parallel independent tasks.
