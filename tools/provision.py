#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""provision.py — 链路依赖探测器：把「需要什么装什么」变成可复算事实。

输出每链可运行性：blocking 依赖缺失 -> 该链标记 UNAVAILABLE 并给出安装动作。
CI 里跑 --report 保证矩阵与实际环境不脱节。
"""
from __future__ import annotations

import argparse
import importlib
import importlib.metadata
import json
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PJ = os.path.join(ROOT, "chains", "provisions.v0.1.json")


def probe(doc, py=None):
    res = []
    for r in doc["requirements"]:
        ok, detail = False, ""
        if r["kind"] == "python":
            code = ("import importlib,sys;"
                    "m=importlib.import_module(%r);"
                    "print(getattr(m,'__version__','ok'))" % r["module"])
            if py:
                p = subprocess.run([py, "-c", code], capture_output=True, text=True,
                                   timeout=180)
                ok = p.returncode == 0
                detail = (p.stdout or "").strip().split("\n")[-1][:24]
            else:
                try:
                    m = importlib.import_module(r["module"])
                    ok = True
                    try:
                        detail = str(importlib.metadata.version(
                            r.get("dist", r["module"])))[:24]
                    except Exception:
                        detail = str(getattr(m, "__version__", "ok"))[:24]if True else ""
                except Exception as e:
                    detail = type(e).__name__
        elif r["kind"] == "binary":
            w = shutil.which(r["cmd"])
            if not w:
                for cand in r.get("paths", []):
                    if os.path.isfile(cand):
                        w = cand
                        break
            ok = bool(w)
            detail = os.path.basename(w) if w else "不在 PATH"
            if not ok and r["id"] == "ffmpeg":
                try:
                    import imageio_ffmpeg as _f
                    if os.path.exists(_f.get_ffmpeg_exe()):
                        ok, detail = True, "imageio-ffmpeg 自带"
                except Exception:
                    pass
        elif r["kind"] in ("repo", "data"):
            raw = r["path"]
            # 仓内相对路径以 ROOT 为基准；`../x` 以 ROOT 的父目录为基准。
            # 早期版本对 ../ 又拼了一次父目录，导致上溯两层，把明明存在的
            # garden-adapter-core 判成缺失 —— 探测器的错比环境缺东西更危险。
            if os.path.isabs(raw):
                pp = raw
            elif raw.startswith("../"):
                pp = os.path.normpath(os.path.join(ROOT, raw))
            else:
                pp = os.path.normpath(os.path.join(ROOT, raw))
            ok = os.path.exists(pp)
            detail = pp if ok else "路径不存在"
        res.append({**{k: r[k] for k in ("id", "kind", "chains", "blocking")},
                    "present": ok, "detail": detail, "purpose": r["purpose"],
                    "install": r["install"]})
    return res


def chains_state(res):
    by = {}
    for x in res:
        for cid in x["chains"]:
            by.setdefault(cid, []).append(x)
    out = {}
    for cid, items in sorted(by.items()):
        miss = [i["id"] for i in items if not i["present"] and i["blocking"]]
        opt = [i["id"] for i in items if not i["present"] and not i["blocking"]]
        out[cid] = {"runnable": not miss, "missing_blocking": miss, "missing_optional": opt}
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--python", default=os.environ.get("PROVISION_PYTHON", ""))
    ap.add_argument("--json", default="")
    ap.add_argument("--report", action="store_true")
    a = ap.parse_args()
    doc = json.load(open(PJ, encoding="utf-8"))
    res = probe(doc, a.python or None)
    st = chains_state(res)
    n_ok = len([x for x in res if x["present"]])
    print("依赖矩阵 %d 项，就位 %d" % (len(res), n_ok))
    for x in res:
        mark = "OK " if x["present"] else ("缺失" if x["blocking"] else "可选缺")
        print("  [%-3s] %-16s %-7s %s" % (mark, x["id"], x["kind"], x["detail"][:44]))
    print("\n链路可运行性：")
    for cid, s in st.items():
        print("  %-4s %-10s %s" % (cid, "可运行" if s["runnable"] else "受阻",
                                   ("缺 " + ",".join(s["missing_blocking"]))
                                   if s["missing_blocking"] else
                                   ("可选缺 " + ",".join(s["missing_optional"])
                                    if s["missing_optional"] else "")))
    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump({"deps": res, "chains": st}, f, ensure_ascii=False, indent=1)
        print("\n->", a.json)
    blocked = [k for k, v in st.items() if not v["runnable"]]
    print("\n受阻链：%s" % (", ".join(sorted(blocked)) or "无"))
    return 0


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    raise SystemExit(main())
