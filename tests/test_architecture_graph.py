# -*- coding: utf-8 -*-
"""GAI-005 assembly and construction relation graph tests."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from mill.architecture_graph import (
    ArchitectureGraphError, graph_summary, make_relation,
    topological_order, validate_architecture_graph
)


class ArchitectureGraphTest(unittest.TestCase):
    def setUp(self):
        self.elements = [{"element_id": x} for x in ("COLUMN", "BEAM", "ROOF")]
        self.evidence = ["EV-GEOM", "EV-DOC", "EV-REVIEW"]

    def test_make_geometric_contact_relation(self):
        rel = make_relation("BEAM", "COLUMN", "touches", ["EV-GEOM"])
        self.assertEqual(rel["status"], "derived")
        self.assertEqual(rel["review_state"], "pending")
        self.assertEqual(validate_architecture_graph(self.elements, [rel], self.evidence), [])

    def test_contact_does_not_become_support(self):
        rel = make_relation("BEAM", "COLUMN", "touches", ["EV-GEOM"])
        self.assertNotEqual(rel["relation_type"], "supported_by")
        with self.assertRaises(ArchitectureGraphError):
            make_relation("BEAM", "COLUMN", "supported_by", ["EV-GEOM"], status="derived")

    def test_structural_relation_requires_inferred_or_reviewed_status(self):
        with self.assertRaises(ArchitectureGraphError):
            make_relation("BEAM", "COLUMN", "rests_on", ["EV-GEOM"], status="observed")
        rel = make_relation("BEAM", "COLUMN", "rests_on", ["EV-DOC"],
                            status="inferred", review_state="pending")
        self.assertEqual(rel["relation_type"], "rests_on")

    def test_evidence_is_mandatory_and_resolved(self):
        with self.assertRaises(ArchitectureGraphError):
            make_relation("BEAM", "COLUMN", "touches", [])
        rel = make_relation("BEAM", "COLUMN", "touches", ["EV-MISSING"])
        self.assertTrue(any("unresolved evidence" in x
                            for x in validate_architecture_graph(self.elements, [rel], self.evidence)))

    def test_part_of_cycle_rejected(self):
        a = make_relation("COLUMN", "BEAM", "part_of", ["EV-DOC"])
        b = make_relation("BEAM", "COLUMN", "part_of", ["EV-DOC"])
        self.assertTrue(any("part_of graph" in x
                            for x in validate_architecture_graph(self.elements, [a, b], self.evidence)))

    def test_install_order_cycle_rejected(self):
        a = make_relation("COLUMN", "BEAM", "installed_before", ["EV-DOC"])
        b = make_relation("BEAM", "COLUMN", "installed_before", ["EV-DOC"])
        self.assertTrue(any("installed_before graph" in x
                            for x in validate_architecture_graph(self.elements, [a, b], self.evidence)))

    def test_topological_order_is_deterministic(self):
        self.assertEqual(topological_order(["C", "B", "A"], [("A", "C"), ("B", "C")]),
                         ["A", "B", "C"])

    def test_parallel_tasks_are_not_overconstrained(self):
        order = topological_order(["A", "B", "C"], [("A", "C")])
        self.assertEqual(order[-1], "C")
        self.assertIn("B", order[:2])

    def test_graph_summary(self):
        rel = make_relation("COLUMN", "BEAM", "installed_before", ["EV-DOC"])
        summary = graph_summary(self.elements, [rel], self.evidence)
        self.assertEqual(summary["node_count"], 3)
        self.assertEqual(summary["relation_count"], 1)
        self.assertEqual(summary["construction_order"][-1], "BEAM")

    def test_self_relation_rejected(self):
        with self.assertRaises(ArchitectureGraphError):
            make_relation("COLUMN", "COLUMN", "touches", ["EV-GEOM"])


if __name__ == "__main__":
    unittest.main()
