#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""solidify_parts.py — 真实资产（glTF/FBX/OBJ…）→ 逐件水密实体 + 装配位置。

链 C11。要点：
  * 按 glTF **节点**分件，件名沿用作者命名，装配矩阵单独记账；
  * 每件单独走 MeshFix（先合并顶点：不合并会把"顶点未共享"误判成海量开边，
    江户城第一次测出 78% 开边就是这个假象，合并后鸟居只剩 26 个洞）；
  * 一件里若含多个连通体，再拆成子件，绝不整体糊壳；
  * 输出 STL 用 **毫米**，并保留源单位（README 声明 1 单位 = 1 m，
    实测 59.12 与作者所写全高约 59 m 吻合，故 ×1000）。
"""
from __future__ import annotations

import io
import json
import os
import sys

import numpy as np
import trimesh

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from mill import seal, solidfix  # noqa: E402


def nodes_of(path):
    sc = trimesh.load(path)
    if not isinstance(sc, trimesh.Scene):
        return [(os.path.basename(path), np.eye(4), sc)]
    out = []
    for n in sc.graph.nodes_geometry:
        got = sc.graph.get(n)
        T, name = (got[0], got[1]) if isinstance(got, (tuple, list)) else (np.eye(4), n)
        geom = sc.geometry.get(name)
        if geom is None:
            continue
        out.append((str(name), np.asarray(T, dtype=np.float64), geom))
    return out


def main(src, outdir, unit_m=1.0):
    os.makedirs(outdir, exist_ok=True)
    rows = []
    for name, T, geom in nodes_of(src):
        g = geom.copy() if hasattr(geom, "copy") else geom
        v = np.asarray(g.vertices, dtype=np.float64) * unit_m * 1000.0
        f = np.asarray(g.faces, dtype=np.int64)
        if len(f) < 4:
            continue
        m = trimesh.Trimesh(vertices=v, faces=f, process=False)
        try:
            m.merge_vertices()
        except Exception:
            pass
        r = solidfix.solidify(np.asarray(m.vertices), np.asarray(m.faces))
        place = [round(float(x), 3) for x in T[:3, 3] * unit_m]
        for si, part in enumerate(r["parts"]):
            s = part["stats"]
            if not s["watertight"]:
                continue
            pm = trimesh.Trimesh(vertices=part["verts"], faces=part["faces"],
                                 process=False)
            stem = "".join(ch for ch in name if ch.isalnum() or ch in "-_")[:26]
            fn = "%s__s%02d.stl" % (stem, si + 1)
            pm.export(os.path.join(outdir, fn))
            b = s["after"]["bbox"]
            rows.append({
                "file": fn, "source_node": name, "sub": si + 1,
                "place_m": place,
                "faces_src": s["before"]["faces"], "faces_out": s["after"]["faces"],
                "open_before": s["before"]["open_edges"],
                "open_after": s["after"]["open_edges"],
                "nonmanifold_before": s["before"]["nonmanifold_edges"],
                "dims_mm": [round(b[3] - b[0], 1), round(b[4] - b[1], 1),
                            round(b[5] - b[2], 1)],
                "volume_mm3": round(abs(s["after"]["volume"]), 1),
                "sha256": seal.sha256_file(os.path.join(outdir, fn))[:12]})
        if r["dropped"]:
            rows.append({"file": None, "source_node": name,
                         "dropped_fragments": r["dropped"]})
    io.open(os.path.join(outdir, "parts.json"), "w", encoding="utf-8").write(
        json.dumps({"source": os.path.basename(src), "unit_m_per_unit": unit_m,
                    "parts": rows}, ensure_ascii=False, indent=1))
    n = sum(1 for x in rows if x["file"])
    dr = sum(x.get("dropped_fragments", 0) for x in rows if not x["file"])
    print("导出水密实体 %d 件，丢弃碎片 %d -> %s" % (n, dr, outdir))
    return n


if __name__ == "__main__":
    import argparse
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    ap = argparse.ArgumentParser()
    ap.add_argument("src")
    ap.add_argument("--outdir", required=True)
    ap.add_argument("--unit-m", type=float, default=1.0,
                    help="源文件的 1 单位等于多少米（README 声明或实测换算）")
    a = ap.parse_args()
    raise SystemExit(0 if main(a.src, a.outdir, a.unit_m) else 1)
