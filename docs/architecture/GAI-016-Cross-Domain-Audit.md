# GAI-016 — Cross-domain identity and change-impact audit v0.1

## Objective
Audit explicit correspondence among ArchitectureIR element IDs, IFC GlobalIds, geometry hashes, drawing view dependencies and dimension provenance.

## Input contracts
- Model snapshot: elements with stable element_id and non-empty geometry_refs [{geometry_id, sha256}].
- BIM snapshot: elements with architecture_element_id, ifc_global_id and geometry_refs.
- Drawing snapshot: sheets with viewports that explicitly list source_element_ids and source_geometry_refs; dimensions explicitly identify source_element_id, source_geometry_digest and approval.
- Optional baseline: prior model snapshot for added/removed/changed geometry detection.

## Gates
- Model elements must map one-to-one to BIM records; IFC GlobalIds must be present and unique.
- BIM geometry references must match the current model geometry references.
- Each viewport's source geometry references must match the referenced current model elements.
- Approved dimensions (human_confirmed/verified) must point to the current geometry digest.
- Baseline deltas produce changed-element and affected-sheet reports; any dimension linked to a changed element is marked for review.

## Status
- CONSISTENT: no identity, geometry or dependency issues and no baseline changes.
- CHANGE_IMPACT_REVIEW_REQUIRED: no current-snapshot issues, but baseline changes were detected.
- BLOCKED: one or more missing, duplicate, stale or invalid references.

## Non-claims
The audit does not read IFC files itself or guess identity links. It does not validate structural safety, regulations, dimension correctness, fabrication tolerances or construction approval. A hash match proves data correspondence only, not engineering correctness.
