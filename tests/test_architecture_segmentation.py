# -*- coding: utf-8 -*-
"""GAI-004 audited segmentation tests."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from mill.architecture_segmentation import (
    SegmentationError, connected_face_groups, segment_triangle_mesh
)


def cube(offset=0.0):
    p = [
        [offset+0,0,0], [offset+1,0,0], [offset+1,1,0], [offset+0,1,0],
        [offset+0,0,1], [offset+1,0,1], [offset+1,1,1], [offset+0,1,1]
    ]
    f = [
        [0,2,1],[0,3,2],[4,5,6],[4,6,7],
        [0,1,5],[0,5,4],[1,2,6],[1,6,5],
        [2,3,7],[2,7,6],[3,0,4],[3,4,7]
    ]
    return {"points": p, "triangles": f}


def two_cubes():
    a, b = cube(0), cube(3)
    points = a["points"] + b["points"]
    triangles = a["triangles"] + [[i+8 for i in f] for f in b["triangles"]]
    return {"points": points, "triangles": triangles}


class AuditedSegmentationTest(unittest.TestCase):
    def test_connected_components_split_disjoint_solids(self):
        result = segment_triangle_mesh(two_cubes(), "GEO-PAIR")
        self.assertEqual(len(result["children"]), 2)
        self.assertTrue(result["audit"]["lineage_complete"])
        self.assertTrue(result["audit"]["surface_area_within_tolerance"])
        self.assertEqual(result["audit"]["volume_conservation"]["status"], "not_evaluated")

    def test_single_cube_remains_one_component(self):
        self.assertEqual(len(connected_face_groups(cube())), 1)
        result = segment_triangle_mesh(cube(), "GEO-CUBE")
        self.assertEqual(result["audit"]["child_count"], 1)

    def test_explicit_groups_require_complete_coverage_by_default(self):
        with self.assertRaises(SegmentationError):
            segment_triangle_mesh(cube(), "GEO-CUBE", method="explicit_face_groups",
                                  face_groups=[[0, 1]])

    def test_partial_assignment_is_audited_when_allowed(self):
        result = segment_triangle_mesh(cube(), "GEO-CUBE",
            method="explicit_face_groups", face_groups=[[0, 1]],
            require_complete=False)
        self.assertEqual(len(result["audit"]["unassigned_face_indices"]), 10)
        self.assertFalse(result["audit"]["lineage_complete"])

    def test_overlapping_groups_rejected(self):
        with self.assertRaises(SegmentationError):
            segment_triangle_mesh(cube(), "GEO-CUBE",
                method="explicit_face_groups", face_groups=[[0, 1], [1, 2]])

    def test_duplicate_face_index_rejected(self):
        with self.assertRaises(SegmentationError):
            segment_triangle_mesh(cube(), "GEO-CUBE",
                method="explicit_face_groups", face_groups=[[0, 0]])

    def test_source_mesh_is_not_mutated(self):
        mesh = cube()
        before = repr(mesh)
        segment_triangle_mesh(mesh, "GEO-CUBE")
        self.assertEqual(repr(mesh), before)

    def test_deterministic_child_identity(self):
        mesh = two_cubes()
        a = segment_triangle_mesh(mesh, "GEO-PAIR")
        b = segment_triangle_mesh(mesh, "GEO-PAIR")
        self.assertEqual([x["geometry_id"] for x in a["children"]],
                         [x["geometry_id"] for x in b["children"]])

    def test_vertex_only_contact_is_not_edge_connectivity(self):
        # Two triangles sharing only one vertex form two edge-connected groups.
        mesh = {"points": [[0,0,0],[1,0,0],[0,1,0],[-1,0,0],[0,-1,0]],
                "triangles": [[0,1,2],[0,3,4]]}
        self.assertEqual(len(connected_face_groups(mesh)), 2)


if __name__ == "__main__":
    unittest.main()
