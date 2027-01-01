# ArchitectureIR v0.1

## Purpose

ArchitectureIR is the evidence-preserving intermediate representation between source 3D assets and downstream BIM/engineering adapters. It separates:

1. **Geometry facts** — measurements and topology observed or deterministically derived from source geometry.
2. **Architectural interpretations** — candidate element classes and storey assignments.
3. **Relations** — geometric relations and construction hypotheses, each with explicit evidence.
4. **Evidence** — source, method, rule version, result and review status.

It is not a structural analysis model, a code-compliance certificate, or a manufacturing release.

## Non-negotiable invariants

- Source assets and geometry facts have stable, unique identities.
- Geometry facts retain the source asset and source node path.
- Units and coordinate frames are explicit; `unknown` is allowed only as an explicit state and must block engineering use.
- Geometry hashes are content-derived. Wall-clock timestamps are not part of identity digests.
- Element geometry references, relation endpoints and evidence references must resolve.
- A class candidate is not a confirmed element classification.
- A geometric `touches` relation is not a construction `supported_by` relation.
- Confidence is ranking metadata, not an approval state.
- No record in this schema implies structural adequacy or manufacturing readiness.

## Files

- `schemas/architecture_ir.v0.1.schema.json`: JSON Schema Draft 2020-12.
- `mill/architecture_ir.py`: dependency-free core invariant and reference validator.
- `tests/test_architecture_ir.py`: positive and negative-injection tests.

## Minimal usage

```python
from mill.architecture_ir import assert_valid_architecture_ir, example_document

document = example_document()
assert_valid_architecture_ir(document)
```

For full JSON Schema validation, install the repository's optional `jsonschema` dependency and validate against the schema file. The Python validator intentionally checks cross-record references and core invariants without making that dependency mandatory.

## v0.1 scope exclusions

- No automatic structural-function confirmation.
- No automatic support or connection inference from contact alone.
- No automatic geometry splitting or destructive repair.
- No IFC export mapping.
- No manufacturing or construction approval.

Those capabilities require their own versioned rules, evidence and acceptance tests.
