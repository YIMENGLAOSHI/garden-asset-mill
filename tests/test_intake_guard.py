# -*- coding: utf-8 -*-
"""本地私有入口的入库守卫。

制度化意味着：这条边界由测试守着，而不是靠人记得别提交。
"""
import io
import os
import subprocess
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class TestIntakeGuard(unittest.TestCase):
    def test_dir_declared_in_gitignore(self):
        t = io.open(os.path.join(ROOT, ".gitignore"), encoding="utf-8").read()
        self.assertTrue(any(l.strip().startswith("intake_local") for l in t.split("\n")),
                        "intake_local 未列入 .gitignore，私有资产有被推送的风险")

    def test_no_intake_files_in_index(self):
        r = subprocess.run(["git", "-C", ROOT, "ls-files"], capture_output=True, text=True)
        if r.returncode:
            self.skipTest("非 git 环境")
        bad = [f for f in (r.stdout or "").split("\n")
               if f.strip().startswith("intake_local/")]
        self.assertEqual(bad, [], "私有入口里的文件进入了 git index：%s" % bad[:3])

    def test_c10_forces_internal_only(self):
        import json
        d = json.load(io.open(os.path.join(ROOT, "chains", "chains.v0.1.json"),
                              encoding="utf-8"))
        c = [x for x in d["chains"] if x["id"] == "C10-local-private-intake"]
        self.assertTrue(c, "C10 未登记")
        pre = c[0]["license_precondition"]
        self.assertIn("internal_only", pre)
        self.assertIn("distribution", pre)
        self.assertIn("provenance_unverified", pre)

    def test_c8_no_longer_declared_only(self):
        import json
        d = json.load(io.open(os.path.join(ROOT, "chains", "chains.v0.1.json"),
                              encoding="utf-8"))
        c8 = [x for x in d["chains"] if x["id"] == "C8-scad-to-drawing"][0]
        self.assertEqual(c8["status"], "implemented")
        self.assertTrue(os.path.isfile(os.path.join(ROOT, "tools", "eval_scad.py")))


if __name__ == "__main__":
    unittest.main(verbosity=2)
