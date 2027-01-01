# -*- coding: utf-8 -*-
"""GAI-002 deterministic geometry facts and fail-closed tests."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from mill.architecture_geometry import analyze_triangle_mesh, build_geometry_fact


def box_mesh():
    p = [(-1., -2., 0.), (1., -2., 0.), (1., 2., 0.), (-1., 2., 0.),
         (-1., -2., 3.), (1., -2., 3.), (1., 2., 3.), (-1., 2., 3.)]
    f = [(4, 5, 6), (4, 6, 7), (0, 1, 5), (0, 5, 4),
         (1, 2, 6), (1, 6, 5), (2, 3, 7), (2, 7, 6),
         (3, 0, 4), (3, 4, 7), (3, 2, 1), (3, 1, 0)]
    return {"points": p, "triangles": f}


class GeometryFactsTest(unittest.TestCase):
    def test_box_measures_and_topology(self):
        r = analyze_triangle_mesh(box_mesh())
        self.assertEqual(r["bbox"]["min"], [-1., -2., 0.])
        self.assertEqual(r["bbox"]["max"], [1., 2., 3.])
        self.assertAlmostEqual(r["metrics"]["surface_area"], 52.0)
        self.assertAlmostEqual(r["metrics"]["volume"], 24.0)
        self.assertEqual(r["topology"]["status"], "watertight")
        self.assertEqual(r["topology"]["open_edge_count"], 0)

    def test_digest_and_pca_are_deterministic(self):
        m = box_mesh()
        self.assertEqual(analyze_triangle_mesh(m), analyze_triangle_mesh(m))

    def test_open_mesh_has_no_certified_volume(self):
        m = box_mesh()
        m["triangles"] = m["triangles"][:-2]
        r = analyze_triangle_mesh(m)
        self.assertEqual(r["topology"]["status"], "open")
        self.assertIsNone(r["metrics"]["volume"])

    def test_degenerate_face_is_reported_not_removed(self):
        m = box_mesh()
        m["triangles"] = list(m["triangles"]) + [(0, 0, 1)]
        r = analyze_triangle_mesh(m)
        self.assertEqual(r["metrics"]["face_count"], 13)
        self.assertEqual(r["topology"]["degenerate_face_count"], 1)

    def test_bad_index_fails_closed(self):
        m = box_mesh()
        m["triangles"] = [(0, 1, 99)]
        with self.assertRaises(ValueError):
            analyze_triangle_mesh(m)

    def test_non_finite_coordinate_fails_closed(self):
        m = box_mesh()
        m["points"][0] = (float("nan"), 0., 0.)
        with self.assertRaises(ValueError):
            analyze_triangle_mesh(m)

    def test_architecture_fact_preserves_identity(self):
        fact, report = build_geometry_fact(
            box_mesh(), "GEO-BOX", "SRC-001", "/Frame/Beam", "m", "building-local:+Z-up")
        self.assertEqual(fact["geometry_id"], "GEO-BOX")
        self.assertEqual(fact["source_asset_id"], "SRC-001")
        self.assertEqual(fact["topology_status"], "watertight")
        self.assertEqual(fact["geometry_sha256"], report["geometry_sha256"])

    def test_unknown_unit_is_explicitly_allowed_but_not_guessed(self):
        fact, _ = build_geometry_fact(
            box_mesh(), "GEO-BOX", "SRC-001", "/Frame/Beam", "unknown", "frame-1")
        self.assertEqual(fact["unit"], "unknown")
        with self.assertRaises(ValueError):
            build_geometry_fact(box_mesh(), "GEO-BOX", "SRC-001", "/Frame/Beam",
                                "yard-ish", "frame-1")


if __name__ == "__main__":
    unittest.main()
