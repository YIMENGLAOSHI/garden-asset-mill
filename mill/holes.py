# -*- coding: utf-8 -*-
"""holes.py — 从三角网里检出圆柱孔（S2 规则族扩展的几何基础）。

可判定路径（不靠猜）：
  1. 孔壁面的法向**不贴坐标轴**；棱柱外表面的法向贴轴。按此把面分成两组。
  2. 非贴轴面按顶点连通性聚类，每簇候选一个孔。
  3. 每簇求坐标范围：跨度最大的轴即孔轴；另两轴的均值即圆心。
  4. 用"到圆心距离"的变异系数判定是否真是圆柱：CV <= 0.05 才算，否则弃用该簇。
  5. 深度 = 孔轴方向上的簇跨度，与零件厚度比对给出通孔/盲孔结论。

第 4 步是关键：少了它，把倒角/圆角误判成孔，图纸上就会出现一个根本不存在的 Ø。
"""
from __future__ import annotations

import math


def _normals(mesh):
    pts = mesh["points"]
    out = []
    for a, b, c in mesh["triangles"]:
        p0, p1, p2 = pts[a], pts[b], pts[c]
        ux, uy, uz = (q - r for q, r in zip(p1, p0))
        vx, vy, vz = (q - r for q, r in zip(p2, p0))
        nx, ny, nz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
        n = math.sqrt(nx * nx + ny * ny + nz * nz)
        out.append((nx / n, ny / n, nz / n) if n > 1e-18 else None)
    return out


def split_faces(mesh, axis_tol=0.999):
    ns = _normals(mesh)
    axi, tube = [], []
    for i, t in enumerate(mesh["triangles"]):
        n = ns[i]
        if n is None:
            continue
        if max(abs(n[0]), abs(n[1]), abs(n[2])) >= axis_tol:
            axi.append(i)
        else:
            tube.append(i)
    return axi, tube


def cluster_tube(mesh, tube_idx):
    """按顶点连通性聚类非贴轴面。"""
    parent = {}

    def find(x):
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[ra] = rb

    pts = mesh["points"]
    for i in tube_idx:
        t = mesh["triangles"][i]
        for v in t:
            find(v)
        union(t[0], t[1])
        union(t[1], t[2])
    groups = {}
    for i in tube_idx:
        t = mesh["triangles"][i]
        groups.setdefault(find(t[0]), []).append(i)
    return list(groups.values())


def fit_cylinder(mesh, faces, min_cv_faces=6):
    """把一个面簇拟合为圆柱，返回 None 表示不是圆柱（倒角/圆角等）。"""
    pts = mesh["points"]
    vs = sorted({v for i in faces for v in mesh["triangles"][i]})
    if len(vs) < min_cv_faces:
        return None
    co = [[pts[v][0], pts[v][1], pts[v][2]] for v in vs]
    rng = [max(c[k] for c in co) - min(c[k] for c in co) for k in range(3)]
    axis = max(range(3), key=lambda k: rng[k])
    if rng[axis] <= 1e-9:
        return None                       # 没有深度就不是孔
    o1, o2 = [k for k in range(3) if k != axis]
    cx = sum(c[o1] for c in co) / len(co)
    cy = sum(c[o2] for c in co) / len(co)
    rad = [math.hypot(c[o1] - cx, c[o2] - cy) for c in co]
    if not rad:
        return None
    mean_r = sum(rad) / len(rad)
    if mean_r <= 1e-9:
        return None
    var = sum((r - mean_r) ** 2 for r in rad) / len(rad)
    cv = math.sqrt(var) / mean_r
    if cv > 0.05:                         # 圆度不足：不是孔（倒角、圆角、自由曲面）
        return None
    lo = min(c[axis] for c in co)
    hi = max(c[axis] for c in co)
    return {"axis": "XYZ"[axis], "center": [cx, cy], "radius_m": mean_r,
            "z0": lo, "z1": hi, "depth_m": hi - lo, "circle_cv": cv,
            "faces": len(faces), "verts": len(vs)}


def detect(mesh, bbox, through_tol=0.02):
    """返回检出孔列表（米）。bbox 为 (x0,y0,z0,x1,y1,z1)。"""
    _, tube = split_faces(mesh)
    if not tube:
        return []
    thick = [bbox[3] - bbox[0], bbox[4] - bbox[1], bbox[5] - bbox[2]]
    out = []
    for grp in cluster_tube(mesh, tube):
        cyl = fit_cylinder(mesh, grp)
        if not cyl:
            continue
        ai = "XYZ".index(cyl["axis"])
        cyl["through"] = cyl["depth_m"] >= thick[ai] * (1.0 - through_tol)
        cyl["hole_id"] = "H%d" % (len(out) + 1)
        out.append(cyl)
    # 半径过小的（<0.2 mm）当噪声丢掉，避免图纸上出现无意义微孔
    return [h for h in out if h["radius_m"] * 1000.0 >= 0.2]
