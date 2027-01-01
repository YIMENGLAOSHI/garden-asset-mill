# -*- coding: utf-8 -*-
"""资产范围收口的回归测试。

为什么需要：灯笼包 GLB 有 140 个节点，作者 QA 只声明 44 个资产对象，其余是
demonstration garden scene 的地面与苔草散布。第一版按体积离群值筛，误杀了
五重塔 11.7 m 檐与鸟居 24 m 梁这类真实构件；改用作者清单归一化名匹配后才对。
剔除必须**记账**，不能静默丢件。
"""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, ROOT)


class TestScoping(unittest.TestCase):
    def setUp(self):
        try:
            import solidify_parts as sp
        except Exception as e:                       # noqa: BLE001
            raise unittest.SkipTest("依赖未安装（trimesh/numpy）：%s" % e)
        self.sp = sp

    def test_norm_strips_exporter_noise(self):
        n = self.sp._norm("Leg 01 | curved granite repaired")
        self.assertNotIn("repaired", n)
        self.assertIn("curvedgranite", n)

    def test_membership_matching(self):
        allow = {self.sp._norm("Leg 01 | curved granite")}
        self.assertTrue(self.sp.in_asset_list("Leg 01 | curved granite repaired", allow))
        self.assertFalse(self.sp.in_asset_list("Sedge tuft 28", allow))
        self.assertTrue(self.sp.in_asset_list("anything", set()))  # 无清单时不拦

    def test_empty_allowlist_does_not_exclude(self):
        # 没有作者清单时必须全量保留，宁可多画也不得凭空删件
        self.assertTrue(self.sp.in_asset_list("Garden earth", set()))


if __name__ == "__main__":
    unittest.main(verbosity=2)
