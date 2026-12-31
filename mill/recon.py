# -*- coding: utf-8 -*-
"""recon.py — S2 参数化重建与残差度量。

设计约束（写死在这里，不靠人自觉）：
  * LLM 只能产出 PartSpec，且每个尺寸必须带 basis。
  * basis 三值：measured（几何实测）/ standard（标准件或规范表）/ inferred（推断）。
  * 含 inferred 的尺寸在图纸上以括号显示，且**不得**标注公差 —— 由 draw.py 强制。
  * 重建是否“成功”不由提案者声明，由 measure_residual() 的数值门禁判定。
"""
from __future__ import annotations

import math

BASIS = ("measured", "standard", "inferred")
# 残差阈值：棱柱类零件重建后，体积相对误差与顶点到实体最大距离。
VOL_REL_MAX = 0.02          # 2 %
HAUSDORFF_MAX_M = 2e-3      # 2 mm
G2_RESIDUAL_LIMITS = {"volume_rel_max": VOL_REL_MAX, "hausdorff_max_m": HAUSDORFF_MAX_M}


def _r(v, nd=6):
    return round(v, nd)


class Dim:
    """一个带出处的尺寸。"""

    __slots__ = ("value_mm", "basis", "source")

    def __init__(self, value_mm: float, basis: str, source: str):
        if basis not in BASIS:
            raise ValueError("basis 必须是 %s，收到 %r" % (BASIS, basis))
        if not isinstance(value_mm, (int, float)) or value_mm != value_mm:
            raise ValueError("尺寸必须是有限数，收到 %r" % (value_mm,))
        self.value_mm = float(value_mm)
        self.basis = basis
        self.source = source          # 可反查的字段路径，供 G4 使用

    @property
    def toleranced(self) -> bool:
        """推断值不做公差尺寸。"""
        return self.basis in ("measured", "standard")

    def label(self) -> str:
        v = ("%g" % round(self.value_mm, 1))
        return "(%s)" % v if not self.toleranced else v


class PartSpec:
    """参数化零件（本切片覆盖长方体与圆柱，够表达机械连接件）。"""

    def __init__(self, part_id, name, shape, dims, material, process, note=""):
        self.part_id = part_id
        self.name = name
        self.shape = shape                      # "box" | "cylinder"
        self.dims = dims                        # {"L": Dim, "W": Dim, "T": Dim} 或 {"D","L"}
        self.material = material
        self.process = process
        self.note = note
        self.holes = []                         # [{"d":Dim,"pitch":Dim,"n":int,"std":str}]

    @property
    def basis_worst(self) -> str:
        order = {"measured": 0, "standard": 1, "inferred": 2}
        vals = [d.basis for d in self.dims.values()]
        vals += [d.basis for h in self.holes for d in h.values() if isinstance(d, Dim)]
        return max(vals, key=lambda b: order[b]) if vals else "inferred"


def fit_prismatic_boxes(mesh: dict, ztol: float = 1e-5) -> list:
    """按 Z 平面分层，每层取 XY 包围盒 -> 长方体序列（棱柱叠层重建）。

    这是**有适用域的算法**，不是通用重建：非棱柱件会由 residual 暴露出来。
    """
    pts = mesh["points"]
    zs = sorted({p[2] for p in pts})
    lvl = [zs[0]]
    for z in zs[1:]:
        if z - lvl[-1] > ztol:
            lvl.append(z)
    boxes = []
    for a, b in zip(lvl, lvl[1:]):
        # 半开区间 (a, b]：切平面上的顶点属于**下层实体的顶面**，
        # 两端闭区间会让上层 slab 的包围盒吃进下层的整块 XY 轮廓，
        # 于是「小板+窄筋」被拟合成两块满尺寸板（实测残差 295%）。
        s = [q for q in pts if a < q[2] <= b + ztol]
        if len(s) < 3:
            s = [q for q in pts if a - ztol <= q[2] <= b + ztol]
        if len(s) < 3:
            continue
        x0 = min(p[0] for p in s)
        x1 = max(p[0] for p in s)
        y0 = min(p[1] for p in s)
        y1 = max(p[1] for p in s)
        if (x1 - x0) <= 0 or (y1 - y0) <= 0 or (b - a) <= 0:
            continue
        boxes.append({"x0": x0, "y0": y0, "z0": a, "x1": x1, "y1": y1, "z1": b})
    return boxes


def _box_vol(b) -> float:
    return (b["x1"] - b["x0"]) * (b["y1"] - b["y0"]) * (b["z1"] - b["z0"])


def _pt_box_dist(p, b) -> float:
    """点到长方体表面的距离（在体内部为 0）。"""
    dx = max(b["x0"] - p[0], 0.0, p[0] - b["x1"])
    dy = max(b["y0"] - p[1], 0.0, p[1] - b["y1"])
    dz = max(b["z0"] - p[2], 0.0, p[2] - b["z1"])
    if dx == dy == dz == 0.0:
        # 在内部：到最近面的距离
        return min(min(abs(p[0] - b["x0"]), abs(b["x1"] - p[0])),
                   min(abs(p[1] - b["y0"]), abs(b["y1"] - p[1])),
                   min(abs(p[2] - b["z0"]), abs(b["z1"] - p[2])))
    return math.sqrt(dx * dx + dy * dy + dz * dz)


def _hole_vol_m3(boxes, holes_):
    """孔只在其 z 区间与某叠层相交的那段计入体积，避免把不存在的孔也算掉。"""
    import math
    tot = 0.0
    for h in holes_:
        r = h["radius_m"]
        ai = "XYZ".index(h["axis"])
        for b in boxes:
            lo = max(h["z0"], b["z0"])
            hi = min(h["z1"], b["z1"])
            if hi - lo <= 0:
                continue
            # 圆心必须落在该叠层的截面内，否则孔不属于这块
            cx, cy = h["center"]
            if ai == 2 and not (b["x0"] - 1e-9 <= cx <= b["x1"] + 1e-9
                                and b["y0"] - 1e-9 <= cy <= b["y1"] + 1e-9):
                continue
            tot += math.pi * r * r * (hi - lo)
    return tot


def measure_residual(mesh: dict, boxes: list, sample: int = 4000, holes_: list = None) -> dict:
    """重建实体 vs 原网格的双向残差。全量点在大规模网格上按等距抽样并如实标注。"""
    from mill.geom import signed_volume
    pts = mesh["points"]
    step = max(1, len(pts) // sample)
    sampled = step > 1
    sub = pts[::step]

    vm = abs(signed_volume(pts, mesh["triangles"]))
    vb = sum(_box_vol(b) for b in boxes)
    hv = _hole_vol_m3(boxes, holes_ or [])
    vb_net = vb - hv
    def _rel(v):
        return abs(v - vm) / vm if vm > 1e-18 else (0.0 if v < 1e-18 else 1.0)
    vol_rel_solid = _rel(vb)
    vol_rel = _rel(vb_net)          # 采用"外轮廓减孔"的净体积作为判据

    d_out = max([min([_pt_box_dist(p, b) for b in boxes], default=float("inf"))
                 for p in sub], default=0.0)
    # 低估由 d_out 抓，高估由 vol_rel 抓（叠层包围盒只会包住原网格，不会内缩）。
    return {
        "volume_mesh_m3": vm, "volume_boxes_m3": vb,
        "volume_holes_m3": hv, "volume_boxes_net_m3": vb_net,
        "volume_rel": vol_rel, "volume_rel_solid_no_holes": vol_rel_solid,
        "holes_used": len(holes_ or []),
        "hausdorff_mesh_to_boxes_m": d_out,
        "box_count": len(boxes),
        "sampled_vertices": sampled, "vertices_used": len(sub),
        "pass_volume": vol_rel <= VOL_REL_MAX,
        "pass_surface": d_out <= HAUSDORFF_MAX_M,
    }


def g2_reconstruction(residual: dict) -> dict:
    """G2 残差子门。schema 子门见 gates.py。"""
    ok = residual["pass_volume"] and residual["pass_surface"]
    why = []
    if not residual["pass_volume"]:
        why.append("体积相对残差 %.4f > %.4f" % (residual["volume_rel"], VOL_REL_MAX))
    if not residual["pass_surface"]:
        why.append("顶点到重建实体最大偏离 %.2e m > %.2e m"
                   % (residual["hausdorff_mesh_to_boxes_m"], HAUSDORFF_MAX_M))
    return {"id": "G2-residual", "pass": ok, "reasons": why, "limits": G2_RESIDUAL_LIMITS,
            "measured": {k: residual[k] for k in
                         ("volume_rel", "hausdorff_mesh_to_boxes_m", "box_count")}}
