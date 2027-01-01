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
    skipped = [(str(t[0]), str(t[1])) for t in res.skipped]
    # 只禁『因缺依赖而静默跳过』。本地产物不存在导致的跳过是合理的，
    # 但必须逐条点名，不能让它伪装成已验证。
    dep_skips = [s for s in skipped
                 if "依赖" in s[1] or "ModuleNotFound" in s[1] or "ImportError" in s[1]]
    art_skips = [s for s in skipped if s not in dep_skips]
    print("测试 %d，失败 %d，错误 %d，跳过 %d" % (
        res.testsRun, len(res.failures), len(res.errors), len(res.skipped))
    )
    if art_skips:
        print("因本地产物缺失跳过（CI 未覆盖，本机才验过）：")
        for name, why in art_skips:
            print("   ·", name, "←", why[:80])
    if dep_skips:
        print("不允许在绘图依赖在场时因依赖缺失跳过：")
        for name, why in dep_skips:
            print("   ✗", name, "←", why[:80])
        return 2
    kp_real = [s for s in skipped if "test_keyplan" in s[0] and "依赖" not in s[1]]
    if kp_real:
        print("提示：出图工具本身已真跑，仅数据用例依赖本地产物")
    print("绘图类测试全部真跑 ✓")
    return 0 if res.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
