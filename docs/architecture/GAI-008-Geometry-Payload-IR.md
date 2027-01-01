# GAI-008 — Geometry Payload IR v0.1

## Purpose
ArchitectureIR v0.1 stores geometry facts and hashes, not the full vertex/face payload. IFC cannot reconstruct arbitrary source geometry from a bounding box or digest. This module stores geometry separately and provides content-addressed references.

## Contract
The first representation is a triangle mesh: source asset and node path, explicit unit and coordinate frame, affine 4x4 transform, vertex coordinates, triangle indices, counts and SHA-256 over canonical source mesh content.

No quantization, welding, repair, triangulation, normal regeneration or unit conversion is performed. Any changed vertex or face index changes the digest.

## Identity and validation
payload_id is a caller-supplied stable reference. content_sha256 identifies canonical mesh content. The validator checks finite coordinates, triangle arity, index range and uniqueness, affine transform, unit, counts and digest. It does not certify manifoldness, watertightness or physical correctness.

## Integration boundary
This PR deliberately does not change ArchitectureIR 0.1 or the OpenBIM adapter. A versioned ArchitectureIR revision must add optional geometry_payload_refs, after which the OpenBIM bridge can retrieve payloads and convert supported geometry. GAI-007 export blockers therefore remain valid.

## Tests
Digest determinism, tamper detection, invalid indices, non-finite coordinates, transform validation, fact-reference matching, mismatch reporting, deduplication, duplicate ID rejection and no implicit unit conversion.
