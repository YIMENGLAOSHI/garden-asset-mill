#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""make_key_plan.py — 索引图套（GP-00…GP-04）。

规矩来自 chains/drawing_conventions.json：图号是全链唯一主键，索引图、
零件图、DXF、明细表四处必须一致。本工具负责前两者与明细表，零件图的图号
由 make_mfg_pack --codes 写入。

可读性取舍：158 件全打气泡一定糊成一团。所以
  * GP-01/02 用「层×类别」聚合气泡（约 20-30 个），标数量与明细表区间；
  * GP-03 按层分格，每格只画该层的件，图号尾号直接写进构件矩形；
  * GP-04 给全量明细。
"""
from __future__ import annotations

import json
import math
import os
import re
import sys

import numpy as np
import trimesh
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from mill import seal  # noqa: E402

with open(os.path.join(ROOT, "chains", "drawing_conventions.json"),
          encoding="utf-8") as _fh:
    CONV = json.load(_fh)
FONTS = [r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\simhei.ttf"]
FP = [24, 30, 40, 54, 72, 96, 128]
ENG = {"I": 1, "V": 2, "S": 3, "M": 4, "L": 5, "H": 6, "T": 7, "B": 8, "D": 9}


def font(i):
    return ImageFont.truetype(FONTS[0], FP[min(i, len(FP) - 1)], index=0)


CAT_COLOR = {"IS": (120, 110, 96), "WL": (76, 116, 158), "CR": (96, 138, 96),
             "TB": (168, 124, 62), "FS": (140, 96, 140), "FN": (88, 132, 142),
             "RO": (176, 128, 40), "OT": (128, 128, 128)}
CAT_CN = {k: v["cn"] for k, v in CONV["category_codes"].items()}
_FALLBACK = [(120, 110, 96), (76, 116, 158), (96, 138, 96), (168, 124, 62),
             (140, 96, 140), (88, 132, 142), (176, 128, 40), (104, 128, 96)]


def cat_color(cat):
    return CAT_COLOR.get(cat) or _FALLBACK[sum(map(ord, cat)) % len(_FALLBACK)]
LV_CN = CONV["level_meaning"]
W, H = 3300, 2330


def new(title, code, sheet_no, total, proj, scale, basis, note=""):
    im = Image.new("RGB", (W, H), (255, 255, 255))
    dr = ImageDraw.Draw(im)
    dr.rectangle([36, 36, W - 36, H - 36], outline=(20, 20, 20), width=4)
    dr.rectangle([36, 36, W - 36, 150], outline=(20, 20, 20), width=3)
    dr.text((70, 52), title, fill=(15, 15, 15), font=font(2))
    sub = "索引图套 · 第一角投影（GB/T 14692）　单位 mm　未注公差 GB/T 1804-m"
    dr.text((70, 106), sub, fill=(70, 70, 70), font=font(0))
    if note:
        dr.text((70, 132), note, fill=(150, 40, 40), font=font(0))
    title_block(dr, code, title, sheet_no, total, proj, scale, basis)
    return im, dr


def title_block(dr, code, name, sheet_no, total, proj, scale, basis):
    x0, y0 = 2050, H - 300
    x1, y1 = W - 36, H - 36
    dr.rectangle([x0, y0, x1, y1], outline=(20, 20, 20), width=3)
    for i in range(1, 5):
        dr.line([(x0, y0 + i * 53), (x1, y0 + i * 53)], fill=(20, 20, 20), width=1)
    dr.line([(x0 + 300, y0), (x0 + 300, y1)], fill=(20, 20, 20), width=1)
    rows = [("工程名称", proj), ("图号", code), ("图名", name),
            ("比例 / 依据", "%s　%s" % (scale, basis)),
            ("页次", "%d / %d　生成 %s" % (sheet_no, total,
                                     time_stub()))]
    for i, (k, v) in enumerate(rows):
        y = y0 + i * 53
        dr.text((x0 + 14, y + 14), k, fill=(95, 95, 95), font=font(0))
        dr.text((x0 + 320, y + 14), v[:56], fill=(18, 18, 18), font=font(0))


def time_stub():
    return "2026-12-31"


def balloon(dr, cx, cy, txt, r=27, col=(20, 20, 20)):
    dr.ellipse([cx - r, cy - r, cx + r, cy + r], outline=col, width=3,
               fill=(255, 255, 255))
    tw = dr.textlength(txt, font=font(0))
    dr.text((cx - tw / 2, cy - 15), txt, fill=col, font=font(0))


def leader(dr, x1, y1, x2, y2, col=(40, 40, 40)):
    dr.line([(x1, y1), (x2, y2)], fill=col, width=2)
    dr.ellipse([x2 - 5, y2 - 5, x2 + 5, y2 + 5], fill=col)


def scalebar(dr, x, y, mm_per_px, label_mm):
    px = label_mm * mm_per_px
    dr.rectangle([x, y, x + px, y + 12], outline=(20, 20, 20), width=2,
                 fill=(20, 20, 20))
    dr.rectangle([x, y, x + px / 2, y + 12], fill=(255, 255, 255),
                 outline=(20, 20, 20), width=2)
    dr.text((x, y + 18), "0", fill=(20, 20, 20), font=font(0))
    dr.text((x + px - dr.textlength(str(int(label_mm)), font=font(0)), y + 18),
            "%d mm" % int(label_mm), fill=(20, 20, 20), font=font(0))


def load_items(partsdir, namemap=None):
    items = []
    nm = namemap or {}
    for f in sorted(os.listdir(partsdir)):
        if not f.lower().endswith(".stl"):
            continue
        m = trimesh.load(os.path.join(partsdir, f), process=False)
        if len(m.faces) < 3:
            continue
        b = np.asarray(m.bounds, dtype=np.float64)
        raw = nm.get(f, os.path.splitext(f)[0])
        lvl, cat = parse_code(raw)
        lvl_basis = "source" if lvl != "XX" else ""
        items.append({"file": f, "node": raw, "lvl": lvl, "lvl_basis": lvl_basis,
                      "cat0": cat,
                      "lo": b[0], "hi": b[1], "c": (b[0] + b[1]) / 2.0,
                      "dims": b[1] - b[0],
                      "wt": bool(trimesh.load(os.path.join(partsdir, f),
                                             process=True).is_watertight)})
    return items


def form_code(dims):
    """源命名无语义时按几何形态给类别码（结果须标 basis=inferred_form）。"""
    d = sorted([float(x) for x in dims], reverse=True)
    if d[0] <= 0:
        return "DEC"
    if d[2] < 2.5:
        return "DEC"
    if d[0] > 2.2 * d[1] and d[1] > 2.2 * d[2]:
        return "ROD"
    if d[2] < 0.20 * d[0]:
        return "PLT"
    if abs(d[0] - d[1]) < 0.12 * d[0] and d[1] > 1.25 * d[2]:
        return "CYL"
    if d[2] > 0.55 * d[0]:
        return "BLK"
    return "CUR"


def classify(name, project):
    """类别码优先来自源命名的词元表；查不到返回 None 交给 form_code。"""
    low = str(name).lower()
    for ck, words in CONV.get("project_category_tokens", {}).get(project, {}).items():
        for w in words:
            if w and w.lower() in low:
                return ck
    for ck, cv in CONV["category_codes"].items():
        tk = cv.get("token", "")
        if tk and not tk.startswith("~form:") and tk.lower() in low:
            return ck
    return None


def infer_z_bands(items, max_bands=8):
    """源无层码时按标高中心聚类成带（推断，必须在图签声明）。"""
    zs = sorted(float(it["c"][2]) for it in items)
    span = max(zs[-1] - zs[0], 1e-6)
    cuts, prev = [], zs[0]
    for z in zs[1:]:
        if z - prev > span / (max_bands * 1.6):
            cuts.append(prev + (z - prev) / 2.0)
            if len(cuts) >= max_bands - 1:
                break
        prev = z
    edges = [float("-inf")] + cuts + [float("inf")]
    for it in items:
        z = float(it["c"][2])
        n = sum(1 for e in edges[1:-1] if z >= e)
        it["lvl"] = "Z%d" % (n + 1)
        it["lvl_basis"] = "inferred_z"
    return len(edges) - 2


def parse_code(name):
    m = re.match(r"^\s*(0[0-6]|B1|F[1-5])[^\w]*", name)
    lvl = m.group(1) if m else "XX"
    low = name.lower()
    for ck, cv in CONV["category_codes"].items():
        if cv["token"] != "*" and cv["token"].lower() in low:
            return lvl, ck
    return lvl, "OT"


def assign_numbers(items, project):
    if all(it["lvl"] == "XX" for it in items):
        infer_z_bands(items)
    else:
        for it in items:
            it.setdefault("lvl_basis", "source")
    for it in items:
        c = classify(it["node"], project)
        if c:
            it["cat"], it["cat_basis"] = c, "source"
        else:
            it["cat"], it["cat_basis"] = form_code(it["dims"]), "inferred_form"
    seq = {}
    for it in sorted(items, key=lambda x: (x["lvl"], x["cat"], -float(np.prod(x["dims"])))):
        key = (it["lvl"], it["cat"])
        seq[key] = seq.get(key, 0) + 1
        it["code"] = "%s-%s%s-%02d" % (project, it["lvl"], it["cat"], seq[key])
    return items


def project_elev(items, ax_u, ax_v, rect, pad=170):
    x0, y0, x1, y1 = rect
    lo = np.min([it["lo"] for it in items], axis=0)
    hi = np.max([it["hi"] for it in items], axis=0)
    su, sv = hi[ax_u] - lo[ax_u], hi[ax_v] - lo[ax_v]
    sc = min((x1 - x0 - 2 * pad) / max(su, 1e-6),
             (y1 - y0 - 130) / max(sv, 1e-6))
    ox = x0 + pad + ((x1 - x0 - 2 * pad) - su * sc) / 2
    oy = y0 + 60 + ((y1 - y0 - 130) - sv * sc) / 2
    return (lambda p: (ox + (p[ax_u] - lo[ax_u]) * sc,
                       oy + sv * sc - (p[ax_v] - lo[ax_v]) * sc)), sc, lo, hi


def gp_elev(items, out, proj, scale, basis, which, sheet_no, total, note=""):
    ax_u, ax_v, vname = (0, 2, "正立面 (X-Z)") if which == "front" else (1, 2, "侧立面 (Y-Z)")
    im, dr = new("%s　%s 构件布置与图号索引" % (proj, vname),
                 "GP-0%s" % (1 if which == "front" else 2), sheet_no, total,
                 proj, scale, basis, note)
    rect = (250, 175, 1830, H - 330)   # 左右各留 180 沟槽放气泡
    prj, sc, lo, hi = project_elev(items, ax_u, ax_v, rect)
    dr.rectangle([rect[0], rect[1], rect[2], rect[3]], outline=(190, 190, 190), width=1)
    dr.text((rect[0] + 10, rect[1] + 6), vname, fill=(30, 30, 30), font=font(1))
    for it in items:
        a = prj(it["lo"])
        b = prj(it["hi"])
        c = cat_color(it["cat"])
        dr.rectangle([min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]),
                      max(a[1], b[1])],
                     fill=(min(255, c[0] + 105), min(255, c[1] + 105),
                           min(255, c[2] + 105)), outline=c, width=2)
    lo2 = np.min([it["lo"] for it in items], axis=0)
    hi2 = np.max([it["hi"] for it in items], axis=0)
    dr.line([(rect[0], prj([0, 0, lo2[ax_v]])[1]),
             (rect[2], prj([0, 0, lo2[ax_v]])[1])], fill=(20, 20, 20), width=3)
    groups = {}
    for it in items:
        g = groups.setdefault((it["lvl"], it["cat"]),
                              {"n": 0, "ys": [], "xs": [], "first": it["code"]})
        g["n"] += 1
        p = prj(it["c"])
        g["ys"].append(p[1])
        g["xs"].append(p[0])
    gl = sorted(groups.items(), key=lambda kv: float(np.mean(kv[1]["ys"])))
    # 分区标引：气泡放在左右沟槽，只引一条水平刻度线到构件群中心。
    # 之前做 Z 形绕线，几十个群挤在一起必然打结。
    y0, y1 = rect[1] + 34, rect[3] - 60
    # 每侧列数决定间距：气泡直径 54，所以下限取 64，否则必然相碰
    per_side = max(1, math.ceil(len(gl) / 2))
    slot = max(64.0, (y1 - y0) / per_side)
    gy0 = y0 + max(0.0, ((y1 - y0) - per_side * slot) / 2) + slot / 2
    for i, ((lvl, cat), g) in enumerate(gl):
        col_i = i // 2 if len(gl) > per_side else i
        my = min(max(float(np.mean(g["ys"])), y0), y1)
        gy = gy0 + min(col_i, per_side - 1) * slot
        mx = min(max(float(np.mean(g["xs"])), rect[0] + 24), rect[2] - 24)
        left = i % 2 == 0
        bx = 148 if left else rect[2] + 172
        dr.line([(rect[0] + 4, gy), (rect[2] - 4, gy)], fill=(232, 232, 232), width=1)
        col = cat_color(cat)
        dr.rectangle([bx - 34, gy - 32, bx + 34, gy + 32], fill=(255, 255, 255))
        balloon(dr, bx, gy, "%s%s" % (lvl, cat), col=col)
        dr.rectangle([bx - 8, gy - 42, bx + 8, gy - 34], fill=col)
        lab = "\u00d7%d" % g["n"]
        tw = dr.textlength(lab, font=font(0))
        # 只引到图框边；群中心用彩色点标出，不画穿整个图的长线（实测必与
        # 标高文字、其他引线打架）
        if left:
            dr.text((bx + 34, gy - 14), lab, fill=(70, 70, 70), font=font(0))
            dr.line([(bx + 30, gy), (rect[0], gy)], fill=(150, 150, 150), width=2)
        else:
            dr.text((bx - 34 - tw, gy - 14), lab, fill=(70, 70, 70), font=font(0))
            dr.line([(bx - 30, gy), (rect[2], gy)], fill=(150, 150, 150), width=2)
        for r in (5, 3):
            dr.ellipse([mx - r, my - r, mx + r, my + r], fill=col)
    mm_per_px = 1.0 / sc
    label = 500 if (hi2[ax_u] - lo2[ax_u]) * sc > 900 else 200
    scalebar(dr, rect[0] + 20, rect[3] - 60, mm_per_px, label)
    lv = sorted({it["lvl"] for it in items})
    for j, l in enumerate(lv):
        sub = [it for it in items if it["lvl"] == l]
        z = float(np.mean([it["c"][ax_v] for it in sub]))
        p = prj([0, 0, z])
        yy = min(max(p[1], rect[1] + 20), rect[3] - 20)
        lab = "%s \u25bd %.0f" % (l, z)
        tw = dr.textlength(lab, font=font(0))
        dr.rectangle([rect[0] + 6, yy - 16, rect[0] + 12 + tw, yy + 12],
                     fill=(255, 255, 255))
        dr.line([(rect[0] + 6, yy), (rect[0] + 26, yy)], fill=(150, 40, 40), width=2)
        dr.text((rect[0] + 30, yy - 14), lab, fill=(150, 40, 40), font=font(0))
    im.save(out)
    return out


def _hit(a, used):
    for u in used:
        if not (a[2] < u[0] or a[0] > u[2] or a[3] < u[1] or a[1] > u[3]):
            return True
    return False


def gp_rules(items, out, proj, scale, basis, sheet_no, total, note=""):
    im, dr = new("%s　通则·图号规则·图纸目录" % proj, "GP-00", sheet_no, total,
                 proj, scale, basis, note)
    x, y = 110, 220
    dr.text((x, y), "一　图号语法", fill=(20, 20, 20), font=font(2)); y += 62
    for line in ["语法：" + CONV["numbering"]["grammar"],
                 "示例：" + CONV["numbering"]["example"],
                 "层码与类别取自源文件命名，不由出图方另编；源无层码记 XX 并在图签注明。",
                 "图号为全链唯一主键：索引图气泡、零件图图签、DXF 文件名、明细表四处一致。"]:
        dr.text((x + 20, y), line, fill=(40, 40, 40), font=font(1)); y += 44
    y += 16
    dr.text((x, y), "二　层码表", fill=(20, 20, 20), font=font(2)); y += 62
    lv = sorted({it["lvl"] for it in items})
    for i in range(0, len(lv), 4):
        cells = lv[i:i + 4]
        for j, l in enumerate(cells):
            dr.text((x + 20 + j * 520, y), "%-4s %s" % (l, CONV["level_meaning"].get(l, "")),
                    fill=(45, 45, 45), font=font(0))
        y += 40
    y += 16
    dr.text((x, y), "三　类别码表", fill=(20, 20, 20), font=font(2)); y += 62
    for ck, cv in CONV["category_codes"].items():
        if not any(it["cat"] == ck for it in items):
            continue
        col = cat_color(ck)
        dr.rectangle([x + 20, y + 4, x + 56, y + 30], fill=col)
        dr.text((x + 70, y), "%-3s %-12s 源词元: %s" % (ck, cv["cn"], cv["token"]),
                fill=(45, 45, 45), font=font(0))
        y += 42
    y += 16
    dr.text((x, y), "四　本册图纸目录", fill=(20, 20, 20), font=font(2)); y += 62
    for sh in CONV["sheet_set"]:
        dr.text((x + 20, y), "%s  %-22s %s" % (sh["code"], sh["name"], sh["content"][:44]),
                fill=(45, 45, 45), font=font(0))
        y += 40
    dr.text((x, y + 20), "五　强制标注：%s" % "、".join(
        v.split("（")[0] for v in CONV["mandatory_marks"].values())[:60],
        fill=(120, 40, 40), font=font(0))
    im.save(out)
    return out


def gp_plans(items, out, proj, scale, basis, sheet_no, total, note=""):
    im, dr = new("%s　分层平面索引" % proj, "GP-03", sheet_no, total, proj, scale,
                 basis, note)
    lv = sorted({it["lvl"] for it in items},
                key=lambda x: (x.startswith("F"), x.startswith("B"), x))
    cols = 3
    cw, ch = 640, 360
    x0, y0 = 70, 175
    for i, l in enumerate(lv[:16]):
        sub = [it for it in items if it["lvl"] == l]
        cx = x0 + (i % cols) * (cw + 14)
        cy = y0 + (i // cols) * (ch + 12)
        dr.rectangle([cx, cy, cx + cw, cy + ch], outline=(30, 30, 30), width=2)
        dr.text((cx + 10, cy + 6), "层 %s ｜ %s ｜ %d 件" % (l, LV_CN.get(l, ""), len(sub)),
                fill=(20, 20, 20), font=font(0))
        if not sub:
            continue
        lo = np.min([it["lo"] for it in sub], axis=0)
        hi = np.max([it["hi"] for it in sub], axis=0)
        su, sv = max(hi[0] - lo[0], 1e-6), max(hi[1] - lo[1], 1e-6)
        sc = min((cw - 40) / su, (ch - 70) / sv)
        ox, oy = cx + 20 + ((cw - 40) - su * sc) / 2, cy + 44
        used = []
        drawn = []
        for it in sub:
            a = (ox + (it["lo"][0] - lo[0]) * sc, oy + sv * sc - (it["hi"][1] - lo[1]) * sc)
            b = (ox + (it["hi"][0] - lo[0]) * sc, oy + sv * sc - (it["lo"][1] - lo[1]) * sc)
            c = cat_color(it["cat"])
            dr.rectangle([min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]),
                          max(a[1], b[1])],
                         fill=(min(255, c[0] + 110), min(255, c[1] + 110),
                               min(255, c[2] + 110)), outline=c, width=2)
            drawn.append((it, a, b, c))
        # 编号统一在全部块画完之后叠写：否则后画的细长块会穿过先写的数字
        for it, a, b, c in drawn:
            tail = it["code"].split("-")[-1]
            ff = font(1)
            tw = dr.textlength(tail, font=ff)
            mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
            bw, bh = abs(b[0] - a[0]), abs(b[1] - a[1])
            box = [mx - tw / 2 - 4, my - 20, mx + tw / 2 + 4, my + 18]
            if bw > tw + 10 and bh > 34 and not _hit(box, used):
                used.append(box)
                dr.rectangle(box, fill=(255, 255, 255))
                dr.text((mx - tw / 2, my - 18), tail, fill=(15, 15, 15), font=ff)
            elif bw > 14 and bh > 14 and not _hit(
                    [mx - 14, my - 14, mx + 14, my + 14], used):
                used.append([mx - 14, my - 14, mx + 14, my + 14])
                dr.ellipse([mx - 14, my - 14, mx + 14, my + 14], fill=(255, 255, 255),
                           outline=c, width=2)
                t2 = dr.textlength(tail, font=font(0))
                dr.text((mx - t2 / 2, my - 12), tail, fill=(20, 20, 20), font=font(0))

    lx = 2110
    if True:
        dr.text((lx, 180), "类别颜色", fill=(20, 20, 20), font=font(1))
        for i, (ck, cn) in enumerate(CAT_CN.items()):
            y = 240 + i * 46
            c = cat_color(ck)
            dr.rectangle([lx, y, lx + 40, y + 30], fill=(min(255, c[0] + 110),
                        min(255, c[1] + 110), min(255, c[2] + 110)), outline=c, width=2)
            dr.text((lx + 52, y + 2), "%s  %s" % (ck, cn), fill=(30, 30, 30), font=font(0))
        dr.text((lx, 240 + len(CAT_CN) * 46 + 24),
                "格内数字 = 图号尾号\n完整图号见 GP-04 明细表", fill=(70, 70, 70),
                font=font(0))
    im.save(out)
    return out


def main(partsdir, outdir, project, proj_name, scale, basis, namemap=None):
    os.makedirs(outdir, exist_ok=True)
    items = assign_numbers(load_items(partsdir, namemap), project)
    lz = sum(1 for i in items if i.get("lvl_basis") == "inferred_z")
    cf = sum(1 for i in items if i.get("cat_basis") == "inferred_form")
    note = ""
    if lz or cf:
        note = ("※ 层码 %d/%d 为标高聚类推断（Z 带），类别码 %d/%d 为几何形态推断；"
                "均非作者声明，依据见 keyplan.json" % (lz, len(items), cf, len(items)))
    files = []
    files.append(gp_rules(items, os.path.join(outdir, "GP-00_rules.png"), proj_name,
                          scale, basis, 1, 5, note))
    files.append(gp_elev(items, os.path.join(outdir, "GP-01_front.png"), proj_name,
                         scale, basis, "front", 2, 5, note))
    files.append(gp_elev(items, os.path.join(outdir, "GP-02_side.png"), proj_name,
                         scale, basis, "side", 3, 5, note))
    files.append(gp_plans(items, os.path.join(outdir, "GP-03_plans.png"), proj_name,
                          scale, basis, 4, 5, note))
    bom = [{"code": it["code"], "node": it["node"], "level": it["lvl"],
            "cat": it["cat"], "cat_cn": CAT_CN.get(it["cat"], it["cat"]),
            "cat_basis": it.get("cat_basis", ""),
            "lvl_basis": it.get("lvl_basis", ""),
            "dims_mm": [round(float(x), 1) for x in it["dims"]],
            "pos_mm": [round(float(x), 1) for x in it["c"]],
            "watertight": it["wt"], "stl": it["file"]}
           for it in sorted(items, key=lambda x: x["code"])]
    json.dump({"project": project, "name": proj_name, "scale": scale,
               "basis": basis, "conventions": CONV["version"],
               "levels_basis": sorted({i.get("lvl_basis", "") for i in items}),
               "category_basis": sorted({i.get("cat_basis", "") for i in items}),
               "bom": bom},
              open(os.path.join(outdir, "keyplan.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    json.dump({it["file"]: it["code"] for it in items},
              open(os.path.join(outdir, "codes.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print("索引图套 %d 张 + keyplan.json/codes.json -> %s" % (len(files), outdir))
    print("构件 %d 项，层 %d 个，类别 %d 种" % (
        len(items), len({i["lvl"] for i in items}), len({i["cat"] for i in items})))
    return items


if __name__ == "__main__":
    import argparse
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    ap = argparse.ArgumentParser()
    ap.add_argument("--parts", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--project", required=True)
    ap.add_argument("--name", required=True)
    ap.add_argument("--scale", required=True,
                    help="出图比例，如 1:50。不设默认值：静默默认 1:100 曾让整册图按错比例出图")
    ap.add_argument("--basis", required=True)
    ap.add_argument("--namemap", default="")
    a = ap.parse_args()
    nm = json.load(open(a.namemap, encoding="utf-8")) if a.namemap else None
    main(a.parts, a.out, a.project, a.name, a.scale, a.basis, nm)
