# -*- coding: utf-8 -*-
"""GAI-006 declarative construction-constraint checks with auditable issues.

This engine checks explicit model constraints. It does not infer loads,
structural adequacy, code compliance, or construction safety.
"""
from __future__ import annotations

import hashlib
import json


SEVERITIES = {"info", "warning", "major", "critical"}
ACTIONS = {"report_only", "request_review", "block_export"}


class ConstraintError(ValueError):
    """Invalid constraint rule or model input."""


def _issue_id(rule_id, subject_ids, evidence_refs, message):
    raw = json.dumps(
        [rule_id, sorted(subject_ids), sorted(evidence_refs), message],
        ensure_ascii=False, separators=(",", ":")
    ).encode("utf-8")
    return "ISS-" + hashlib.sha256(raw).hexdigest()[:20]


def validate_rule(rule):
    required = ("rule_id", "version", "description", "relation_type",
                "severity", "failure_action")
    missing = [key for key in required if key not in rule]
    if missing:
        raise ConstraintError("rule missing fields: %s" % ", ".join(missing))
    if not isinstance(rule["rule_id"], str) or not rule["rule_id"]:
        raise ConstraintError("rule_id must be non-empty")
    if rule["severity"] not in SEVERITIES:
        raise ConstraintError("unsupported severity")
    if rule["failure_action"] not in ACTIONS:
        raise ConstraintError("unsupported failure_action")
    if not isinstance(rule["relation_type"], str) or not rule["relation_type"]:
        raise ConstraintError("relation_type must be non-empty")
    if rule.get("min_count", 0) < 0:
        raise ConstraintError("min_count cannot be negative")
    if rule.get("max_count") is not None and rule["max_count"] < 0:
        raise ConstraintError("max_count cannot be negative")
    if rule.get("max_count") is not None and rule.get("min_count", 0) > rule["max_count"]:
        raise ConstraintError("min_count exceeds max_count")
    if rule.get("scope", "all") not in {"all", "element_class"}:
        raise ConstraintError("unsupported rule scope")
    if rule.get("scope") == "element_class" and not rule.get("element_class"):
        raise ConstraintError("element_class scope requires element_class")
    return True


def _element_classes(element):
    return {
        candidate.get("class") for candidate in element.get("class_candidates", [])
        if candidate.get("status") in {"inferred", "human_confirmed", "verified"}
    }


def _emit_issue(rule, subject_ids, evidence_refs, message, actual_count=None):
    refs = sorted(set(evidence_refs))
    return {
        "issue_id": _issue_id(rule["rule_id"], subject_ids, refs, message),
        "rule_id": rule["rule_id"],
        "rule_version": str(rule["version"]),
        "severity": rule["severity"],
        "failure_action": rule["failure_action"],
        "subject_element_ids": sorted(set(subject_ids)),
        "evidence_refs": refs,
        "message": message,
        "actual_count": actual_count,
        "status": "open",
        "resolution": None
    }


def evaluate_constraints(elements, relations, evidence_ids, rules):
    """Evaluate explicit relation-cardinality rules and return issue records.

    Rule format:
      {
        "rule_id": "ARCH-COLUMN-SUPPORT-001", "version": "1.0",
        "description": "...", "relation_type": "supported_by",
        "severity": "warning", "failure_action": "request_review",
        "min_count": 1, "max_count": null,
        "scope": "element_class", "element_class": "structural_column",
        "direction": "source"
      }

    Only confirmed/inferred classes enter element_class scope. A rule finding
    means the declared model violates a configured modelling constraint; it
    is not proof that the real building is defective.
    """
    element_map = {}
    for element in elements:
        eid = element.get("element_id")
        if not isinstance(eid, str) or not eid or eid in element_map:
            raise ConstraintError("elements require unique non-empty element_id")
        element_map[eid] = element
    evidence_set = set(evidence_ids)
    for relation in relations:
        if relation.get("source_element") not in element_map or relation.get("target_element") not in element_map:
            raise ConstraintError("relation references unknown element")
        refs = relation.get("evidence_refs")
        if not isinstance(refs, list) or not refs:
            raise ConstraintError("every relation must cite evidence")
        if any(ref not in evidence_set for ref in refs):
            raise ConstraintError("relation references unknown evidence")

    issues = []
    for rule in rules:
        validate_rule(rule)
        direction = rule.get("direction", "source")
        if direction not in {"source", "target", "either"}:
            raise ConstraintError("unsupported direction")
        scoped = []
        for eid, element in sorted(element_map.items()):
            if rule.get("scope", "all") == "element_class":
                if rule["element_class"] not in _element_classes(element):
                    continue
            scoped.append((eid, element))
        for eid, element in scoped:
            matching = []
            for relation in relations:
                if relation.get("relation_type") != rule["relation_type"]:
                    continue
                source, target = relation["source_element"], relation["target_element"]
                matched = (source == eid if direction == "source" else
                           target == eid if direction == "target" else
                           eid in {source, target})
                if matched:
                    matching.append(relation)
            count = len(matching)
            minimum = rule.get("min_count", 0)
            maximum = rule.get("max_count")
            failed = count < minimum or (maximum is not None and count > maximum)
            if not failed:
                continue
            refs = [ref for rel in matching for ref in rel.get("evidence_refs", [])]
            # Missing relation has no direct relation evidence. Attach the
            # element's candidate evidence, if available; otherwise retain an
            # empty list and clearly mark the issue as a rule/model gap.
            if not refs:
                for candidate in element.get("class_candidates", []):
                    refs.extend(candidate.get("evidence_refs", []))
            refs = sorted(set(refs))
            if any(ref not in evidence_set for ref in refs):
                raise ConstraintError("element candidate references unknown evidence")
            expected = "%d..%s" % (minimum, "unbounded" if maximum is None else maximum)
            message = ("%s: expected relation count %s, found %d" %
                       (rule["description"], expected, count))
            issues.append(_emit_issue(rule, [eid], refs, message, count))
    return sorted(issues, key=lambda item: (item["rule_id"], item["subject_element_ids"], item["issue_id"]))


def run_counterfactual(elements, relations, evidence_ids, rules, mutations):
    """Evaluate explicit remove/add relation mutations without changing inputs.

    Mutation forms:
      {"op":"remove_relation","relation_id":"..."}
      {"op":"add_relation","relation":{...}}

    Returns baseline and scenario issue IDs; this is graph sensitivity analysis,
    not a physical simulation.
    """
    baseline = evaluate_constraints(elements, relations, evidence_ids, rules)
    working = [dict(rel) for rel in relations]
    for mutation in mutations:
        op = mutation.get("op")
        if op == "remove_relation":
            rid = mutation.get("relation_id")
            before = len(working)
            working = [rel for rel in working if rel.get("relation_id") != rid]
            if len(working) == before:
                raise ConstraintError("cannot remove unknown relation %r" % rid)
        elif op == "add_relation":
            rel = mutation.get("relation")
            if not isinstance(rel, dict):
                raise ConstraintError("add_relation requires relation object")
            if any(x.get("relation_id") == rel.get("relation_id") for x in working):
                raise ConstraintError("duplicate relation_id in mutation")
            working.append(dict(rel))
        else:
            raise ConstraintError("unsupported mutation op: %r" % op)
    scenario = evaluate_constraints(elements, working, evidence_ids, rules)
    return {
        "baseline_issue_ids": [x["issue_id"] for x in baseline],
        "scenario_issue_ids": [x["issue_id"] for x in scenario],
        "new_issue_ids": sorted(set(x["issue_id"] for x in scenario) -
                                set(x["issue_id"] for x in baseline)),
        "resolved_issue_ids": sorted(set(x["issue_id"] for x in baseline) -
                                     set(x["issue_id"] for x in scenario)),
        "scenario_issues": scenario,
        "source_inputs_mutated": False,
        "interpretation": "constraint-graph counterfactual only; not structural simulation"
    }
