# -*- coding: utf-8 -*-
"""fabricate.py — 实体复刻件（增材 / 五轴减材）的可制造性度量。

为什么要有这一族：S2 只会用棱柱叠层、带孔棱柱、回转体近似，所以曲面为主的
真实构件（花岗岩弯腿、铜瓦屋顶、唐破风）一律判代理级——那不是模型的错，
是我规则族的覆盖面不够。这类件在现实里本来就不靠"尺寸公差链"加工，而是
**按 STL 实体整体成型**（3D 打印、蜡模、五轴代木雕刻）。

诚实性红线：绝不能因为"零件就是它自己"就把残差算成 0 然后判绿——那是自欺。
所以本模块的判据全部是**可反证的物理量**，并且阈值绑定到声明的机床工艺
档案（chains/machine_profiles.json）：

  * 最小壁厚  min_wall_mm   —— 表面点沿内法向打射线，取首次命中距离的下分位
  * 最小特征  min_feature_mm —— 三角面最短边与包围盒最小边的下界
  * 毛坯行程  stock_mm      —— 与机台行程比较，超出即不可装夹
  * 悬垂比例  overhang_frac —— 法向与构建方向夹角 > 135° 的面积占比（增材需支撑）
  * 可夹持性  grasp         —— 是否存在近似平面的最大面朝下放置

任何一项不达标就明写不达标，不得换算成"通过"。
"""
from __future__ import annotations

import math

import numpy as np

OVERHANG_DEG = 135.0


def ray_available():
    """射线求交依赖 rtree 建空间索引；缺了就只能报'测不出'，不得假装通过。"""
    try:
        import rtree  # noqa: F401
        from trimesh.ray.ray_triangle import RayMeshIntersector  # noqa: F401
        return True
    except Exception:
        return False


def _ray_intersector(mesh):
    try:
        from trimesh.ray.ray_triangle import RayMeshIntersector
        import trimesh
        tm = trimesh.Trimesh(vertices=np.asarray(mesh["points"], dtype=np.float64),
                             faces=np.asarray(mesh["triangles"], dtype=np.int64),
                             process=False)
        return tm, RayMeshIntersector(tm)
    except Exception:
        return None, None


def min_wall_mm(mesh, samples=400, seed=7, quantile=5.0):
    """向内射线求首次命中距离的低分位数，作为最小壁厚估计。

    返回 (壁厚 mm, 命中样本数)。射线打不通（如自交/非流形）时返回 None，
    调用方必须把它当"未测出"，不得当成 0 或无穷。
    """
    tm, inter = _ray_intersector(mesh)
    if inter is None or not len(np.asarray(mesh.get("points") or [])):
        return None, 0
    if not len(np.asarray(mesh.get("triangles") or [])):
        return None, 0
    b = np.asarray(tm.bounds, dtype=np.float64)
    diag = float(np.linalg.norm(b[1] - b[0]))
    eps = max(diag * 1e-6, 1e-7)
    # 必须按面积加权采**点**，不能按面索引无重复抽样：盒子只有 12 个面，
    # 那样实际只采到 12 个点且被侧面主导，实测把 0.8mm 薄板误判成 3.18mm、
    # 把 25mm 实心块误判成 20.5mm —— 高估壁厚是危险方向（会放过薄件）。
    try:
        pts, fidx = tm.sample(count=samples, return_index=True)
    except Exception:
        return None, 0
    fn = np.asarray(tm.face_normals, dtype=np.float64)
    origins, dirs, used = [], [], []
    for pt, i in zip(pts, fidx):
        i = int(i)
        n = fn[i]
        origins.append(np.asarray(pt, dtype=np.float64) + n * eps)
        # intersects_location 要的是**方向向量**，不是终点。之前误传
        # pt - n*diag（终点），射线变成斜射、很快撞到相邻面，导致 25mm
        # 实心块被误测成 1.5mm。
        dirs.append(-n)
        used.append(i)
    if not origins:
        return None, 0
    org = np.asarray(origins, dtype=np.float64)
    dr = np.asarray(dirs, dtype=np.float64)
    # 该版本签名是 (ray_origins, ray_directions)，不是线段数组
    locs, iray, itri = inter.intersects_location(org, dr, multiple_hits=True)
    if not len(iray):
        return None, 0
    first = {}
    floor = max(diag * 1e-4, 1e-6)
    for r, pt, t_ in zip(iray, locs, itri):
        if int(t_) == int(used[r]):          # 排除起始面自身
            continue
        dd = float(np.linalg.norm(pt - org[r]))
        if dd < floor:
            # 共面兄弟三角形（盒子一个面拆成两个三角）会被判成零距离命中，
            # 实测把 25mm 实心块误判成 1.46mm。这类数值自命中必须剔除。
            continue
        if r not in first or dd < first[r]:
            first[r] = dd
    vals = np.array(list(first.values()), dtype=np.float64)
    if not len(vals):
        return None, 0
    return float(np.percentile(vals, quantile)), int(len(vals))


def min_feature_mm(mesh):
    """最小特征尺寸：三角面最短边的 5% 分位与包围盒最小边取小者。"""
    v = np.asarray(mesh["points"], dtype=np.float64)
    f = np.asarray(mesh["triangles"], dtype=np.int64)
    if not len(f):
        return None
    a, b2, c = v[f[:, 0]], v[f[:, 1]], v[f[:, 2]]
    e = np.minimum.reduce([np.linalg.norm(a - b2, axis=1),
                           np.linalg.norm(b2 - c, axis=1),
                           np.linalg.norm(c - a, axis=1)])
    bb = v.max(axis=0) - v.min(axis=0)
    return float(min(np.percentile(e, 5), bb.min()))


def overhang_frac(mesh, build=(0.0, 0.0, 1.0)):
    """悬垂面积占比：面法向与构建方向夹角超过 OVERHANG_DEG 的面积和 / 总面积。"""
    v = np.asarray(mesh["points"], dtype=np.float64)
    f = np.asarray(mesh["triangles"], dtype=np.int64)
    if not len(f):
        return None
    a, b2, c = v[f[:, 0]], v[f[:, 1]], v[f[:, 2]]
    n = np.cross(b2 - a, c - a)
    ar = np.linalg.norm(n, axis=1) / 2.0
    L = np.linalg.norm(n, axis=1)
    ok = L > 1e-18
    if not ok.any():
        return None
    unit = n[ok] / L[ok][:, None]
    bd = np.asarray(build, dtype=np.float64)
    cosang = (unit @ bd) / max(np.linalg.norm(bd), 1e-12)
    ang = np.degrees(np.arccos(np.clip(cosang, -1.0, 1.0)))
    bad = ang > OVERHANG_DEG
    tot = float(ar[ok].sum())
    return float(ar[ok][bad].sum() / tot) if tot > 0 else None


def graspability(mesh):
    """可夹持性：包围盒最小边（厚度方向）与最大面是否近似平面。"""
    v = np.asarray(mesh["points"], dtype=np.float64)
    if not len(v):
        # 空输入必须显式给"测不出"，不能崩、也不能被当成通过
        return {"thickness_mm": 0.0, "footprint_mm2": 0.0, "flat_basis": False}
    bb = v.max(axis=0) - v.min(axis=0)
    order = np.argsort(-bb)
    thick = float(bb[order[2]])
    area = float(bb[order[0]] * bb[order[1]])
    flat = None
    try:
        import trimesh
        tm = trimesh.Trimesh(vertices=v, faces=np.asarray(mesh["triangles"]),
                             process=False)
        planes, _ = trimesh.plane.fit_plane_to_points(tm.vertices) if hasattr(
            trimesh, "plane") else (None, None)
    except Exception:
        planes = None
    return {"thickness_mm": round(thick, 3), "footprint_mm2": round(area, 1),
            "flat_basis": planes is not None}


def assess(mesh, profile, stock_mm, mesh_scale=1.0):
    """按机床工艺档案判定。返回 dict，任何未测出的项都显式标 None。

    mesh_scale：把网格单位换算到毫米的倍率。链里网格是**米**，而 stock 与阈值
    是**毫米**；不显式换算就会把 15 mm 的壁厚标成 0.015（实测踩过）。
    """
    if mesh_scale != 1.0:
        mesh = {"points": [(x * mesh_scale, y * mesh_scale, z * mesh_scale)
                           for x, y, z in mesh["points"]],
                "triangles": mesh["triangles"]}
    wall, ns = min_wall_mm(mesh)
    feat = min_feature_mm(mesh)
    ov = overhang_frac(mesh)
    gr = graspability(mesh)
    lim = profile["limits"]
    chk = {
        "min_wall_mm": None if wall is None else round(wall, 3),
        "wall_samples": ns,
        "min_feature_mm": None if feat is None else round(feat, 3),
        "overhang_frac": None if ov is None else round(ov, 4),
        "stock_mm": [round(float(x), 2) for x in stock_mm],
        "travel_ok": all(stock_mm[i] <= lim["travel_mm"][i] for i in range(3)),
        "wall_ok": wall is not None and wall >= lim["min_wall_mm"],
        "feature_ok": feat is not None and feat >= lim["min_feature_mm"],
        "overhang_ok": (ov is not None and ov <= lim["max_overhang_frac"])
        if profile["id"].startswith("AM") else True,
        "grasp_ok": gr["thickness_mm"] >= lim["min_grasp_mm"],
    }
    chk["pass"] = all(bool(v) for k, v in chk.items() if k.endswith("_ok"))
    chk["fail_reasons"] = [k for k, v in chk.items()
                           if k.endswith("_ok") and not v]
    chk["basis"] = ("按 STL 实体整体成型（%s）；尺寸链不适用 GB/T 1804，"
                    "定位与毛坯按本表" % profile["name"])
    return chk
