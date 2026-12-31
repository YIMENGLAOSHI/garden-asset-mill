# -*- coding: utf-8 -*-
"""test_gates.py — 每道门禁都要证明"能判红"。

只验通过路径的门禁等于没有门禁。这里对 G0..G5 各做正向 + 反向注入。
"""
import io
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from mill import gates, geom, mech, recon, seal          # noqa: E402

_UP = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                   "upstream", "example_reciprocating_gate.device_ir.json")
DEV = os.environ.get("DEV_IR", _UP)

GOOD_SRC = {"origin_kind": "local_asset_library", "origin_id": "x.usda",
            "license_spdx": "CC0-1.0", "allows_derivative": True,
            "allows_redistribution": True, "source_sha256": "a" * 64}


def box_mesh():
    p = [(-0.5, -0.25, 0.0), (0.5, -0.25, 0.0), (0.5, 0.25, 0.0), (-0.5, 0.25, 0.0),
         (-0.5, -0.25, 0.044), (0.5, -0.25, 0.044), (0.5, 0.25, 0.044), (-0.5, 0.25, 0.044)]
    t = [(4, 5, 6), (4, 6, 7), (0, 1, 5), (0, 5, 4), (1, 2, 6), (1, 6, 5),
         (2, 3, 7), (2, 7, 6), (3, 0, 4), (3, 4, 7), (3, 2, 1), (3, 1, 0)]
    return {"points": p, "triangles": t}


class G0Test(unittest.TestCase):
    def test_good(self):
        self.assertTrue(gates.g0_license(dict(GOOD_SRC))["pass_"])

    def test_missing_field_not_defaulted(self):
        bad = dict(GOOD_SRC)
        del bad["allows_derivative"]
        r = gates.g0_license(bad)
        self.assertFalse(r["pass_"])
        self.assertIn("allows_derivative", " ".join(r["reasons"]))

    def test_unknown_license_needs_explicit_human_attestation(self):
        """许可未知时自用必须人工签署：缺签署 -> 判红；不得有默认放行。"""
        base = dict(GOOD_SRC, license_spdx="UNKNOWN")
        for k in ("internal_use_accepted",):
            b2 = dict(base)
            b2.pop(k, None)
            self.assertFalse(gates.g0_license(b2, usage="internal_only")["pass_"],
                            "缺 internal_use_accepted 却被放行")
        signed = dict(base, internal_use_accepted=True)
        r = gates.g0_license(signed, usage="internal_only")
        self.assertTrue(r["pass_"], r["reasons"])
        self.assertTrue(any("禁止分发" in n for n in r["notes"]), r["notes"])

    def test_internal_pass_does_not_make_distribution_pass(self):
        signed = dict(GOOD_SRC, license_spdx="UNKNOWN", internal_use_accepted=True,
                      allows_derivative=False, allows_redistribution=False)
        self.assertTrue(gates.g0_license(signed, usage="internal_only")["pass_"])
        self.assertFalse(gates.g0_license(signed, usage="distribution")["pass_"])

    def test_no_derivative_license_blocks_distribution(self):
        r = gates.g0_license(dict(GOOD_SRC, allows_derivative=False))
        self.assertFalse(r["pass_"])


class G1Test(unittest.TestCase):
    def test_box_conserved_and_watertight(self):
        r = geom.repair(box_mesh())
        self.assertTrue(r["conserved"], r["volume_rel_change"])
        self.assertTrue(gates.g1_geometry(r)["pass_"], r)

    def test_inward_winding_detected(self):
        m = box_mesh()
        m["triangles"] = [(a, c, b) for a, b, c in m["triangles"]]
        a = geom.audit(m)
        self.assertTrue(a["winding_inward"])
        self.assertTrue(a["watertight"], "审计应识别出仅绕向反转，其余仍闭合")

    def test_open_mesh_refused(self):
        m = box_mesh()
        m["triangles"] = m["triangles"][:6]
        r = geom.repair(m)
        self.assertFalse(gates.g1_geometry(r)["pass_"])

    def test_tiny_scale_flagged(self):
        m = box_mesh()
        m["points"] = [(x * 1e-6, y * 1e-6, z * 1e-6) for x, y, z in m["points"]]
        r = geom.repair(m)
        self.assertFalse(gates.g1_geometry(r)["pass_"])


class G2Test(unittest.TestCase):
    def setUp(self):
        self.dev = None
        if os.path.isfile(DEV):
            with io.open(DEV, encoding="utf-8") as f:
                self.dev = json.load(f)

    def test_residual_gate_rejects_bad_fit(self):
        res = {"volume_rel": 0.6, "hausdorff_mesh_to_boxes_m": 0.5, "box_count": 3,
               "pass_volume": False, "pass_surface": False}
        g = recon.g2_reconstruction(res)
        self.assertFalse(g["pass"])
        self.assertEqual(len(g["reasons"]), 2)

    def test_device_ir_schema_enforced(self):
        if self.dev is None:
            self.skipTest("DeviceIR 样例不在本机")
        r = gates.g2_ir(self.dev)
        self.assertTrue(r["pass_"], r["reasons"])
        broken = json.loads(json.dumps(self.dev))
        del broken["determinism_runtime"]["fixed_dt_seconds"]
        self.assertFalse(gates.g2_ir(broken)["pass_"])

    def test_scene_ir_rejects_unknown_field(self):
        if self.dev is None:
            self.skipTest("DeviceIR 样例不在本机")
        sys.path.insert(0, os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
        import run_pipeline as rp
        scene = rp.build_scene_ir([rp.author_gate_parts(self.dev)[0]], self.dev)
        self.assertTrue(gates.g2_ir(self.dev, scene)["pass_"])
        bad = json.loads(json.dumps(scene))
        bad["entities"][1]["extra_field"] = 1
        self.assertFalse(gates.g2_ir(self.dev, bad)["pass_"])


class G3Test(unittest.TestCase):
    def test_digest_mismatch_red(self):
        r = gates.g3_determinism("a" * 64, "b" * 64, {"issues": []})
        self.assertFalse(r["pass_"])

    def test_estop_inconsistency_found(self):
        if not os.path.isfile(DEV):
            self.skipTest("DeviceIR 样例不在本机")
        with open(DEV, encoding="utf-8") as f:
            m = mech.check_device_ir(json.load(f))
        ids = [i["id"] for i in m["issues"]]
        self.assertIn("ESTOP_DISTANCE_UNREACHABLE", ids)
        self.assertIn("ESTOP_TIME_UNREACHABLE", ids)
        self.assertFalse(m["pass"])

    def test_fix32_matches_float_within_quantization(self):
        m = mech.trapezoid(1.2, 0.8, 1.6, 1.0 / 60, fix=True)
        f = mech.trapezoid_floating(1.2, 0.8, 1.6, 1.0 / 60)
        self.assertLessEqual(abs(m["ticks"] - f["ticks"]), 2)
        # 定长数路径的终点是"量化后的行程"，误差必须不超过半个 LSB，而不是恰好等于 1.2
        goal = mech.Fix32.from_float(1.2)
        self.assertAlmostEqual(m["samples"][-1][1], goal.to_float(), places=9)
        self.assertLess(abs(m["samples"][-1][1] - 1.2), 0.5 / 65536.0)

    def test_fix32_division_truncates_toward_zero(self):
        """C# 先 (raw<<16) 再整除，且整除向零截断；Python // 会向下取整，必须显式区分。"""
        num, den = -65536, 3
        self.assertEqual(mech._div_trunc(num, den), -21845)   # C#: -21845.33 -> -21845
        self.assertEqual(num // den, -21846)                  # Python 原生：不同！
        q = mech.Fix32(-1) / mech.Fix32(3)
        self.assertEqual(q.raw, -21845)
        self.assertAlmostEqual(q.to_float(), -1.0 / 3.0, places=4)

    def test_profile_respects_acceleration_limit(self):
        """加速度不得超过 IR 声明的 max_acceleration；这是量纲回归锁。"""
        a_max = 1.6
        m = mech.trapezoid(1.2, 0.8, a_max, 1.0 / 60, fix=True)
        self.assertLessEqual(m["peak_a"], a_max + 1e-3)
        self.assertGreater(m["peak_a"], a_max * 0.5)
        self.assertLessEqual(m["peak_v"], 0.8 + 1e-3)

    def test_s_curve_respects_all_three_limits(self):
        """jerk 受限曲线必须同时满足 v/a/j 上限，且真的走完行程（量化后目标）。"""
        if not os.path.isfile(DEV):
            self.skipTest("样例 IR 不在仓内")
        with io.open(DEV, encoding="utf-8") as f:
            m = mech.check_device_ir(json.load(f))
        self.assertNotIn("SELF_PROFILE_NOT_REACHED",
                         [i["id"] for i in m["issues"]], m["issues"])
        self.assertLessEqual(m["peak_jerk"], m["jerk_declared"] * 1.02)
        self.assertLessEqual(m["peak_a"], 1.6 + 1e-3)
        self.assertLessEqual(m["peak_v"], 0.8 + 1e-3)
        self.assertGreater(m["trapezoid_peak_jerk"], m["peak_jerk"] * 5)
        self.assertTrue(m["profile_used"].startswith("s_curve"))

    def test_fix32_from_float_rounds_half_away_from_zero(self):
        self.assertEqual(mech.Fix32.from_float(1.5 / 65536.0).raw, 2)    # 0.5 -> 远离零
        self.assertEqual(mech.Fix32.from_float(-1.5 / 65536.0).raw, -2)
        self.assertEqual(mech.Fix32.from_float(1.2).raw, 78643)

    def test_fnv_order_sensitive(self):
        self.assertNotEqual(mech.order_fingerprint([1, 2, 3]),
                            mech.order_fingerprint([3, 2, 1]))


class G4Test(unittest.TestCase):
    def test_untracked_dimension_red(self):
        reg = {"1200±1.2": {"part": "P-01", "basis": "measured"}}
        r = gates.g4_traceability(reg, ["1200±1.2", "999.5"])
        self.assertFalse(r["pass_"])
        self.assertIn("999.5", " ".join(r["reasons"]))

    def test_inferred_with_tolerance_red(self):
        reg = {"(40)": {"part": "P-01", "basis": "inferred"},
               "40±0.2": {"part": "P-01", "basis": "inferred"}}
        r = gates.g4_traceability(reg, ["(40)", "40±0.2"])
        self.assertFalse(r["pass_"])

    def test_inferred_shown_in_parentheses_without_tolerance(self):
        d = recon.Dim(40.0, "inferred", "补的")
        self.assertEqual(d.label(), "(40)")
        self.assertFalse(d.toleranced)
        self.assertEqual(draw_label(d), "(40)")

    def test_measured_gets_tolerance(self):
        d = recon.Dim(1200.0, "measured", "IR")
        self.assertIn("±", draw_label(d))


def draw_label(d):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from mill import draw
    return draw.dim_label(d)


class TestSeamAgainstUpstreamContracts(unittest.TestCase):
    """跨仓接缝的真实验证：用权威 gsis 模块判我们的回执。

    权威仓不在场时**显式 skip 并报缺口**，不降级成本地副本冒充校验。
    """

    def test_authoritative_gsis_accepts_manufacturing(self):
        try:
            gsis = seal.load_gsis()
        except Exception as e:
            self.skipTest("garden-adapter-core 不在场：%s" % e)
        if "manufacturing" not in gsis.DOMAINS:
            self.skipTest("上游尚未合入 manufacturing domain（PR#3 待合并）")
        self.assertIn("manufacturing", gsis.DOMAINS)

    def test_authoritative_contracts_knows_asset_mill(self):
        try:
            import importlib.util
            root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            p = os.path.join(os.path.dirname(root), "garden-adapter-core",
                             "core", "contracts.py")
            if not os.path.isfile(p):
                self.skipTest("garden-adapter-core 不在场")
            spec = importlib.util.spec_from_file_location("ac_contracts", p)
            mod = importlib.util.module_from_spec(spec)
            # 必须先注册再 exec：contracts.py 用了 @dataclass，
            # dataclasses 会回查 sys.modules[cls.__module__]，未注册则拿到 None 而崩。
            sys.modules[spec.name] = mod
            spec.loader.exec_module(mod)
        except Exception as e:
            self.skipTest("权威 contracts 不可用: %s" % e)
        if not hasattr(mod, "MCP_SERVER_IDS"):
            self.skipTest("上游 MCP_SERVER_IDS 尚未合入")
        self.assertIn("asset-mill", mod.MCP_SERVER_IDS)
        self.assertTrue(mod.is_known_server("asset-mill"))
        self.assertFalse(mod.is_known_server("Asset-Mill"))


class StepReproducibilityTest(unittest.TestCase):
    """上游 STEP 导出的两处非几何不确定内容，必须被识别且被中和。"""

    SAMPLE = (b"ISO-10303-21;\nHEADER;\n"
              b"FILE_DESCRIPTION(('Open CASCADE Model'),'2;1');\n"
              b"FILE_NAME('Open CASCADE Shape Model','2026-12-31T09:58:52',('Author'),\n"
              b"#7 = PRODUCT('Open CASCADE STEP translator 7.9 4','7.9 4','',(#8));\nENDSEC;")

    def test_timestamp_and_sequence_normalized(self):
        n = seal.normalize_step(self.SAMPLE)
        self.assertIn(b"<timestamp>", n)
        self.assertIn(b"translator 7.9 <seq>", n)
        self.assertNotIn(b"2026-12-31", n)

    def test_geometry_payload_untouched(self):
        n = seal.normalize_step(self.SAMPLE)
        self.assertIn(b"FILE_DESCRIPTION", n)
        self.assertIn(b"ENDSEC", n)

    def test_other_sequence_still_detected(self):
        # 若差异来自几何实体编号变化，归一化不能把它抹掉（否则就是掩盖问题）
        a = seal.sha256_bytes(seal.normalize_step(b"#1 = ADVANCED_BREP(#2);"))
        b = seal.sha256_bytes(seal.normalize_step(b"#1 = ADVANCED_BREP(#3);"))
        self.assertNotEqual(a, b)

    def test_upstream_paired_checksum_is_not_reproducible(self):
        """上游自带的 .step.sha256 与文件一致，但 STEP 内含墙钟 -> 重生成必失配。

        证据文件随仓携带（upstream/），因此本用例在任何机器上都会**实跑**，
        不再因路径找不到而 skip —— 静默 skip 的绿等于没有绿。
        """
        step = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                            "upstream", "gate_assembly.step")
        self.assertTrue(os.path.isfile(step), "随仓证据缺失")
        raw = io.open(step, "rb").read()
        self.assertGreater(len(raw), 1000)
        self.assertRegex(raw, rb"FILE_NAME\([^,]+,'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}'")
        rec = step + ".sha256"
        if os.path.isfile(rec):
            stored = io.open(rec, encoding="utf-8").read().strip().split()[0]
            self.assertEqual(stored, __import__("hashlib").sha256(raw).hexdigest(),
                             "记录的校验和与文件当前字节不符")
            # 且该字节流含墙钟 -> 这条校验和不可能由重新导出复现
            self.assertIn(b"FILE_NAME", raw)


class G5Test(unittest.TestCase):
    def test_fingerprint_unstable_red(self):
        rec = {"schema": "urn:gsis:receipt:v0.1", "receipt_fingerprint": "x" * 64,
               "execution": {"dataset_hash": "a" * 64}}
        out = {"files": [], "count": 0}
        r = gates.g5_seal(rec, out, "a" * 64, "y" * 64)
        self.assertFalse(r["pass_"])

    def test_ir_selfhash_is_computable_and_stable(self):
        if not os.path.isfile(DEV):
            self.skipTest("DeviceIR 样例不在本机")
        with open(DEV, encoding="utf-8") as f:
            dev = json.load(f)
        self.assertIsNone(dev["provenance"]["ir_sha256"])
        a, h1, o1 = seal.ir_selfhash(dev)
        b, h2, o2 = seal.ir_selfhash(dev)
        self.assertEqual(h1, h2)
        self.assertEqual(o1, o2)
        self.assertEqual(len(h1), 64)
        self.assertEqual(a["provenance"]["ir_sha256"], h1)
        self.assertEqual(b["provenance"]["order_fingerprint_hex"], o1)
        # created_at 是元数据，不得进入身份哈希
        c = json.loads(json.dumps(dev))
        c["metadata"]["created_at"] = "2000-01-01T00:00:00Z"
        _, h3, _ = seal.ir_selfhash(c)
        self.assertEqual(h1, h3, "改时间戳不应改变身份摘要")


if __name__ == "__main__":
    unittest.main(verbosity=2)
