# -*- coding: utf-8 -*-
"""实体复刻判据的可反证性。

判据若不会失败，就等于没有判据。这里锁三件事：
  * 0.8mm 薄板必须被判不过（壁厚不足）；
  * 超出机台行程的件必须被判不过；
  * 25mm 实心块必须被判过，且壁厚测得接近真值。
"""
import json
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)


def _deps():
    try:
        import numpy  # noqa: F401
        import trimesh  # noqa: F401
        from mill import fabricate  # noqa: F401
    except Exception:
        return False
    # 射线壁厚度量需要 rtree 建索引；CI runner 若不装 rtree，
    # 这里必须显式 skip（ci_check_noskip 会把它算作依赖缺失并报错），
    # 所以 workflow 的 drawings job 里已把 rtree 列入安装清单。
    return fabricate.ray_available()


@unittest.skipUnless(_deps(), "绘图/几何依赖未安装（主路径零依赖）")
class TestFabricate(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import trimesh
        from mill import fabricate
        cls.trimesh = trimesh
        cls.fab = fabricate
        pf = json.load(open(os.path.join(ROOT, "chains", "machine_profiles.json"),
                            encoding="utf-8"))
        cls.prof = pf["profiles"][0]

    def mesh(self, tm):
        return {"points": [tuple(map(float, v)) for v in tm.vertices],
                "triangles": [tuple(map(int, f)) for f in tm.faces]}

    def test_solid_block_passes_and_wall_accurate(self):
        tm = self.trimesh.creation.box(extents=[60.0, 40.0, 25.0])
        r = self.fab.assess(self.mesh(tm), self.prof, [60.0, 40.0, 25.0])
        self.assertTrue(r["pass"], r["fail_reasons"])
        self.assertAlmostEqual(r["min_wall_mm"], 25.0, delta=3.0)

    def test_thin_plate_must_fail(self):
        tm = self.trimesh.creation.box(extents=[60.0, 40.0, 0.8])
        r = self.fab.assess(self.mesh(tm), self.prof, [60.0, 40.0, 0.8])
        self.assertFalse(r["pass"])
        self.assertIn("wall_ok", r["fail_reasons"])
        self.assertLess(r["min_wall_mm"], self.prof["limits"]["min_wall_mm"])

    def test_over_travel_must_fail(self):
        tm = self.trimesh.creation.box(extents=[60.0, 40.0, 25.0])
        r = self.fab.assess(self.mesh(tm), self.prof, [900.0, 40.0, 25.0])
        self.assertFalse(r["pass"])
        self.assertIn("travel_ok", r["fail_reasons"])

    def test_unmeasurable_is_not_pass(self):
        # 空网格不得被当成"通过"
        r = self.fab.assess({"points": [], "triangles": []}, self.prof, [1, 1, 1])
        self.assertFalse(r["pass"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
