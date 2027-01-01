# GAI-014 — Drafting primitives v0.1

## Scope
Introduces explicit drafting primitives: centre lines, section hatching clipped to a supplied closed 2D polygon, and source-linked callouts.

## Contracts
- Centre lines require explicit endpoints, source references, unit and review state.
- Section hatching requires a closed, non-zero-area, non-self-intersecting polygon; hatch segments are clipped to that polygon.
- Callouts require a target point, text and source references.
- Formal status requires human_confirmed or verified plus reviewer identity. Pending content remains reference-only.
- Primitive references can be checked against a caller-supplied set of known source IDs.

## Deliberate non-claims
No automatic identification of axes, material, structural cut regions, hidden edges, openings, centre of gravity or construction details. Hidden-line classification requires depth/occlusion analysis and is not faked by line-style assignment. A hatch denotes only the supplied region, not its material.
