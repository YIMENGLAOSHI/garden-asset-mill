#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""make_city_pack.py — 把逐件 STL 装配体出成**一份**图册 PDF。

结构：封面（预览图 + 总尺寸 + 代级汇总）→ 装配清单（BOM）→ 每件一页 A3 零件图。
这是 C8 链的成品形态：.scad 一份，可加工图纸一册。
"""
from __future__ import annotations

import io
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))

from mill import formats, geom, render, seal                    # noqa: E402
from reportlab.lib import colors                                 # noqa: E402
from reportlab.pdfgen import canvas                              # noqa: E402
import make_mfg_pack as mmp                                      # noqa: E402

A3W, A3H = 1190.6, 841.9
FONT = mmp.FONT


def parts_from_dir(d):
    out = []
    for f in sorted(os.listdir(d)):
        if not f.lower().endswith(".stl"):
            continue
        path = os.path.join(d, f)
        src = formats.read_stl(path)
        mpu = src.get("meters_per_unit") or 0.001
        pts = [(x * mpu, y * mpu, z * mpu) for x, y, z in src["points"]]
        out.append((f, os.path.splitext(f)[0],
                    {"points": pts, "triangles": src["triangles"]}, path))
    return out


def hero_png(pts, tris, bb, path, w=760, h=520):
    vs = [render.render_view(w, h, pts, tris, bb, a, e)
          for a, e in ((-0.62, 0.30), (-1.05, 0.18))]
    buf, W, H = render.compose(vs, w, h, gap=10)
    render.write_png(path, W, H, buf)
    return path


def cover(c, title, total_mm, npart, grades, png, stamp):
    c.setFont(FONT, 26)
    c.drawString(46, A3H - 96, title)
    c.setFont(FONT, 11.5)
    c.drawString(46, A3H - 126,
                 "总尺寸 %.0f × %.0f × %.0f mm　|　零件 %d 件　|　模型指纹 %s"
                 % (total_mm[0], total_mm[1], total_mm[2], npart, stamp))
    c.drawImage(png, 46, 250, width=770, height=520, mask="auto")
    y = A3H - 176
    c.setFont(FONT, 12)
    c.drawString(850, y, "图纸代级汇总")
    y -= 22
    c.setFont(FONT, 10.5)
    for g in ("加工级", "复核级·尺寸需人工确认", "代理级·仅供示形", "示意级·开壳，仅外形包络尺寸",
              "示意级·无法重建校核"):
        if grades.get(g):
            bad = "加工" not in g
            c.setFillColor(colors.HexColor("#1b5e20" if not bad else "#b3261e"))
            c.drawString(850, y, "%-26s %d 件%s" % (g, grades[g],
                          "" if not bad else "　← 不可直接下料"))
            y -= 18
    c.setFillColor(colors.black)
    y -= 14
    for line in ("判定依据：每件按 S2 规则族重建后回量体积残差；",
                 "加工级 ≤2%，复核级 ≤10%，其余不得直接用于下料。",
                 "所有尺寸 basis=measured（源网格实测），未注公差 GB/T 1804-m。"):
        c.drawString(850, y, line)
        y -= 17
    c.showPage()


def bom(c, rows, names):
    c.setFont(FONT, 18)
    c.drawString(46, A3H - 80, "装 配 清 单")
    c.setFont(FONT, 10)
    xs = [46, 150, 300, 400, 470, 540, 640, 780, 900, 1040]
    hdr = ("件号", "名称", "长 mm", "宽 mm", "高 mm", "孔数", "水密", "代级", "残差", "材料")
    y = A3H - 112
    c.setFont(FONT, 11)
    for x, h in zip(xs, hdr):
        c.drawString(x, y, h)
    c.line(46, y - 8, A3W - 46, y - 8)
    c.setFont(FONT, 10)
    for r in rows:
        y -= 26
        if y < 60:
            c.showPage()
            c.setFont(FONT, 18)
            c.drawString(46, A3H - 80, "装 配 清 单（续）")
            y = A3H - 112
            c.setFont(FONT, 10)
        vals = (r["no"], r["name"][:18], "%.1f" % r["L"], "%.1f" % r["W"],
                "%.1f" % r["H"], str(len(r["holes"])), "是" if r["watertight"] else "否",
                r["grade"], "-" if r["residual"] is None else "%.2f%%" % (r["residual"] * 100),
                "待指定")
        c.setFillColor(colors.black if "加工" in r["grade"] else
                       colors.HexColor("#b3261e"))
        for x, v in zip(xs, vals):
            c.drawString(x, y, v)
    c.setFillColor(colors.black)
    c.showPage()


def build(stldir, outpdf, title, preview=None):
    # 装配体 STL 只用于封面预览与总尺寸，**不是**一件可下料的零件，
    # 混进 BOM 会让人照着它开一张根本不存在的料。
    skip = os.path.basename(preview).lower() if preview else None
    ps = [x for x in parts_from_dir(stldir)
          if not (skip and x[0].lower() == skip)]
    if not ps:
        print("目录里没有 STL")
        return 1
    c = canvas.Canvas(outpdf, pagesize=(A3W, A3H))
    recs, grades = [], {}
    for f, nm, m, path in ps:
        p = mmp.part_from_submesh(nm, m, len(recs) + 1, "待指定")
        p["src_sha256"] = seal.sha256_file(path)[:12]
        recs.append(p)
        grades[p["grade"]] = grades.get(p["grade"], 0) + 1
    # 预览与总尺寸
    allp = []
    off = 0
    for p in recs:
        off += 0
    if preview:
        s = formats.read_stl(preview)
        mpu = s.get("meters_per_unit") or 0.001
        pts = [(x * mpu, y * mpu, z * mpu) for x, y, z in s["points"]]
        bb = render._bbox(pts)
    else:
        pts = [q for p in recs for q in p["pts"]]
        bb = render._bbox(pts)
    total = ((bb[3] - bb[0]) * 1000, (bb[4] - bb[1]) * 1000, (bb[5] - bb[2]) * 1000)
    png = os.path.join(os.path.dirname(outpdf), "预览.png")
    hero_png(pts, s["triangles"] if preview else [], bb, png)
    stamp = seal.sha256_file(preview)[:12] if preview else "-"
    cover(c, title, total, len(recs), grades, png, stamp)
    bom(c, recs, [x[1] for x in ps])
    for i, p in enumerate(recs, 1):
        mmp.sheet(c, p, p["name"], i, len(recs), p["src_sha256"])
    c.save()
    print("图册 %d 页 -> %s" % (2 + len(recs), outpdf))
    print("代级:", grades)
    return 0


if __name__ == "__main__":
    import argparse
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    ap = argparse.ArgumentParser()
    ap.add_argument("--stldir", required=True)
    ap.add_argument("--preview", help="装配体 STL，用于封面预览与总尺寸")
    ap.add_argument("--out", required=True)
    ap.add_argument("--title", default="装配体加工图册")
    a = ap.parse_args()
    raise SystemExit(build(a.stldir, a.out, a.title, a.preview))
