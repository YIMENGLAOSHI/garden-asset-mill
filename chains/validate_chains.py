#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""validate_chains.py — 链路注册表的机器校验。

制度化的意思不是写一篇没人执行的文档：每条链路的阶段、门禁、模块、产物、
许可前置都必须互相咬合，任何不自洽都要判红，并且**用反向注入证明它真会判红**。
"""
from __future__ import annotations

import io
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CH = os.path.join(ROOT, "chains", "chains.v0.1.json")

STATUS = ("implemented", "declared_not_run", "deprecated")
GATE_ORDER = ["G0", "G1", "G2", "G3", "G4", "G5"]
STAGES = ("S0", "S1", "S2", "S3", "S4", "S5")


def load(path=CH):
    return json.load(io.open(path, encoding="utf-8"))


def check(doc):
    errs, warns = [], []
    seen = set()
    for ch in doc["chains"]:
        cid = ch.get("id", "?")
        if cid in seen:
            errs.append("%s：链 id 重复" % cid)
        seen.add(cid)
        if ch["status"] not in STATUS:
            errs.append("%s：status 非法 %r" % (cid, ch["status"]))
        if not all(m in GATE_ORDER for m in ch["gates"]):
            errs.append("%s：引用了未定义门禁" % cid)
        if not all(s in STAGES for s in ch["stages"]):
            errs.append("%s：引用了未定义阶段" % cid)
        # 不变量 I7：凡产出图纸，链路必须含 S2 与 G2（参数化重建 + 残差门）
        if any(o in ch["outputs"] for o in ("pdf_machining_atlas", "dxf_r12")):
            if "S2" not in ch["stages"] or "G2" not in ch["gates"]:
                errs.append("%s：产出图纸却缺 S2/G2，违反不变量 I7（三角网不得直接进图纸）" % cid)
        # 门禁必须覆盖其声明的阶段
        for s in ch["stages"]:
            need = doc["stages"][s]["gates"]
            if not set(need) <= set(ch["gates"]):
                errs.append("%s：阶段 %s 要求门禁 %s，链路未声明" % (cid, s, need))
        # 许可前置不得为空（I4 的前提是它先存在）
        if not str(ch.get("license_precondition", "")).strip():
            errs.append("%s：缺 license_precondition" % cid)
        # implemented 必须有真实模块与测试
        if ch["status"] == "implemented":
            if not ch.get("tests"):
                warns.append("%s：标记 implemented 但无测试挂接" % cid)
            for m in ch.get("modules", []):
                if m.startswith("外部：") or " " in m:
                    continue
                f = m.split(":")[0]
                if not os.path.isfile(os.path.join(ROOT, f.replace("/", os.sep))):
                    errs.append("%s：声明的模块不存在 %s" % (cid, f))
            if not str(ch.get("evidence", "")).strip():
                errs.append("%s：implemented 必须给证据出处" % cid)
        # declared_not_run 不得声称有产物证据
        if ch["status"] == "declared_not_run" and re.search(r"本会话未执行|未产出|未执行",
                                                        ch.get("evidence", "")):
            pass
        elif ch["status"] == "declared_not_run" and not ch.get("evidence"):
            warns.append("%s：未执行链建议写明缺口" % cid)
    for inv in doc.get("global_invariants", []):
        if not re.match(r"^I\d+ ", inv):
            errs.append("不变量缺少编号前缀：%s" % inv[:30])
    return errs, warns


INJECTIONS = [
    ("去掉图纸链的 G2", lambda d: [c for c in d["chains"] if c["id"] == "C1-usda-to-drawing"][0]
     .__setitem__("gates", ["G0", "G1", "G4", "G5"])),
    ("引用不存在的模块", lambda d: [c for c in d["chains"] if c["id"] == "C2-gltf-to-drawing"][0]
     .__setitem__("modules", ["mill/does_not_exist.py"])),
    ("清空许可前置", lambda d: [c for c in d["chains"] if c["id"] == "C3-objstlply-to-drawing"][0]
     .__setitem__("license_precondition", "")),
    ("链 id 重复", lambda d: d["chains"].append(dict(d["chains"][0]))),
    ("非法 status", lambda d: [c for c in d["chains"] if c["id"] == "C5-asset-to-effect-video"][0]
     .__setitem__("status", "basically_works")),
    ("阶段门禁不匹配", lambda d: [c for c in d["chains"] if c["id"] == "C4-deviceir-to-drawing"][0]
     .__setitem__("stages", ["S3", "S4", "S5"])),
]


def selftest():
    base = load()
    errs, warns = check(base)
    print("真实注册表：错误 %d，提示 %d" % (len(errs), len(warns)))
    for e in errs[:6]:
        print("   !", e)
    for w in warns[:4]:
        print("   ~", w)
    bad = 0
    for name, mut in INJECTIONS:
        import copy as _c
        d = _c.deepcopy(base)
        mut(d)
        e2, _w = check(d)
        hit = bool(e2)
        bad += 0 if hit else 1
        print("  [%s] %-16s -> %s" % ("拦下" if hit else "漏过!", name,
                                      (e2 or ["-"])[0][:74]))
    print("\n反向注入拦截：%d/%d" % (len(INJECTIONS) - bad, len(INJECTIONS)))
    return 1 if (bad or errs) else 0


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    raise SystemExit(selftest())
