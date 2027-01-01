# -*- coding: utf-8 -*-
"""索引图套与图号规矩的守卫测试。

规矩要能失效报警，否则等于没定。这里锁四件事：
  1 图号语法合法且全局唯一；
  2 层码/类别码只能来自注册表，不许出图方自己发明；
  3 每个构件都必须拿到图号（漏一个就说明索引与零件图会脱开）；
  4 图纸套 GP-00…GP-04 与规范登记一致。
"""
import json
import os
import re
import sys
import unittest


ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

CONV = json.load(open(os.path.join(ROOT, "chains", "drawing_conventions.json"),
                      encoding="utf-8"))
CATS = set(CONV["category_codes"])
LVLS = set(CONV["level_codes"])
GRAMMAR = re.compile(r"^[A-Z]{2,4}-(" + "|".join(sorted(LVLS)) + r")(OT|" +
                     "|".join(sorted(c for c in CATS if c != "OT")) + r")-\d{2}$")


class TestConventions(unittest.TestCase):
    def test_sheet_set_complete(self):
        got = [s["code"] for s in CONV["sheet_set"]]
        self.assertEqual(got, ["GP-00", "GP-01", "GP-02", "GP-03", "GP-04"])

    def test_mandatory_marks_present(self):
        for k in ("projection", "datums", "scale_bar", "title_block", "grade",
                  "crossref"):
            self.assertIn(k, CONV["mandatory_marks"])

    def test_category_tokens_unique(self):
        # 只有『声明了源词元』的类别才参与唯一性比对；空串表示无源词元
        # （形态码/补充码），"~form:*" 是伪词元，二者都不该被当成源命名。
        toks = [(k, cv["token"]) for k, cv in CONV["category_codes"].items()
                if cv.get("token") and cv["token"] != "*"
                and not cv["token"].startswith("~form:")]
        seen = {}
        for k, tk in toks:
            t = tk.lower()
            self.assertNotIn(t, seen,
                            "类别 %s 与 %s 声明了同一源词元 %r" % (k, seen.get(t), t))
            seen[t] = k


def _load_mk():
    """make_key_plan 需要 numpy/trimesh/Pillow；CI 主路径刻意不装这些。

    缺依赖时明确 skipTest（而不是静默通过），这样『没验到』在报告里可见。
    """
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    try:
        import make_key_plan
    except Exception as e:                        # noqa: BLE001
        raise unittest.SkipTest("绘图工具依赖未安装（%s），主路径保持零依赖"
                                 % type(e).__name__)
    return make_key_plan


class TestNumbering(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mk = _load_mk()
        parts = os.path.join(ROOT, "build", "edo_ga2")
        if not os.path.isdir(parts):
            raise unittest.SkipTest("构件目录属本地产物（build/ 不入库），干净克隆下跳过；"
                                    "语法规矩仍由 TestConventions 与 CI 校验")
        with open(os.path.join(parts, "namemap.json"), encoding="utf-8") as fh:
            nm = json.load(fh)
        cls.items = cls.mk.assign_numbers(cls.mk.load_items(parts, nm), "EDC")

    def test_every_item_numbered(self):
        self.assertTrue(self.items, "没有可编号的构件")
        for it in self.items:
            self.assertTrue(GRAMMAR.match(it["code"]),
                            "图号不合语法：%s" % it["code"])

    def test_codes_unique(self):
        cs = [it["code"] for it in self.items]
        self.assertEqual(len(cs), len(set(cs)), "图号出现重复")

    def test_codes_use_registered_tables(self):
        for it in self.items:
            self.assertIn(it["lvl"], LVLS)
            self.assertIn(it["cat"], CATS)


class TestNumberingSynthetic(unittest.TestCase):
    """CI 必跑：不依赖任何本地产物。"""

    def test_numbering_on_synthetic_names(self):
        mk = _load_mk()
        names = {
            "a.stl": "03 | Copper roofs and gables_2",
            "b.stl": "B1 | Floor and stairs",
            "c.stl": "F5 | Furnishings_3",
            "d.stl": "no level token here",
        }
        items = [{"file": k, "node": v, "lvl": mk.parse_code(v)[0],
                  "cat": mk.parse_code(v)[1]} for k, v in names.items()]
        for i, it in enumerate(items, 1):
            it["code"] = "TST-%s%s-%02d" % (it["lvl"], it["cat"], i)
            self.assertTrue(GRAMMAR.match(it["code"]),
                            "合成图号不合法：%s" % it["code"])
        self.assertEqual(items[0]["lvl"], "03")
        self.assertEqual(items[0]["cat"], "CR")
        self.assertEqual(items[3]["lvl"], "XX", "源无层码应落 XX，不得编造")

    def test_rejects_invented_codes(self):
        self.assertFalse(GRAMMAR.match("TST-ZZQQ-01"), "未注册的层/类别码必须被拒")

    def test_inferred_codes_are_grammar_legal_and_flagged(self):
        """源命名无语义/无层码时：允许推断，但必须留下 basis 记账。"""
        mk = _load_mk()
        items = [{"file": "Cube.040.stl", "node": "Cube.040", "lvl": "XX",
                  "lvl_basis": "", "cat0": "OT",
                  "dims": [40.0, 12.0, 12.0],
                  "c": [0.0, 0.0, 0.0]},
                 {"file": "Icosphere.065.stl", "node": "Icosphere.065", "lvl": "XX",
                  "lvl_basis": "", "cat0": "OT",
                  "dims": [18.0, 18.0, 4.0],
                  "c": [0.0, 0.0, 60.0]}]
        out = mk.assign_numbers(items, "OTR")
        for it in out:
            self.assertTrue(GRAMMAR.match(it["code"]),
                            "推断图号不合法：%s" % it["code"])
            self.assertIn(it["lvl"], CONV["level_sets"]["INFERRED_Z"]["codes"])
            self.assertEqual(it["lvl_basis"], "inferred_z")
            self.assertEqual(it["cat_basis"], "inferred_form")
            self.assertIn(it["cat"], CONV["form_codes"])
        self.assertNotEqual(out[0]["cat"], out[1]["cat"],
                            "杆状与板状应给出不同形态码")


if __name__ == "__main__":
    unittest.main(verbosity=2)
