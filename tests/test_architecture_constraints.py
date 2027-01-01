# -*- coding: utf-8 -*-
"""GAI-006 declarative construction constraint solver tests."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from mill.architecture_constraints import (
    ConstraintError, evaluate_constraints, run_counterfactual, validate_rule
)


class ConstraintSolverTest(unittest.TestCase):
    def setUp(self):
        self.elements = [
            {"element_id": "C1", "class_candidates": [
                {"class": "structural_column", "status": "human_confirmed",
                 "evidence_refs": ["EV-C1"]}]},
            {"element_id": "B1", "class_candidates": [
                {"class": "beam", "status": "candidate",
                 "evidence_refs": ["EV-B1"]}]},
            {"element_id": "R1", "class_candidates": []}
        ]
        self.evidence = ["EV-C1", "EV-B1", "EV-DOC"]
        self.relations = [{
            "relation_id": "REL-1", "source_element": "C1",
            "target_element": "B1", "relation_type": "touches",
            "status": "derived", "evidence_refs": ["EV-DOC"]
        }]
        self.rules = [{
            "rule_id": "RULE-COLUMN-SUPPORT", "version": "1.0",
            "description": "Confirmed column must have a documented support relation",
            "relation_type": "supported_by", "severity": "warning",
            "failure_action": "request_review", "min_count": 1,
            "scope": "element_class", "element_class": "structural_column",
            "direction": "source"
        }]

    def test_missing_required_relation_emits_issue(self):
        issues = evaluate_constraints(self.elements, self.relations, self.evidence, self.rules)
        self.assertEqual(len(issues), 1)
        self.assertEqual(issues[0]["subject_element_ids"], ["C1"])
        self.assertEqual(issues[0]["actual_count"], 0)
        self.assertEqual(issues[0]["status"], "open")

    def test_unconfirmed_candidate_not_in_confirmed_class_scope(self):
        rule = dict(self.rules[0], element_class="beam")
        issues = evaluate_constraints(self.elements, self.relations, self.evidence, [rule])
        self.assertEqual(issues, [])

    def test_matching_relation_satisfies_minimum(self):
        rel = dict(self.relations[0], relation_id="REL-2",
                   relation_type="supported_by", source_element="C1")
        issues = evaluate_constraints(self.elements, [rel], self.evidence, self.rules)
        self.assertEqual(issues, [])

    def test_counterfactual_removal_creates_issue(self):
        rel = dict(self.relations[0], relation_id="REL-2",
                   relation_type="supported_by", source_element="C1")
        result = run_counterfactual(self.elements, [rel], self.evidence, self.rules,
                                    [{"op": "remove_relation", "relation_id": "REL-2"}])
        self.assertEqual(len(result["new_issue_ids"]), 1)
        self.assertFalse(result["source_inputs_mutated"])

    def test_counterfactual_unknown_relation_rejected(self):
        with self.assertRaises(ConstraintError):
            run_counterfactual(self.elements, self.relations, self.evidence, self.rules,
                               [{"op": "remove_relation", "relation_id": "NOPE"}])

    def test_unknown_evidence_rejected(self):
        rel = dict(self.relations[0], evidence_refs=["MISSING"])
        with self.assertRaises(ConstraintError):
            evaluate_constraints(self.elements, [rel], self.evidence, self.rules)

    def test_rule_validation(self):
        with self.assertRaises(ConstraintError):
            validate_rule(dict(self.rules[0], severity="catastrophic"))

    def test_deterministic_issue_ids(self):
        a = evaluate_constraints(self.elements, self.relations, self.evidence, self.rules)
        b = evaluate_constraints(self.elements, self.relations, self.evidence, self.rules)
        self.assertEqual(a, b)

    def test_input_relations_not_mutated(self):
        before = repr(self.relations)
        evaluate_constraints(self.elements, self.relations, self.evidence, self.rules)
        self.assertEqual(repr(self.relations), before)


if __name__ == "__main__":
    unittest.main()
