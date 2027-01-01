# GAI-011 — Deterministic geometric feature analysis v0.1

This module adds evidence-linked geometric descriptors above the existing GAI-002 mesh facts.

## Outputs
- First PCA principal direction and projection span (explicitly not architectural up).
- Uniform cross-section samples perpendicular to that direction.
- For each sampled plane: intersection count, projected bounds, convex-hull area upper bound and perimeter.
- Per-face unit normals, degenerate-face count, boundary edges and non-manifold edges.
- Deterministic feature IDs, source mesh digest, ruleset ID/version and review state.

## Interpretation boundaries
Cross-section convex-hull metrics are descriptors/bounds, not exact concave section measurements. Sparse sampling can miss small holes, grooves, mortises and local details. Boundary edges do not identify doors/windows. Face normals do not establish material or load path. No automatic beam/column/joint classification is performed. Every feature record remains observed + pending review.

## Next stage
Use the output as evidence for a separate semantic candidate ranker and drafting projection engine. Do not promote geometry descriptors into structural or fabrication assertions.
