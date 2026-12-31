# -*- coding: utf-8 -*-
"""solidfix.py — 真实资产的实体化修复（S1 的补充路径）。

为什么需要：游戏/扫描资产是单面壳加破洞，直接进 S1 的水密门禁全军覆没。
上一轮我用自建 thicken_shell 试过：开边能归零，但非流形边是源网格自带的，
修不掉，G1 仍然红。所以这里改用 CGAL 的 MeshFix（pymeshfix）。

关键取舍：MeshFix 默认只留最大连通体。鸟居是"两柱+两梁"的分离件，整体跑
会剩一根柱子——那叫把模型吃掉了，不叫修复。所以先按连通体拆开、逐件修复，
每件各自出图。碎片按面数阈值丢弃，但**丢弃数量必须记账**，不能静默。
"""
from __future__ import annotations

import numpy as np

MIN_FACES_KEEP = 12


def components(v, f):
    """按共享顶点划分连通体，返回索引数组列表。"""
    import collections
    parent = list(range(len(v)))

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra
    for a, b, c in f:
        union(a, b)
        union(b, c)
    groups = collections.defaultdict(list)
    for i in range(len(f)):
        groups[find(f[i][0])].append(i)
    return list(groups.values())


def repair_mesh(v, f, joincomp=False):
    """对单个网格做 MeshFix，返回 (verts, faces, 统计)。

    pymeshfix 0.18 的签名是 repair(joincomp, remove_smallest_components)。
    joincomp=True 会把所有连通体缝成一个壳——那是把分离件糊成一坨，
    对鸟居这种"柱+梁"装配体等于伪造几何，所以默认 False。
    remove_smallest_components 也必须 False：我们要逐件出图，不要它代删。
    """
    import pymeshfix
    v = np.asarray(v, dtype=np.float64)
    f = np.asarray(f, dtype=np.int32)
    before = _edge_stats(v, f)
    mf = pymeshfix.MeshFix(v, f)
    mf.repair(joincomp=joincomp, remove_smallest_components=False)
    cv, cf = np.asarray(mf.points), np.asarray(mf.faces, dtype=np.int64)
    after = _edge_stats(cv, cf)
    return cv, cf, {"before": before, "after": after}


def _edge_stats(v, f):
    v = np.asarray(v, dtype=np.float64)
    f = np.asarray(f, dtype=np.int64)
    if len(v) == 0 or len(f) == 0:
        return {"verts": int(len(v)), "faces": int(len(f)), "open_edges": 0,
                "nonmanifold_edges": 0, "bbox": [0.0] * 6, "volume": 0.0,
                "empty": True}
    e = np.sort(np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]]), axis=1)
    # 先转连续再结构化视图：反了会抛 "last axis must be contiguous"
    e = np.ascontiguousarray(e)
    rec = e.view(np.dtype([("a", e.dtype), ("b", e.dtype)]))
    _, cnt = np.unique(rec, return_counts=True)
    bb = v.min(axis=0), v.max(axis=0)
    return {"verts": int(len(v)), "faces": int(len(f)),
            "open_edges": int((cnt == 1).sum()),
            "nonmanifold_edges": int((cnt > 2).sum()),
            "bbox": [float(x) for x in bb[0]] + [float(x) for x in bb[1]],
            "volume": float(_vol(v, f))}


def _vol(v, f):
    a, b, c = v[f[:, 0]], v[f[:, 1]], v[f[:, 2]]
    return float(np.einsum("ij,ij->i", a, np.cross(b, c)).sum() / 6.0)


def solidify(v, f, min_faces=MIN_FACES_KEEP, joincomp=False):
    """逐连通体修复成实体。返回 {parts, dropped, stats}。"""
    v = np.asarray(v, dtype=np.float64)
    f = np.asarray(f, dtype=np.int64)
    grps = components(v, f)
    parts, dropped = [], 0
    for g in grps:
        fs = f[g]
        if len(fs) < min_faces:
            dropped += 1
            continue
        used = np.unique(fs)
        remap = -np.ones(len(v), dtype=np.int64)
        remap[used] = np.arange(len(used))
        cv, cf, st = repair_mesh(v[used], remap[fs], joincomp=joincomp)
        if len(cv) == 0 or len(cf) == 0 or st["after"].get("empty"):
            # MeshFix 对退化连通体会返回空网格（实测严岛鸟居的某个件）。
            # 记为丢弃而不是崩，也不要把空体当成修复成功。
            dropped += 1
            continue
        if st["after"]["open_edges"] == 0 and st["after"]["nonmanifold_edges"] == 0:
            st["watertight"] = True
        else:
            st["watertight"] = False
        st["faces_in"] = int(len(fs))
        parts.append({"verts": cv, "faces": cf, "stats": st})
    parts.sort(key=lambda p: -abs(p["stats"]["after"]["volume"]))
    return {"parts": parts, "components": len(grps), "dropped": dropped}
