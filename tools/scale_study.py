#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""scale_study.py — 比例 × 工艺 可行矩阵。

为什么要它：上一轮结论是"1:100 下大多数构件低于五轴代木能力"。这句话
本身没法执行——到底该放大到多少、还是该换增材，得算出来。

做法：在**当前出图比例**下实测最小壁厚与最小特征（向内射线，物理量），
再按线性缩放外推到其他比例。均匀缩放时长度量按 s 同比变化，所以外推
是精确的，不需要重跑一遍实体化。机台行程约束作用在毛坯上，同样线性。

输出直接给推荐配置：在成品总高不超过目标展示尺寸的前提下，
可成型件数最多的 (比例, 工艺) 组合。
"""
from __future__ import annotations

import json
import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from mill import fabricate, formats, geom  # noqa: E402

PF = json.load(open(os.path.join(ROOT, "chains", "machine_profiles.json"),
                    encoding="utf-8"))["profiles"]


def measure(partdir):
    out = []
    for f in sorted(os.listdir(partdir)):
        if not f.lower().endswith(".stl"):
            continue
        src = formats.load_welded(os.path.join(partdir, f))
        mpu = src.get("meters_per_unit") or 1.0
        pts = [(x * mpu, y * mpu, z * mpu) for x, y, z in src["points"]]
        rep = geom.repair({"points": pts, "triangles": src["triangles"]})
        a = rep["audit_after"]
        if not a["watertight"]:
            continue
        bb = a["bbox_m"]
        stock = [(bb[3] - bb[0]) * 1000.0, (bb[4] - bb[1]) * 1000.0,
                 (bb[5] - bb[2]) * 1000.0]
        mesh_mm = {"points": [(x * 1000.0, y * 1000.0, z * 1000.0)
                              for x, y, z in rep["mesh"]["points"]],
                   "triangles": rep["mesh"]["triangles"]}
        wall, ns = fabricate.min_wall_mm(mesh_mm)
        feat = fabricate.min_feature_mm(mesh_mm)
        if wall is None or feat is None:
            continue
        out.append({"file": f, "wall_mm": wall, "feat_mm": feat,
                    "stock_mm": stock, "height_mm": max(stock)})
    return out


def evaluate(rows, base_scale, target_scale, prof):
    """base_scale: 当前 STL 的比例倍率(如 0.01=1:100)。"""
    k = target_scale / base_scale
    lim = prof["limits"]
    ok = 0
    for r in rows:
        wall = r["wall_mm"] * k
        feat = r["feat_mm"] * k
        stock = [v * k for v in r["stock_mm"]]
        good = (wall >= lim["min_wall_mm"] and feat >= lim["min_feature_mm"]
                and all(stock[i] <= lim["travel_mm"][i] for i in range(3))
                and r["stock_mm"][2] * k >= lim["min_grasp_mm"])
        if prof["id"].startswith("AM"):
            good = good and True
        ok += 1 if good else 0
    tallest = max((r["height_mm"] * k for r in rows), default=0.0)
    model_h = max((r["height_mm"] * k for r in rows), default=0.0)
    return ok, model_h


def main(partdir, base_scale, name, scales, max_height_mm=600.0):
    rows = measure(partdir)
    if not rows:
        print("无可测件")
        return 1
    print("== %s：可测水密件 %d 个（当前比例 1:%d）" % (
        name, len(rows), int(round(1.0 / base_scale))))
    print("   %-10s %-16s %8s %10s %12s" % ("比例", "工艺", "可成型", "占比",
                                            "最大件 mm"))
    best = None
    for s in scales:
        k = s / base_scale
        for p in PF:
            ok, mh = evaluate(rows, base_scale, s, p)
            if mh > max_height_mm and ok < len(rows):
                pass
            print("   1:%-8d %-16s %4d/%-4d %7.1f%% %10.0f" % (
                int(round(1.0 / s)), p["id"], ok, len(rows),
                100.0 * ok / len(rows), mh))
            if mh <= max_height_mm and (best is None or ok > best[0]):
                best = (ok, s, p["id"], mh)
    if best:
        print("   推荐：1:%d + %s → 可成型 %d/%d 件，最大件 %.0f mm" % (
            int(round(1.0 / best[1])), best[2], best[0], len(rows), best[3]))
    out = os.path.join(ROOT, "build", "scale_study_%s.json" % name.lower())
    json.dump({"name": name, "parts": len(rows), "base_scale": base_scale,
               "best": None if not best else {"scale": best[1],
                                              "profile": best[2],
                                              "producible": best[0]}},
              open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return 0


if __name__ == "__main__":
    import argparse
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    ap = argparse.ArgumentParser()
    ap.add_argument("--parts", required=True)
    ap.add_argument("--base-scale", type=float, required=True)
    ap.add_argument("--name", required=True)
    ap.add_argument("--scales", default="0.05,0.02,0.01,0.005")
    ap.add_argument("--max-height", type=float, default=600.0)
    a = ap.parse_args()
    raise SystemExit(main(a.parts, a.base_scale, a.name,
                          [float(x) for x in a.scales.split(",")],
                          a.max_height))
