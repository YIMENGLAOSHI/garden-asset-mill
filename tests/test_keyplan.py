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
        toks = [v["token"].lower() for v in CONV["category_codes"].values()
                if v["token"] != "*"]
        self.assertEqual(len(toks), len(set(toks)))


class TestNumbering(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        parts = os.path.join(ROOT, "build", "edo_ga2")
        if not os.path.isdir(parts):
            raise unittest.SkipTest("构件目录属本地产物（build/ 不入库），干净克隆下跳过；"
                                    "语法规矩仍由 TestConventions 与 CI 校验")
        with open(os.path.join(parts, "namemap.json"), encoding="utf-8") as fh:
            nm = json.load(fh)
        cls.mk = mk
        cls.items = mk.assign_numbers(mk.load_items(parts, nm), "EDC")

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
        sys.path.insert(0, os.path.join(ROOT, "tools"))
        import make_key_plan as mk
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


if __name__ == "__main__":
    unittest.main(verbosity=2)
