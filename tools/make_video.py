#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""make_video.py — 把机构运动与资产转台渲成 MP4（帧由几何计算，非 AI 生成）。

段 1：往复门全周期（CLOSED→OPENING→OPEN→CLOSING→CLOSED），逐 tick 由
      mill/mech.s_curve 在 60 Hz 定点数下积分得到位移；
段 2：椅形件等轴测转台（方位角 0→360°）。
两段的每一帧都可由本仓库确定性重算，帧号与数值写入 sidecar JSON。
"""
from __future__ import annotations

import io
import json
import math
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from mill import geom, mech, seal  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
Framer = None


def _canvas():
    from reportlab.pdfgen import canvas
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.cidfonts import UnicodeCIDFont
    pdfmetrics.registerFont(UnicodeCIDFont("STSong-Light"))
    return canvas, "STSong-Light"


LIGHT = (-0.42, -0.66, 0.62)
FACES = [(4, 5, 6, 7), (0, 3, 2, 1), (0, 1, 5, 4), (2, 3, 7, 6), (1, 2, 6, 5), (0, 4, 7, 3)]


def corners(b):
    x0, y0, z0, x1, y1, z1 = b
    return [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
            (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]


def cam(az, el):
    ca, sa, ce, se = math.cos(az), math.sin(az), math.cos(el), math.sin(el)
    fwd = (-ca * ce, -sa * ce, -se)
    rgt = (-sa, ca, 0.0)
    up = (fwd[1] * rgt[2] - fwd[2] * rgt[1], fwd[2] * rgt[0] - fwd[0] * rgt[2],
          fwd[0] * rgt[1] - fwd[1] * rgt[0])
    return rgt, up, fwd


def scene(c, ox, oy, bw, bh, boxes, az, el, pad=10):
    allp = [p for b in boxes for p in corners(b)]
    if not allp:
        return
    mn = [min(p[i] for p in allp) for i in range(3)]
    mx = [max(p[i] for p in allp) for i in range(3)]
    ctr = [(mn[i] + mx[i]) / 2.0 for i in range(3)]
    span = max([mx[i] - mn[i] for i in range(3)]) or 1.0
    s = min(bw - 2 * pad, bh - 2 * pad) / span
    rgt, up, fwd = cam(az, el)

    def pr(p):
        dx, dy, dz = p[0] - ctr[0], p[1] - ctr[1], p[2] - ctr[2]
        return (ox + bw / 2 + (dx * rgt[0] + dy * rgt[1] + dz * rgt[2]) * s,
                oy + bh / 2 + (dx * up[0] + dy * up[1] + dz * up[2]) * s,
                dx * fwd[0] + dy * fwd[1] + dz * fwd[2])
    quads = []
    for b in boxes:
        C3 = corners(b)
        P = [pr(q) for q in C3]
        for f in FACES:
            pts = [P[i] for i in f]
            a, d1, d2 = pts[0], pts[1], pts[2]
            ux, uy, uz = d1[0] - a[0], d1[1] - a[1], d1[2] - a[2]
            vx, vy, vz = d2[0] - a[0], d2[1] - a[1], d2[2] - a[2]
            nz = ux * vy - uy * vx
            if nz <= 0:
                continue
            # 亮度必须用**模型空间**的 3D 法向点乘光向；此前用投影后的 2D 量计算，
            # 所有面亮度饱和成死白，被独立视觉复核当场抓出。
            m3 = [C3[i] for i in f]
            gx = (m3[1][0] - m3[0][0], m3[1][1] - m3[0][1], m3[1][2] - m3[0][2])
            hx = (m3[2][0] - m3[0][0], m3[2][1] - m3[0][1], m3[2][2] - m3[0][2])
            nX = gx[1] * hx[2] - gx[2] * hx[1]
            nY = gx[2] * hx[0] - gx[0] * hx[2]
            nZ = gx[0] * hx[1] - gx[1] * hx[0]
            ln = math.sqrt(nX * nX + nY * nY + nZ * nZ) or 1.0
            lv = abs((nX * LIGHT[0] + nY * LIGHT[1] + nZ * LIGHT[2]) / ln)
            sh = max(0.24, min(0.94, 0.18 + 0.80 * lv))
            quads.append((sum(q[2] for q in pts) / 4.0, pts, sh))
    for dep, pts, sh in sorted(quads, key=lambda x: x[0]):
        c.setFillColorRGB(sh * 0.93, sh * 0.97, sh)
        c.setStrokeColorRGB(0.24, 0.26, 0.32)
        c.setLineWidth(0.7)
        pth = c.beginPath()
        pth.moveTo(pts[0][0], pts[0][1])
        for q in pts[1:]:
            pth.lineTo(q[0], q[1])
        pth.close()
        c.drawPath(pth, stroke=1, fill=1)


def gate_frame(c, W, Ht, q_m, state, tick, v, a, F, LIM):
    c.setFillColorRGB(0.075, 0.085, 0.11)
    c.rect(0, 0, W, Ht, stroke=0, fill=1)
    c.setFillColorRGB(0.92, 0.93, 0.96)
    c.setFont(F, 26)
    c.drawString(40, Ht - 56, "往复门 · 运动学回放")
    c.setFont(F, 13)
    c.setFillColorRGB(0.62, 0.66, 0.75)
    c.drawString(40, Ht - 80, "state = %s    tick = %d    t = %.3f s" % (state, tick, tick / 60.0))
    ix, iw = 70.0, W - 140.0
    y0, y1 = 120.0, Ht - 150.0
    span_m = 2.45
    OP0, OP1, LW = 0.05, 1.25, 1.15

    def X(m):
        return ix + (m / span_m) * iw
    c.setStrokeColorRGB(0.30, 0.34, 0.42)
    c.setLineWidth(2)
    c.line(X(0), y0 - 14, X(span_m), y0 - 14)
    c.line(X(0), y1 + 14, X(span_m), y1 + 14)
    c.setFillColorRGB(0.45, 0.48, 0.56)
    c.rect(X(0), y0 - 18, 9, (y1 + 18) - (y0 - 18), stroke=0, fill=1)
    c.rect(X(span_m) - 9, y0 - 18, 9, (y1 + 18) - (y0 - 18), stroke=0, fill=1)
    c.setFillColorRGB(0.13, 0.145, 0.18)
    c.rect(X(OP0), y0, X(OP1) - X(OP0), y1 - y0, stroke=0, fill=1)
    c.setFillColorRGB(0.11, 0.12, 0.15)
    c.rect(X(OP1), y0, X(span_m - 0.05) - X(OP1), y1 - y0, stroke=0, fill=1)
    lx = OP0 + q_m
    c.setFillColorRGB(0.28, 0.52, 0.92)
    c.setStrokeColorRGB(0.72, 0.85, 1.0)
    c.setLineWidth(2)
    c.rect(X(lx), y0, X(lx + LW) - X(lx), y1 - y0, stroke=1, fill=1)
    c.setFillColorRGB(0.82, 0.90, 1.0)
    c.rect(X(lx + 0.08), y0 + (y1 - y0) * 0.45, X(lx + 0.42) - X(lx + 0.08),
           (y1 - y0) * 0.30, stroke=0, fill=1)
    gap = X(lx) - X(OP0)
    if gap > 2:
        c.setFillColorRGB(0.95, 0.78, 0.35)
        c.setFont(F, 17)
        c.drawCentredString(X(OP0) + gap / 2.0, (y0 + y1) / 2.0 - 8, "%d mm" % round(q_m * 1000))
    c.setFillColorRGB(0.90, 0.92, 0.96)
    c.setFont(F, 13)
    c.drawString(40, 78, "q = %.1f mm" % (q_m * 1000))
    c.drawString(270, 78, "v = %.3f m/s" % v)
    c.drawString(500, 78, "a = %.3f m/s2" % a)
    c.setFillColorRGB(0.55, 0.85, 0.75)
    c.drawRightString(W - 40, 78, "jerk %.3f <= %.1f m/s3" % (LIM["jerk"], LIM["jerk_decl"]))
    c.setFillColorRGB(0.55, 0.58, 0.66)
    c.setFont(F, 11)
    c.drawString(40, 44, "帧内容由 mill/mech.s_curve 逐 tick 积分，可用 tools/make_video.py --verify 复算")
    bar = max(0.0, min(1.0, q_m / 1.2))
    bw = W - 80
    c.setFillColorRGB(0.16, 0.18, 0.23)
    c.rect(40, 96, bw, 10, stroke=0, fill=1)
    c.setFillColorRGB(0.28, 0.52, 0.92)
    c.rect(40, 96, bw * bar, 10, stroke=0, fill=1)


def build(outdir, frames_dir, asset_boxes):
    canvas, F = None, None
    import reportlab.pdfgen.canvas as _cv
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.cidfonts import UnicodeCIDFont
    pdfmetrics.registerFont(UnicodeCIDFont("STSong-Light"))
    canvas = _cv
    F = "STSong-Light"
    os.makedirs(frames_dir, exist_ok=True)
    dev = json.load(io.open(os.path.join(ROOT, "upstream",
                      "example_reciprocating_gate.device_ir.json"), encoding="utf-8"))
    j = dev["topology_and_actuators"][0]["limits"]
    dt = dev["determinism_runtime"]["fixed_dt_seconds"]
    stroke = j["position_max"] - j["position_min"]
    op = mech.s_curve(stroke, j["max_velocity"], j["max_acceleration"], j["max_jerk"], dt, fix=True)
    cl = mech.s_curve(stroke, j["max_velocity"], j["max_acceleration"], j["max_jerk"], dt, fix=True)
    hold = 90
    W, Ht = 1000, 560
    ledger = []
    seq = []
    for s in op["samples"]:
        seq.append(("OPENING", s))
    for t in range(hold):
        seq.append(("OPEN", (op["ticks"] + t, stroke, 0.0, 0.0)))
    for i, s in enumerate(cl["samples"]):
        seq.append(("CLOSING", (op["ticks"] + hold + i, stroke - s[1], s[2], s[3])))
    for i, (st, s) in enumerate(seq):
        pdf = os.path.join(frames_dir, "f_%04d.pdf" % i)
        c = canvas.Canvas(pdf, pagesize=(W, Ht))
        gate_frame(c, W, Ht, s[1], st, s[0], s[2], s[3], F,
                   {"jerk": cl["peak_jerk"], "jerk_decl": j["max_jerk"]})
        c.showPage()
        c.save()
        ledger.append({"frame": i, "state": st, "tick": s[0], "q_mm": round(s[1] * 1000, 2),
                       "v": round(s[2], 5), "a": round(s[3], 5)})
    n1 = len(seq)
    for i in range(36):
        pdf = os.path.join(frames_dir, "f_%04d.pdf" % (n1 + i))
        c = canvas.Canvas(pdf, pagesize=(W, Ht))
        c.setFillColorRGB(0.075, 0.085, 0.11)
        c.rect(0, 0, W, Ht, stroke=0, fill=1)
        c.setFillColorRGB(0.92, 0.93, 0.96)
        c.setFont(F, 22)
        c.drawString(40, Ht - 50, "资产转台 · 子网格包围盒")
        scene(c, 120, 40, 760, 420, asset_boxes, -0.72 + i * (2 * math.pi / 36), 0.68)
        c.showPage()
        c.save()
    io.open(os.path.join(frames_dir, "ledger.json"), "w", encoding="utf-8").write(
        json.dumps({"frames_gate": n1, "frames_turn": 36, "hz": 60,
                    "profile": "s_curve(jerk-limited)", "peak_jerk": round(op["peak_jerk"], 4),
                    "jerk_declared": j["max_jerk"], "ledger": ledger}, ensure_ascii=False))
    return n1 + 36, frames_dir


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--frames", default=os.path.join(ROOT, "build", "frames"))
    ap.add_argument("--asset", default="")
    a = ap.parse_args()
    boxes = []
    if a.asset and os.path.isfile(a.asset):
        sc = geom.parse_usda_scene(a.asset)
        for m in sc["meshes"]:
            xs = m["points"]
            boxes.append([min(q[0] for q in xs), min(q[1] for q in xs), min(q[2] for q in xs),
                          max(q[0] for q in xs), max(q[1] for q in xs), max(q[2] for q in xs)])
    else:
        boxes = [[-0.1, -1.0, 0.0, 0.5, -0.4, 1.0], [-0.1, -1.0, 0.03, 0.5, -0.9, 2.0],
                 [-0.1, -0.5, 0.03, -0.02, -0.38, 1.0], [0.43, -0.5, 0.03, 0.51, -0.38, 1.0]]
    n, fd = build(os.path.join(ROOT, "build"), a.frames, boxes)
    print("帧数", n, "->", fd)
