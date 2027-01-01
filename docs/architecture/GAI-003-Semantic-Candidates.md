# GAI-003 — Explainable Semantic Candidate Ranking

## Purpose

Rank a small set of architectural shape hypotheses from GAI-002 geometry descriptors. The first rules cover column-like, beam-like and plate-like shapes. These labels describe geometry, not verified architectural or structural identity.

## Inputs

- Geometry ID.
- GAI-002 geometry report (PCA principal directions, variance ratios and extents).
- Explicit building-local up axis, supplied by a trusted coordinate-frame source.
- Versioned rule parameters.

The engine never guesses the up axis from the longest PCA direction.

## Outputs

- Candidate records compatible with ArchitectureIR `class_candidates`.
- Evidence records compatible with ArchitectureIR `evidence`.
- Diagnostics with the geometric measurements behind each score.

The numeric score is a deterministic ranking score, **not a calibrated probability**. Every candidate remains `status=candidate`; human review is a separate operation.

## Initial heuristics

- `column_like`: elongated shape with major axis aligned to the supplied up direction.
- `beam_like`: elongated shape with major axis sufficiently non-vertical.
- `plate_like`: small thickness relative to major extent and low PCA thickness ratio.

The engine deliberately does not distinguish wall/floor/roof, decorative/structural, or historic component subtypes. These distinctions need contextual and documentary evidence.

## Safety boundaries

- Same-shape decorative and structural members remain ambiguous.
- Shape-only classification cannot establish load-bearing function.
- No candidate is auto-promoted to `human_confirmed` or `verified`.
- Rule version is recorded in each evidence ID and evidence record.
- Missing or invalid up-axis input fails closed.

## Tests

Synthetic vertical post, horizontal beam, thin plate and compact unresolved object; deterministic output; invalid coordinate frame; rule-version traceability.
