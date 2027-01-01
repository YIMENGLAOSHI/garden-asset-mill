# GAI-006 — Declarative Construction Constraint Solver

## Purpose

Evaluate explicit, versioned modelling constraints against ArchitectureIR-like elements, relations and evidence. Return deterministic, reviewable issue records. The solver does not automatically repair geometry or relations.

## Rule model

Each rule declares:
- stable `rule_id` and `version`;
- relation type and direction;
- scope (`all` or a confirmed element class);
- minimum and optional maximum relation cardinality;
- severity and failure action.

Only element classes with candidate status `inferred`, `human_confirmed` or `verified` enter class-scoped rules. Unconfirmed semantic candidates are not silently promoted.

## Findings

Every issue includes its rule/version, severity, requested action, affected element IDs, evidence references where available, actual relation count, open status and a deterministic issue ID. If no direct relation exists, the solver uses candidate evidence as context where available; a missing evidence list is not fabricated.

## Counterfactual graph checks

The first counterfactual interface supports removing or adding an explicit relation, evaluates baseline and mutated graphs, and reports new/resolved issue IDs. Inputs are not mutated. This is graph constraint sensitivity analysis, not a physical simulation.

## Safety boundaries

- Example rules are modelling completeness prompts, not building-code requirements.
- A missing graph edge means the model lacks a represented relation; it does not prove the real building lacks that relation.
- A present `supported_by` edge is not a load calculation or proof of structural adequacy.
- No automatic geometry repair, material inference, load path calculation, code compliance, or construction safety approval is performed.
- Issues request review; they do not assert a building defect.

## Tests

Rule validation, confirmed-class scoping, required relation satisfaction, missing relation issue, evidence validation, deterministic issue identity, non-mutation, and counterfactual edge removal.
