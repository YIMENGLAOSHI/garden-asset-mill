#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""group_types.py — 把逐件实体按规格归并成"类型"。

为什么必须归并：五重塔实体化出 2,785 件、江户城 19,736 件，逐件一页是数据
倾倒而不是交付。塔与城的构件大量重复（同一斗拱做几十遍），工程上一向是
"一种规格一张图 + 数量"，这才是能拿去下料的表达。

归并键是包络尺寸（默认 0.1 mm 圆整）而不是文件名，所以同尺寸不同位置的件
会正确合并；每类保留**体积最大**的那件作代表几何，代表件的名字带上数量，
使图签自动显示 ×N。
"""
from __future__ import annotations

import json
import os
import shutil
import sys

import numpy as np
import trimesh

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def dims_of(path):
    m = trimesh.load(path, process=False)
    b = np.asarray(m.bounds, dtype=np.float64)
    d = b[1] - b[0]
    return d, float(abs(np.prod(d)))


def group(srcdir, outdir, ndigits=1, min_dim=0.8, max_types=260,
          label="T", drop_note=""):
    if os.path.isdir(outdir):
        shutil.rmtree(outdir)
    os.makedirs(outdir)
    files = sorted(f for f in os.listdir(srcdir) if f.lower().endswith(".stl"))
    buckets = {}
    skipped_small = 0
    for f in files:
        p = os.path.join(srcdir, f)
        d, vol = dims_of(p)
        if max(d) < min_dim:
            skipped_small += 1
            continue
        key = tuple(round(float(x), ndigits) for x in sorted(d, reverse=True))
        b = buckets.get(key)
        if b is None or vol > b["vol"]:
            buckets[key] = {"vol": vol, "file": f, "dims": [float(x) for x in d],
                            "count": (b["count"] if b else 0) + (1 if b else 0)}
        buckets[key]["count"] = buckets[key].get("count", 0)
        if buckets[key]["file"] != f:
            buckets[key]["count"] = buckets[key].get("count", 1)
    # 重新精确计数一遍，避免上面边比边记的乱账
    counts = {}
    for f in files:
        d, _ = dims_of(os.path.join(srcdir, f))
        if max(d) < min_dim:
            continue
        key = tuple(round(float(x), ndigits) for x in sorted(d, reverse=True))
        counts[key] = counts.get(key, 0) + 1
    ordered = sorted(buckets.items(), key=lambda kv: -kv[1]["vol"])[:max_types]
    rows = []
    for i, (key, b) in enumerate(ordered, 1):
        n = counts.get(key, 1)
        stem = "%s%03d_x%d" % (label, i, n)
        shutil.copy2(os.path.join(srcdir, b["file"]),
                     os.path.join(outdir, stem + ".stl"))
        rows.append({"type": stem, "qty": n, "rep": b["file"],
                     "dims_mm": [round(x, 2) for x in b["dims"]],
                     "counted_types": len(counts)})
    json.dump({"src": os.path.basename(srcdir), "files": len(files),
               "skipped_under_min_dim": skipped_small, "min_dim_mm": min_dim,
               "distinct_types": len(counts), "drawn_types": len(rows),
               "rows": rows, "note": drop_note},
              open(os.path.join(outdir, "groups.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print("实体 %d 件 → 规格 %d 种 → 出图 %d 种（小于 %.1f mm 的 %d 件未出图）" % (
        len(files), len(counts), len(rows), min_dim, skipped_small))
    return len(rows)


if __name__ == "__main__":
    import argparse
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    ap = argparse.ArgumentParser()
    ap.add_argument("src")
    ap.add_argument("--out", required=True)
    ap.add_argument("--ndigits", type=int, default=1)
    ap.add_argument("--min-dim", type=float, default=0.8)
    ap.add_argument("--max-types", type=int, default=260)
    ap.add_argument("--label", default="T")
    a = ap.parse_args()
    raise SystemExit(0 if group(a.src, a.out, a.ndigits, a.min_dim,
                                a.max_types, a.label) else 1)
