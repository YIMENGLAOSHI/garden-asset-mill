#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""svg_snapshot.py — 把资产/机构画成**内联 SVG 快照**。

为什么是 SVG：客户只要静态快照，而且此前给 PNG/PDF/目录卡片都打不开。
SVG 是文本矢量，可直接嵌进对话里显示，不依赖任何看图软件，放大不糊。

画法依据：这批 sand3d 资产是**方块拼装低模**（实测每个子网格都是盒体），
因此按子网格包围盒面片渲染即是其真实外形，不是近似替代。
"""
from __future__ import annotations

import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from mill import geom  # noqa: E402

LIGHT = (-0.42, -0.66, 0.62)


def cam(az, el):
    ca, sa, ce, se = math.cos(az), math.sin(az), math.cos(el), math.sin(el)
    fwd = (-ca * ce, -sa * ce, -se)
    right = (-sa, ca, 0.0)
    up = (fwd[1] * right[2] - fwd[2] * right[1],
          fwd[2] * right[0] - fwd[0] * right[2],
          fwd[0] * right[1] - fwd[1] * right[0])
    return right, up, fwd


def box_corners(b):
    x0, y0, z0, x1, y1, z1 = b
    return [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
            (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]


FACES = [(4, 5, 6, 7), (0, 3, 2, 1), (0, 1, 5, 4), (2, 3, 7, 6), (1, 2, 6, 5), (0, 4, 7, 3)]


def scene_svg(bboxes, labels=None, w=430, h=300, az=-0.72, el=0.55, pad=18):
    """把若干盒体投影成等轴测 SVG 片段，返回 (svg_inner, meta)。"""
    if not bboxes:
        return "", {}
    allp = [p for b in bboxes for p in box_corners(b)]
    cx = (min(p[0] for p in allp) + max(p[0] for p in allp)) / 2.0
    cy = (min(p[1] for p in allp) + max(p[1] for p in allp)) / 2.0
    cz = (min(p[2] for p in allp) + max(p[2] for p in allp)) / 2.0
    span = max(max(p[0] for p in allp) - min(p[0] for p in allp),
               max(p[1] for p in allp) - min(p[1] for p in allp),
               max(p[2] for p in allp) - min(p[2] for p in allp)) or 1.0
    s = min(w - 2 * pad, h - 2 * pad) / span
    R, U, F = cam(az, el)

    def pr(p):
        dx, dy, dz = p[0] - cx, p[1] - cy, p[2] - cz
        return (w / 2 + (dx * R[0] + dy * R[1] + dz * R[2]) * s,
                h / 2 - (dx * U[0] + dy * U[1] + dz * U[2]) * s,
                dx * F[0] + dy * F[1] + dz * F[2])

    polys, ntri = [], 0
    for bi, b in enumerate(bboxes):
        cs = [pr(p) for p in box_corners(b)]
        for fi, f in enumerate(FACES):
            pts = [cs[i] for i in f]
            a, bb, c = pts[0], pts[1], pts[2]
            ux, uy, uz = bb[0] - a[0], bb[1] - a[1], bb[2] - a[2]
            vx, vy, vz = c[0] - a[0], c[1] - a[1], c[2] - a[2]
            # 用法向的投影深度差近似判可见性
            dep = sum(p[2] for p in pts) / 4.0
            nx = (uy * vz - uz * vy)
            nz = (ux * vy - uy * vx)
            if nz <= 0:
                continue
            lv = abs(0.5 * nx * LIGHT[0] + 0.5 * nz * LIGHT[2])
            shade = int(min(232, max(96, 110 + 150 * lv)))
            stroke = 70 if shade < 150 else 120
            col = "rgb(%d,%d,%d)" % (int(shade * 0.94), int(shade * 0.97), shade)
            pts_s = " ".join("%.1f,%.1f" % (p[0], p[1]) for p in pts)
            polys.append('<polygon points="%s" fill="%s" stroke="rgb(%d,%d,%d)" '
                         'stroke-width="0.7" stroke-linejoin="round"/>'
                         % (pts_s, col, stroke, stroke, stroke + 8))
            ntri += 1
    inner = "".join(polys)
    return inner, {"faces": ntri, "boxes": len(bboxes), "viewBox": "0 0 %d %d" % (w, h),
                   "w": w, "h": h}
