# GAI-012 — Orthographic drawing projection engine v0.1

## Scope
Produces deterministic front (X-Z), side (Y-Z) and plan (X-Y) orthographic mesh projections, a default z=0 section trace, SVG and DXF linework, and a SHA-256 drawing manifest.

## Geometry contract
- All source coordinates remain in the explicitly declared source unit.
- DXF HEADER $INSUNITS is set for m/mm/cm/ft/in.
- Projection lines derive from boundary/silhouette edges; optional feature edges can be included by the low-level API.
- Section output is a set of face-associated segments; it does not pretend to stitch them into closed loops.
- Every file hash and source mesh hash is recorded.

## Explicit limitations
This is geometry-derived linework, not an architectural drawing package. Hidden-line removal, sheet scaling, title blocks, dimensions, semantic labels, storey datums and construction details are not inferred. Bounding extents are not fabrication dimensions. The bundle status remains `GEOMETRY_DERIVED_NOT_CONSTRUCTION_APPROVED`.

## Next
Add view placement/hidden-line classification, verified datum inputs, dimension provenance and sheet composition as separate reviewed stages.
