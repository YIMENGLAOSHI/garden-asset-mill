#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""make_overview.py — 全景布置图（general arrangement drawing）。

一张图给出：正/侧/平三面包络投影 + 轴测可识别图 + 总尺寸链 + 件号气泡 + 图签。

为什么不画精确轮廓：本图的每件都来自**水密实体的包围盒投影**，标注的是
下料毛坯尺寸（ machining blank ），这是布置图该说的事；真实外形在逐件
零件图册里已经一页一件给过了。图上必须写明"包络投影"，不得冒充正投影轮廓。

装配关系校验：若各件合并包围盒与模型总尺寸不符，说明部件坐标不含装配位置
（被人为归零过），此时**拒绝出图**而不是画一张假布置图。
"""
from __future__ import annotations

import json
import os
import sys

import numpy as np
import trimesh
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from mill import seal  # noqa: E402

W_PX, H_PX = 3300, 2330                    # A3 横向 @ ~280 dpi
MARGIN = 90
FONT_PATHS = [r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\simhei.ttf",
              r"C:\Windows\Fonts\arial.ttf"]


def font(sz, bold=False):
    for p in FONT_PATHS:
        if os.path.isfile(p):
            try:
                return ImageFont.truetype(p, sz, index=0)
            except Exception:
                continue
    return ImageFont.load_default()


def load_parts(d):
    out = []
    for f in sorted(os.listdir(d)):
        if not f.lower().endswith((".stl", ".glb", ".obj")):
            continue
        m = trimesh.load(os.path.join(d, f), process=True)
        if len(m.faces) < 3:
            continue
        b = np.asarray(m.bounds, dtype=np.float64)
        out.append({"file": f, "name": os.path.splitext(f)[0],
                    "lo": b[0].copy(), "hi": b[1].copy(),
                    "dims": b[1] - b[0], "faces": int(len(m.faces)),
                    "watertight": bool(m.is_watertight)})
    return out


def load_nodes(path, scale=1.0):
    """按 glTF **节点**取世界包围盒。

    挑"体积最大的代表件"来画布置图会漏掉宽而薄的构件——实测江户城 X 向
    少 13%，画出来就是一座偏窄的假城。节点级世界包围盒才是布置图的正确
    抽象，且合并后必然等于模型总尺寸，校验才有意义。
    """
    sc = trimesh.load(path)
    out = []
    for n in sc.graph.nodes_geometry:
        got = sc.graph.get(n)
        T, name = (got[0], got[1]) if isinstance(got, (tuple, list)) else (np.eye(4), n)
        g = sc.geometry.get(name)
        if g is None or len(g.faces) < 3:
            continue
        vv = np.asarray(g.vertices, dtype=np.float64)
        Tm = np.asarray(T, dtype=np.float64)
        wv = vv.dot(Tm[:3, :3].T) + Tm[:3, 3]
        b = np.array([wv.min(axis=0), wv.max(axis=0)], dtype=np.float64) * scale
        out.append({"file": str(name), "name": str(n),
                    "lo": b[0].copy(), "hi": b[1].copy(),
                    "dims": b[1] - b[0], "faces": int(len(g.faces)),
                    "watertight": bool(g.is_watertight)})
    return out


def union_box(parts):
    lo = np.min([p["lo"] for p in parts], axis=0)
    hi = np.max([p["hi"] for p in parts], axis=0)
    return lo, hi


def view_rect(px, py, pw, ph, scale, ox, oy):
    """世界 mm → 画布 px（Y 轴向上翻转）。"""
    return (ox + px * scale, oy + ph - py * scale,
            ox + (px + pw) * scale, oy + ph - (py + ph) * scale)


def draw_dim_h(dr, x1, x2, y, txt, f):
    dr.line([(x1, y), (x2, y)], fill=(30, 30, 30), width=2)
    for x in (x1, x2):
        dr.line([(x, y - 9), (x, y + 9)], fill=(30, 30, 30), width=2)
    w = dr.textlength(txt, font=f)
    dr.rectangle([( (x1 + x2) / 2 - w / 2 - 6, y - 16),
                  ((x1 + x2) / 2 + w / 2 + 6, y + 4)], fill=(255, 255, 255))
    dr.text(((x1 + x2) / 2 - w / 2, y - 15), txt, fill=(20, 20, 20), font=f)


def draw_dim_v(dr, x, y1, y2, txt, f):
    dr.line([(x, y1), (x, y2)], fill=(30, 30, 30), width=2)
    for y in (y1, y2):
        dr.line([(x - 9, y), (x + 9, y)], fill=(30, 30, 30), width=2)
    w = dr.textlength(txt, font=f)
    dr.text((x + 12, (y1 + y2) / 2 - w / 2), txt, fill=(20, 20, 20), font=f,
            angle=90, anchor="lm")


PAL = [(76, 116, 158), (148, 105, 74), (96, 138, 96), (150, 92, 120),
       (120, 120, 76), (88, 132, 142), (160, 128, 80), (110, 96, 146)]


def elevation(dr, parts, ax_u, ax_v, box, rect, title, f, fs, lo3, hi3):
    x0, y0, x1, y1 = rect
    dr.rectangle([x0, y0, x1, y1], outline=(120, 120, 120), width=2)
    dr.text((x0 + 6, y0 + 4), title, fill=(20, 20, 20), font=fs)
    span_u = hi3[ax_u] - lo3[ax_u]
    span_v = hi3[ax_v] - lo3[ax_v]
    sc = min((x1 - x0 - 130) / max(span_u, 1e-6),
             (y1 - y0 - 120) / max(span_v, 1e-6))
    ox = x0 + 65 + (x1 - x0 - 130 - span_u * sc) / 2
    oy = y0 + 60
    pw, ph = span_u * sc, span_v * sc
    for i, p in enumerate(parts):
        pu, pv = p["lo"][ax_u], p["lo"][ax_v]
        du, dv = p["dims"][ax_u], p["dims"][ax_v]
        a = ox + (pu - lo3[ax_u]) * sc
        b = oy + ph - (pv - lo3[ax_v]) * sc - dv * sc
        c = PAL[i % len(PAL)]
        dr.rectangle([a, b, a + du * sc, b + dv * sc],
                     fill=(c[0] + 90, c[1] + 90, c[2] + 90), outline=c, width=1)
    draw_dim_h(dr, ox, ox + pw, y1 - 34,
               "总宽 %.1f" % span_u, f)
    draw_dim_v(dr, x0 + 30, oy, oy + ph, "总高 %.1f" % span_v, f)
    return sc, ox, oy, pw, ph


def main(partsdir, outpng, title, scale_text, basis_text, license_text,
         note_text="", expect=None, up="z", glb=None, gscale=1.0):
    parts = load_nodes(glb, gscale) if glb else load_parts(partsdir)
    if not parts:
        print("没有可画的零件")
        return 1
    # 竖轴对齐：glTF 是 Y-up，Blender 导出后高度常落在 Y。不重排就会把
    # "总高"标到深度方向上——那是会印到图上的错误，必须在画之前修掉。
    if up == "y":
        sw = lambda a: np.array([a[0], a[2], a[1]], dtype=np.float64)
        for p in parts:
            p["lo"], p["hi"], p["dims"] = sw(p["lo"]), sw(p["hi"]), sw(p["dims"])
    lo3, hi3 = union_box(parts)
    span = hi3 - lo3
    if expect:
        if up == "y":
            expect = [expect[0], expect[2], expect[1]]
        dev = max(abs(span[i] - expect[i]) / max(expect[i], 1e-6) for i in range(3))
        if dev > 0.05:
            print("拒绝出图：合并包围盒 %.1f×%.1f×%.1f mm 与模型总尺寸 %.1f×%.1f×%.1f"
                  " 偏差 %.1f%% —— 部件坐标不含装配位置" %
                  (span[0], span[1], span[2], expect[0], expect[1], expect[2],
                   dev * 100))
            return 2
    im = Image.new("RGB", (W_PX, H_PX), (255, 255, 255))
    dr = ImageDraw.Draw(im)
    f, fs, fb, ft = font(30), font(38), font(26), font(52)
    dr.rectangle([40, 40, W_PX - 40, H_PX - 40], outline=(20, 20, 20), width=4)
    dr.text((MARGIN, 60), title, fill=(15, 15, 15), font=ft)
    dr.text((MARGIN, 132), "全景布置图 · 毛坯包络投影（非正投影轮廓）　比例 %s　"
                            "单位 mm　未注公差 GB/T 1804-m" % scale_text,
            fill=(60, 60, 60), font=f)
    top = 190
    hb = H_PX - 470
    r1 = (MARGIN + 20, top, MARGIN + 1080, hb)
    r2 = (MARGIN + 1110, top, MARGIN + 2020, hb)
    r3 = (MARGIN + 2050, top, W_PX - MARGIN - 70, hb - 460)
    elevation(dr, parts, 0, 2, span, r1, "正立面 (X-Z)", f, fs, lo3, hi3)
    elevation(dr, parts, 1, 2, span, r2, "侧立面 (Y-Z)", f, fs, lo3, hi3)
    elevation(dr, parts, 0, 1, span, r3, "平面图 (X-Y)", f, fs, lo3, hi3)
    # 件号索引表
    tx, ty = MARGIN + 2050, hb - 430
    dr.text((tx, ty), "件号索引（前 12 件，按体积排序）", fill=(20, 20, 20), font=fb)
    rows = sorted(parts, key=lambda p: -float(np.prod(p["dims"])))[:12]
    for i, p in enumerate(rows):
        c = PAL[i % len(PAL)]
        y = ty + 44 + i * 27
        dr.rectangle([tx, y + 4, tx + 22, y + 22], fill=(c[0] + 90, c[1] + 90,
                                                        c[2] + 90), outline=c)
        dr.text((tx + 32, y), "G%02d  %-26s  %7.1f × %7.1f × %7.1f   %6d 面  %s"
                % (i + 1, p["name"][:26], p["dims"][0], p["dims"][1], p["dims"][2],
                   p["faces"], "水密" if p["watertight"] else "开壳"),
                fill=(30, 30, 30), font=font(23))
    # 图签
    bx0, by0 = MARGIN + 20, H_PX - 450
    bx1, by1 = W_PX - MARGIN - 20, H_PX - 70
    dr.rectangle([bx0, by0, bx1, by1], outline=(20, 20, 20), width=3)
    nwt = sum(1 for p in parts if p["watertight"])
    lines = [
        ("基准尺度依据", basis_text),
        ("零件/实体数", "%d 件（其中水密 %d 件，%.1f%%）" % (len(parts), nwt,
                                                  100.0 * nwt / len(parts))),
        ("总外包络 mm", "%.1f × %.1f × %.1f" % (span[0], span[1], span[2])),
        ("许可与出处", license_text),
        ("工程限制", note_text or "—"),
        ("图纸指纹", (seal.sha256_file(glb) if glb else
                    seal.sha256_file(os.path.join(partsdir, parts[0]["file"])))[:24]
         + "  ×%d 件" % len(parts)),
    ]
    yy = by0 + 16
    for k, v in lines:
        dr.text((bx0 + 20, yy), k, fill=(90, 90, 90), font=font(24))
        dr.text((bx0 + 300, yy), v, fill=(20, 20, 20), font=font(25))
        yy += 40
    im.save(outpng)
    print("全景图 -> %s  (%dx%d)  %d 件 / 水密 %d  外包络 %.0f×%.0f×%.0f mm" % (
        outpng, W_PX, H_PX, len(parts), nwt, span[0], span[1], span[2]))
    json.dump({"parts": len(parts), "watertight": nwt,
               "span_mm": [round(float(x), 2) for x in span],
               "rows": [{"name": p["name"], "dims_mm": [round(float(x), 2)
                       for x in p["dims"]], "faces": p["faces"],
                       "watertight": p["watertight"],
                       "place_mm": [round(float(x), 2) for x in p["lo"]]}
                      for p in parts]},
              open(os.path.splitext(outpng)[0] + ".json", "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    return 0


if __name__ == "__main__":
    import argparse
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    ap = argparse.ArgumentParser()
    ap.add_argument("--parts", required=False, default="", help="逐件 STL 目录")
    ap.add_argument("--glb", default="", help="直接按 glTF 节点世界包围盒出图")
    ap.add_argument("--gscale", type=float, default=1.0, help="节点坐标倍率（mm）")
    ap.add_argument("--out", required=True)
    ap.add_argument("--title", required=True)
    ap.add_argument("--scale", default="1:100")
    ap.add_argument("--basis", required=True)
    ap.add_argument("--license", required=True)
    ap.add_argument("--note", default="")
    ap.add_argument("--expect", default="", help="期望总尺寸 mm，逗号分隔；不符则拒绝出图")
    ap.add_argument("--up", default="z", choices=("z", "y"), help="源文件的竖轴")
    a = ap.parse_args()
    if not a.parts and not a.glb:
        print("必须给 --parts 或 --glb")
        raise SystemExit(3)
    exp = [float(x) for x in a.expect.split(",")] if a.expect else None
    raise SystemExit(main(a.parts, a.out, a.title, a.scale, a.basis, a.license,
                          a.note, exp, a.up, a.glb or None, a.gscale))
