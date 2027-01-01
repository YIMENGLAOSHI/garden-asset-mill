# GAI-013 — Dimension provenance and approval gate v0.1

## Purpose
Separate a geometric measurement from an approved architectural or fabrication dimension.

## Contract
- A dimension references two explicit source mesh vertex indices and stores their coordinates and the canonical source mesh SHA-256.
- Supported measurements: Euclidean length and absolute X/Y/Z coordinate difference.
- Units must be explicitly declared (m, mm, cm, ft, in); no automatic unit conversion is performed.
- Pending/rejected dimensions remain reference measurements and cannot be marked renderable as formal dimensions.
- `human_confirmed` and `verified` require a reviewer identity and are the only approvals eligible for formal-dimension rendering.
- Validation blocks changed source geometry, stale endpoint coordinates, invalid references, duplicate IDs and approval/renderability inconsistencies.

## Non-claims
A measured vertex-to-vertex distance is not automatically a design dimension, nominal size, tolerance, fabrication instruction or code-compliant dimension. This module does not infer datum selection, witness-line placement, dimension chains or paper scale.
