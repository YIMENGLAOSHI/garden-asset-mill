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



def _norm(s):
    import re
    s = re.sub(r"[^a-z0-9]+", "", str(s).lower())
    for junk in ("repaired", "fixed", "final", "v2", "v3", "new"):
        s = s.replace(junk, "")
    return s


def load_asset_list(path):
    """读作者随包提供的 QA/清单文件，取资产对象名集合。"""
    import json
    d = json.load(open(path, encoding="utf-8"))
    objs = d.get("objects") or []
    names = [_norm(o.get("name", "")) for o in objs]
    return set(x for x in names if x)


def in_asset_list(name, allow):
    if not allow:
        return True
    n = _norm(name)
    if n in allow:
        return True
    # 允许前后缀差异（导出器会加 .001 / 空格 / 竖线分组）
    for a in allow:
        if a and (a in n or n in a):
            return True
    return False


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


def main(src, outdir, unit_m=1.0, max_extent_m=0.0, qa_list=None):
    os.makedirs(outdir, exist_ok=True)
    rows = []
    excluded = []
    allow = load_asset_list(qa_list) if qa_list else set()
    if allow:
        print("资产清单 %d 个对象名（作者随包提供）" % len(allow))
    for name, T, geom in nodes_of(src):
        g = geom.copy() if hasattr(geom, "copy") else geom
        v = np.asarray(g.vertices, dtype=np.float64) * unit_m * 1000.0
        f = np.asarray(g.faces, dtype=np.int64)
        if len(f) < 4:
            continue
        # 作者清单是硬依据：灯笼包 GLB 有 140 个节点，但 QA 只声明 44 个资产
        # 对象，其余是 demonstration garden scene 的石头/地面/苔藓散布。
        if allow and not in_asset_list(name, allow):
            excluded.append({"node": name, "extent_m": None,
                             "why": "不在作者资产清单内（布景/灯光/相机）"})
            continue
        # 场景布景剔除：作者 QA 声明了整体外形，任何单件包络若超过整体尺寸的
        # 3 倍就不可能是构件（实测灯笼包里混着 Garden earth 20×20 m 地面）。
        # 只按"相对声明整体"判定，不按体积中位数——五重塔 11.7 m 檐、大鸟居
        # 24 m 梁都是真实构件，用统计离群值会误杀。
        # 用**真实米**判定：v 已含出图比例，除回 unit_m 才是源文件尺度，
        # 否则 1:5 出图时 20 m 的地面会被算成 4 m 而躲过阈值（实测踩过）。
        ext_m = float((v.max(axis=0) - v.min(axis=0)).max()) / 1000.0 / (unit_m or 1.0)
        if max_extent_m > 0 and ext_m > 3.0 * max_extent_m:
            excluded.append({"node": name, "extent_m": round(ext_m, 3),
                             "why": "单件包络 > 声明整体尺寸的 3 倍，判为布景"})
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
                    "declared_max_extent_m": max_extent_m,
                    "excluded_scene_dressing": excluded,
                    "parts": rows}, ensure_ascii=False, indent=1))
    n = sum(1 for x in rows if x["file"])
    dr = sum(x.get("dropped_fragments", 0) for x in rows if not x["file"])
    print("导出水密实体 %d 件，丢弃碎片 %d，剔除布景 %d -> %s" % (
        n, dr, len(excluded), outdir))
    for e in excluded[:6]:
        ext = e.get("extent_m")
        print("     剔除：%-34s %s" % (
            e["node"][:34],
            ("单件 %.2f m（声明整体 %.2f m）" % (ext, max_extent_m))
            if isinstance(ext, float) else "不在作者资产清单内"))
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
    ap.add_argument("--qa-list", default="", dest="qa",
                    help="作者随包 QA/清单 json：只处理其中声明的资产对象")
    ap.add_argument("--declared-max", type=float, default=0.0, dest="dmax",
                    help="作者声明的整体最大尺寸（米）；单件超过其 3 倍判为场景布景剔除")
    a = ap.parse_args()
    raise SystemExit(0 if main(a.src, a.outdir, a.unit_m, a.dmax,
                                       a.qa or None) else 1)
