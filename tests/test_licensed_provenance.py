#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""授权资产出处门禁 tests/test_licensed_provenance.py

存在理由：两册"真实模型"鸟居图册被证明不可信（一个是单张照片 AI 生成的网格，
幅高比与平安神宮大鳥居登录尺寸差 7.7%、纵深约 +78%；另一个能确认是哪座建筑但
查不到尺寸，STL 又不带单位）。二者都在未声明单位的情况下直接印了尺寸。
本测试保证"没有出处就不得称真实模型"是可执行的红灯，而不是一条口头规矩。
"""
import copy
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "chains"))

import validate_chains as vc                                            # noqa: E402


def ok_asset():
    return {"items": [{
        "title": "File:Example-torii.stl",
        "provenance": {
            "status": "real_model_ok",
            "unit_basis": "作者声明 1 单位 = 1 m，且实测竖向 16.59 m 与实建 16.0 m 差 3.7%",
            "real_anchor": "厳島神社大鳥居 実高 16.0 m",
            "proportion_check": {"mesh": 1.0, "real": 1.0, "deviation": "0%"},
        }}]}


class TestLicensedProvenance(unittest.TestCase):
    def test_repo_ledger_passes(self):
        """仓内账本必须自带完整出处，否则 CI 直接红。"""
        errs, _w = vc.check_assets(vc.load_assets())
        self.assertEqual(errs, [], "仓内授权资产出处不完整：%s" % errs[:3])

    def test_status_vocabulary_is_closed(self):
        self.assertEqual(vc.ASSET_STATUS,
                         ("real_model_ok", "appearance_only", "rejected"))

    def test_missing_provenance_fails(self):
        d = ok_asset()
        d["items"][0].pop("provenance")
        self.assertTrue(vc.check_assets(d)[0])

    def test_empty_unit_basis_fails(self):
        """STL/GLB 不自带单位，空读法就是上次翻车的根因。"""
        d = ok_asset()
        d["items"][0]["provenance"]["unit_basis"] = "  "
        self.assertTrue(vc.check_assets(d)[0])

    def test_real_model_without_anchor_fails(self):
        d = ok_asset()
        d["items"][0]["provenance"]["real_anchor"] = ""
        self.assertTrue(any("real_anchor" in e for e in vc.check_assets(d)[0]))

    def test_real_model_without_full_proportion_check_fails(self):
        d = ok_asset()
        d["items"][0]["provenance"]["proportion_check"] = {"mesh": 0.808}
        self.assertTrue(any("proportion_check" in e for e in vc.check_assets(d)[0]))

    def test_appearance_only_needs_reason(self):
        d = ok_asset()
        d["items"][0]["provenance"].update({"status": "appearance_only",
                                            "real_anchor": "",
                                            "proportion_check": None,
                                            "reason": ""})
        self.assertTrue(any("reason" in e for e in vc.check_assets(d)[0]))

    def test_appearance_only_with_reason_passes(self):
        d = ok_asset()
        d["items"][0]["provenance"].update({
            "status": "appearance_only", "real_anchor": None,
            "proportion_check": None,
            "reason": "身份可确认但真实尺寸不可验证，两种读法差 100 倍"})
        self.assertEqual(vc.check_assets(d)[0], [])

    def test_unknown_status_fails(self):
        d = ok_asset()
        d["items"][0]["provenance"]["status"] = "looks_real_enough"
        self.assertTrue(vc.check_assets(d)[0])

    def test_rejecting_an_asset_needs_no_anchor(self):
        d = ok_asset()
        d["items"][0]["provenance"].update({"status": "rejected", "real_anchor": "",
                                            "proportion_check": None})
        self.assertEqual(vc.check_assets(d)[0], [])

    def test_valid_asset_untouched(self):
        self.assertEqual(vc.check_assets(ok_asset())[0], [])

    def test_selftest_still_passes_and_catches_asset_injection(self):
        base = vc.load_assets()
        n = len(vc.AS_INJECTIONS)
        caught = 0
        for name, mut in vc.AS_INJECTIONS:
            d = copy.deepcopy(base)
            mut(d)
            if vc.check_assets(d)[0]:
                caught += 1
        self.assertEqual(caught, n, "资产出处注入用例未全部拦下")


if __name__ == "__main__":
    unittest.main(verbosity=2)
