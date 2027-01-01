#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""CI 用：绘图依赖在场时，绘图类测试一个都不许 skip。

skipped 在报告里很容易被当成"跑过了"，这正是我要防的自欺。
"""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)


def main():
    try:
        import numpy  # noqa: F401
        import PIL  # noqa: F401
        import trimesh  # noqa: F401
    except Exception as e:
        print("依赖其实不在场：%s" % e)
        return 1
    loader = unittest.TestLoader()
    suite = loader.discover(os.path.join(ROOT, "tests"), pattern="test_*.py")
    res = unittest.TextTestRunner(verbosity=1).run(suite)
    skipped = [str(t[0]) for t in res.skipped]
    bad = [s for s in skipped if "test_keyplan" in s]
    print("测试 %d，失败 %d，错误 %d，跳过 %d" % (
        res.testsRun, len(res.failures), len(res.errors), len(res.skipped)))
    if bad:
        print("不允许在绘图依赖在场时跳过：")
        for b in bad:
            print("   ", b)
        return 2
    print("绘图类测试全部真跑 ✓")
    return 0 if res.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
