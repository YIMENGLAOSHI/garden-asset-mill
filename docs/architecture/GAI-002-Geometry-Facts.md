# GAI-002 — Deterministic Geometry Facts

## Scope

Consumes a normalized triangle mesh and emits geometry facts plus a diagnostic report. It does not mutate the source mesh and does not infer architectural component identity.

## Measurements

- Axis-aligned bounding box and extents.
- Triangle surface area and signed volume.
- Topology edge incidence: open edges, non-manifold edges and watertight candidate status.
- Degenerate face count (reported, never silently deleted).
- Vertex centroid and covariance PCA principal directions.
- Deterministic content SHA-256 for the ordered vertex/triangle payload.

## Interpretation boundaries

- PCA directions are geometric axes, not architectural front/up or beam/column labels.
- A watertight mesh can still contain multiple disconnected solids or decorative shells.
- Volume is withheld for open/non-manifold meshes.
- The edge-incidence audit is necessary but not sufficient for full topological validity; vertex manifoldness, self-intersection and shell orientation require later analyzers.
- Units and coordinate frame must be supplied explicitly. `unknown` is preserved, never guessed.
- The engine does not assert material, load path, support, connection, code compliance or manufacturing readiness.

## Determinism and identity

The geometry digest is computed from ordered coordinates and triangle indices. Reordering vertices/faces changes the digest even when the represented shape is equivalent. This is intentional for v0.1 provenance: it identifies the exact mesh payload, not a canonical geometric equivalence class.

## Tests

Synthetic cuboid fixture; closed/open topology; degenerate triangle accounting; invalid indices; non-finite coordinates; stable digest/PCA; identity-preserving ArchitectureIR fact mapping; explicit unknown-unit handling.

## Next

GAI-003 should consume these descriptors to rank semantic candidates. It must not convert PCA orientation or geometric contact into structural semantics without independent evidence.
