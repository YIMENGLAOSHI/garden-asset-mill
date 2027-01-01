# GAI-004 — Audited Segmentation

## Purpose

Create non-destructive geometry partitions with explicit parent-child lineage and conservation diagnostics. This stage does not decide what an architectural component is.

## Supported partition methods

1. `connected_components`: triangle faces are connected through shared undirected edges. Vertex-only contact does not join components.
2. `explicit_face_groups`: caller-supplied face-index groups; overlaps and invalid indices are rejected.

By default every source face must be assigned exactly once. Partial segmentation is allowed only when explicitly requested; all unassigned face indices remain in the audit.

## Child records

Each child contains a deterministic identity derived from parent geometry ID, method and sorted source-face indices; a child mesh; source face/vertex index maps; geometry hash; measured metrics; and topology diagnostics.

The lineage records preserve the parent geometry ID and exact source indices. The source mesh is never mutated.

## Conservation and audit

- Face assignment is checked for overlap and completeness.
- Surface area is measured on the source and all children; a numerical delta and tolerance result are reported.
- Degenerate faces are counted, not silently deleted.
- Volume conservation is deliberately marked `not_evaluated`: open partitions and shell orientation make naive volume addition invalid.
- A successful surface-area audit does not establish watertightness, solid validity, physical separation or architectural identity.

## Known limitations

- Shared-edge connectivity may merge distinct parts that touch along an edge.
- Vertex-only contact is treated as disconnected.
- Explicit partitions depend on upstream segmentation decisions.
- This version does not split faces by planes, detect joints, merge separate meshes into one element, or infer semantic component boundaries.
- Geometry component != building component.

## Tests

Synthetic disconnected cubes, single connected cube, incomplete assignment, overlap rejection, duplicate index rejection, non-mutation, deterministic child IDs and vertex-only contact.
