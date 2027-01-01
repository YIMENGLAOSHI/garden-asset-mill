# -*- coding: utf-8 -*-
"""GAI-003 semantic candidate ranking tests."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from mill.architecture_semantics import rank_architectural_candidates


def report(extent, major, ratios):
    return {
        "principal_axes": {"directions": [major, [0., 1., 0.], [1., 0., 0.]],
                           "variance_ratios": ratios},
        "shape_descriptors": {"extent": extent}
    }


class SemanticCandidateTest(unittest.TestCase):
    def test_vertical_elongated_shape_ranks_column_like(self):
        c, e, d = rank_architectural_candidates(
            report([0.2, 0.2, 3.0], [0., 0., 1.], [0.98, 0.015, 0.005]),
            "GEO-COLUMN")
        self.assertEqual(c[0]["class"], "column_like")
        self.assertEqual(c[0]["status"], "candidate")
        self.assertFalse(e[0]["result"]["score_is_probability"])

    def test_horizontal_elongated_shape_ranks_beam_like(self):
        c, _, _ = rank_architectural_candidates(
            report([4.0, 0.2, 0.2], [1., 0., 0.], [0.98, 0.015, 0.005]),
            "GEO-BEAM")
        self.assertEqual(c[0]["class"], "beam_like")

    def test_thin_shape_ranks_plate_like(self):
        c, _, _ = rank_architectural_candidates(
            report([4.0, 2.0, 0.1], [1., 0., 0.], [0.55, 0.35, 0.10]),
            "GEO-PLATE")
        self.assertTrue(c)
        self.assertEqual(c[0]["class"], "plate_like")

    def test_compact_shape_stays_unclassified(self):
        c, e, d = rank_architectural_candidates(
            report([1.0, 0.9, 0.8], [1., 0., 0.], [0.4, 0.35, 0.25]),
            "GEO-COMPACT")
        self.assertEqual(c, [])
        self.assertEqual(e, [])
        self.assertEqual(d["candidate_count"], 0)

    def test_up_axis_must_be_explicitly_valid(self):
        with self.assertRaises(ValueError):
            rank_architectural_candidates(
                report([1., 1., 3.], [0., 0., 1.], [0.9, 0.08, 0.02]),
                "GEO-1", up_axis=(0., 0., 0.))

    def test_scores_are_deterministic(self):
        r = report([0.2, 0.2, 3.], [0., 0., 1.], [0.98, 0.015, 0.005])
        self.assertEqual(rank_architectural_candidates(r, "GEO-1"),
                         rank_architectural_candidates(r, "GEO-1"))

    def test_rule_version_is_in_evidence_identity(self):
        r = report([0.2, 0.2, 3.], [0., 0., 1.], [0.98, 0.015, 0.005])
        _, e1, _ = rank_architectural_candidates(r, "GEO-1")
        _, e2, _ = rank_architectural_candidates(r, "GEO-1", rules={"version": "0.2.0"})
        self.assertNotEqual(e1[0]["evidence_id"], e2[0]["evidence_id"])


if __name__ == "__main__":
    unittest.main()
