#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""make_mfg_pack.py — 生成**加工图册**（PDF + 自包含 HTML + DXF）。

按子网格逐件出图：sand3d/objaverse 资产本身是带零件名的装配体
（apron / frame / front_leg / seat ...），逐件测量才能得到可用的单件图。
所有图纸尺寸 basis=measured（来自网格实测量），因此可带公差；
材料资产里没有，一律标"待指定"，不编。
"""
from __future__ import annotations

import io
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from reportlab.lib.pagesizes import A3          # noqa: E402
from reportlab.pdfbase import pdfmetrics        # noqa: E402
from reportlab.pdfbase.cidfonts import UnicodeCIDFont  # noqa: E402
from reportlab.pdfgen import canvas             # noqa: E402
from reportlab.lib import colors                # noqa: E402

from mill import draw, formats, geom, holes, recon, seal  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
pdfmetrics.registerFont(UnicodeCIDFont("STSong-Light"))
FONT = "STSong-Light"
PAGE = (1190.6, 841.9)          # A3 横向（pt）
M = 34.0


def _mm(v, nd=1):
    return ("%." + str(nd) + "f") % v


def part_from_submesh(name, mesh, idx, material="待指定", unit_mult=1000.0):
    """从一个子网格量出单件参数（含孔）。"""
    rep = geom.repair(mesh)
    a = rep["audit_after"]
    bb = a["bbox_m"]
    dims = [(bb[3] - bb[0]) * unit_mult, (bb[4] - bb[1]) * unit_mult,
            (bb[5] - bb[2]) * unit_mult]
    order = sorted(range(3), key=lambda i: -dims[i])
    L, W, H = dims[order[0]], dims[order[1]], dims[order[2]]
    hs = holes.detect(rep["mesh"], bb) if a["watertight"] else []
    if hs:
        # 实测 Shinto 鸟居扫描件"检出 6 孔"全是噪声：直径只有零件的 0.3–0.5%、
        # 位置挤在 0.02 范围内、深度比直径大十几倍。孔表印这种数据会直接
        # 误导加工，所以按相对尺寸下限过滤并对同位置重复去重。
        base = max(bb[3] - bb[0], bb[4] - bb[1])
        keep = []
        for h in sorted(hs, key=lambda x: -x["radius_m"]):
            dia = h["radius_m"] * 2.0
            if base > 0 and dia < 0.01 * base:
                continue
            if any(abs(h["center"][0] - k["center"][0]) < k["radius_m"] * 2.0
                   and abs(h["center"][1] - k["center"][1]) < k["radius_m"] * 2.0
                   for k in keep):
                continue
            keep.append(h)
        hs = keep
    kinds = []
    for h in hs:
        kinds.append({"n": 1, "dia": h["radius_m"] * 2.0 * unit_mult,
                      "depth": h["depth_m"] * unit_mult, "through": h["through"],
                      "cv": h["circle_cv"], "axis": h["axis"],
                      "pos": [h["center"][0] * 1000.0, h["center"][1] * 1000.0]})
    shape = ("板类" if H < L * 0.18 else ("轴类" if W < L * 0.25 and H < L * 0.25 else "块类"))
    # 图纸代级：图上的尺寸能否直接拿去加工，取决于**重建残差**，
    # 不取决于网格画得多漂亮。v0.3 把 CAD_BUILD=illustrative 只写进 report
    # 而不印在图上，是同一个坑；我不能只批评别人。
    resid = None
    if a["watertight"]:
        bx = recon.fit_prismatic_boxes(rep["mesh"])
        if bx:
            resid = recon.measure_residual(rep["mesh"], bx, holes_=hs)["volume_rel"]
    if not a["watertight"]:
        grade = "示意级·开壳，仅外形包络尺寸"
    elif resid is None:
        grade = "示意级·无法重建校核"
    elif resid <= 0.02:
        grade = "加工级"
    elif resid <= 0.10:
        grade = "复核级·尺寸需人工确认"
    else:
        grade = "代理级·仅供示形"
    # 棱柱/回转体拟合不了 ≠ 做不出来。真实建筑构件本来就是曲面件，工程上走
    # 整体成型（增材打印 / 五轴减材代木蜡模）。这里按声明的机床工艺档案实测
    # 可制造性，通过则改判为复刻级，并把可反证的物理量印上图。
    replica = None
    # 凡是"水密但棱柱/回转体表达不了"的件都要走复刻判定。只挂在代理级后面会
    # 漏掉「无法重建校核」那一类（拟不出盒的曲面件），实测五重塔 1:20 因此
    # 少判了 160 余件（矩阵预测 191，图册只出 28）。
    if grade.startswith(("代理级", "示意级·无法重建校核")) and REPLICA_PROFILE is not None:
        if UNDECLARED_UNITS:
            # 没有基准长度就没有"1.2mm 壁厚"这回事：归一化/无单位模型上
            # 做复刻判定等于用假数字盖章，直接跳过并在图上说明。
            pp_note = "单位未声明，跳过复刻判定"
        else:
            try:
                from mill import fabricate
                replica = fabricate.assess(rep["mesh"], REPLICA_PROFILE,
                                           [L, W, H], mesh_scale=1000.0)
            except Exception:
                replica = None
            if replica and replica["pass"]:
                grade = "复刻级·%s 可成型" % REPLICA_PROFILE["id"]
    return {"no": "MP-%02d" % idx, "name": name, "shape": shape,
            "residual": resid, "grade": grade, "replica": replica,
            "L": L, "W": W, "H": H, "material": material,
            "watertight": a["watertight"], "holes": kinds,
            "verts": a["vertices"], "tris": a["triangles"],
            "volume_cm3": abs(a["signed_volume_m3"]) * 1e6,
            "src_sha256": None}


def dim_h(c, x1, x2, y, label, side=1):
    yy = y + side * 14
    c.setLineWidth(0.4)
    c.line(x1, y, x1, yy); c.line(x2, y, x2, yy)
    c.setLineWidth(0.7)
    c.line(x1, yy, x2, yy)
    c.setFont(FONT, 7.6)
    c.drawCentredString((x1 + x2) / 2.0, yy + 2.5, label)


def dim_v(c, x, y1, y2, label, side=1):
    xx = x + side * 14
    c.setLineWidth(0.4)
    c.line(x, y1, xx, y1); c.line(x, y2, xx, y2)
    c.setLineWidth(0.7)
    c.line(xx, y1, xx, y2)
    c.saveState()
    c.translate(xx - 2.5, (y1 + y2) / 2.0)
    c.rotate(90)
    c.setFont(FONT, 7.6)
    c.drawCentredString(0, 0, label)
    c.restoreState()


def rect(c, x, y, w, h, lw=1.1):
    c.setLineWidth(lw)
    c.rect(x, y, w, h, stroke=1, fill=0)


def view(c, ox, oy, w_mm, h_mm, scale, title, tol_w=None, tol_h=None, holes_c=None):
    """画一个视图 + 尺寸。w_mm/h_mm 为真实毫米。"""
    w, h = w_mm * scale, h_mm * scale
    rect(c, ox, oy, w, h)
    c.setFont(FONT, 8)
    c.drawString(ox, oy + h + 6, title)
    if tol_w:
        dim_h(c, ox, ox + w, oy - 2, tol_w)
    if tol_h:
        dim_v(c, ox + w, oy, oy + h, tol_h, side=1)
    for hc in (holes_c or []):
        cx = ox + hc["px"] * scale
        cy = oy + hc["py"] * scale
        r = max(1.2, hc["dia"] * scale / 2.0)
        c.setLineWidth(0.6)
        c.circle(cx, cy, r, stroke=1, fill=0)
        c.setLineWidth(0.35)
        c.line(cx - r * 1.9, cy, cx + r * 1.9, cy)
        c.line(cx, cy - r * 1.9, cx, cy + r * 1.9)
    return w, h



def vlabel(c, x, y, txt):
    """视图名标签：先铺白底再写字，避免与尺寸线/中心线叠在一起看不清。"""
    w = c.stringWidth(txt, FONT, 8)
    c.saveState()
    c.setFillColor(colors.white)
    c.rect(x - 1.5, y - 1.5, w + 3, 11.5, stroke=0, fill=1)
    c.setFillColor(colors.black)
    c.drawString(x, y, txt)
    c.restoreState()


def sheet(c, pp, asset, idx, total, stamp):
    """一页 A3 横向零件图。

    版面规则（上一版把主视/左视顶出了页面，这次按比例反算视图缩放）：
      * 左区放三视图，按中国机械制图习惯：主视(X-Z) 在左上、
        俯视(X-Y) 正下方对齐、左视(Y-Z) 在右且与主视同高；
      * 右区自上而下为 技术要求 / 孔表 / 标题栏，互不重叠；
      * 缩放由可用区反算，保证三视图整体 + 尺寸线都在框内。
    """
    W, H = PAGE
    c.setLineWidth(1.4)
    c.rect(M, M, W - 2 * M, H - 2 * M, stroke=1, fill=0)
    c.setFont(FONT, 13)
    c.drawString(M + 10, H - M - 22, "零 件 加 工 图    %s   %s" % (pp["no"], pp["name"]))
    c.setFont(FONT, 8.2)
    if pp.get("code"):
        c.setFillColor(colors.HexColor("#0b3d91"))
        c.setFont(FONT, 15)
        c.drawString(W - M - 300, H - M - 30, "图号  %s" % pp["code"])
        c.setFont(FONT, 8.2)
        c.setFillColor(colors.black)
    c.drawString(M + 10, H - M - 37,
                 "来源资产：%s    子网格 %d/%d    输入指纹 %s"
                 % (asset[:66], idx, total, stamp))
    c.setFont(FONT, 7.4)
    _basis_note = ""
    if UNDECLARED_UNITS:
        # 源文件没声明单位时，绝不能默认 1 单位 = 1 mm 把数字印出去——
        # 那等于替作者编基准（实测归一化模型 1.001 被印成 1001 mm）。
        _basis_note = ("　※ 源文件未声明单位：下表数值为**源单位**，"
                       "须先给定基准长度方可换算下料")
    elif max(pp["L"], pp["W"], pp["H"]) < 5.0:
        # 整体不到 5 个单位 → 源文件几乎肯定不是毫米（归一化/无单位声明）。
        # 此时图上数字只能按"源单位"标注，不得冒充 mm 下料尺寸。
        _basis_note = ("　※ 源文件未声明单位，数值为**源单位**实测，"
                       "须先给定基准长度方可换算下料")
    c.drawString(M + 10, H - M - 49,
                 "尺寸由源网格实测（basis=measured），按 GB/T 1804-m 给公差；未注圆角 R1。"
                 + _basis_note
                 + (("　尺寸依据：" + SIZE_BASIS) if SIZE_BASIS else ""))
    g = pp.get("grade", "未判定")
    bad = ("示意" in g) or ("代理" in g)
    rp = g.startswith("复刻级")
    c.setFillColor(colors.HexColor("#b3261e" if bad else
                                   ("#0b5d3b" if rp else "#1b5e20")))
    # 复刻级走的是"按 STL 整体成型"，此时棱柱拟合残差与判定无关；
    # 把它印在同一行会让人读成"残差 99% 却可加工"，必须换成语义正确的说明。
    if rp:
        _res_note = "（棱柱拟合不适用，按 STL 实体成型）"
        _verdict = "可按本表工艺整体成型（增材/五轴），非尺寸公差件"
    else:
        _res_note = ("" if pp.get("residual") is None else
                     "（重建体积残差 %.2f%%）" % (pp["residual"] * 100.0))
        _verdict = "可据此加工" if not bad else "不可直接加工，需人工建模复核"
    c.drawString(M + 10, H - M - 67,
                 "图纸代级：%s%s　→　%s" % (g, _res_note, _verdict))
    c.setFillColor(colors.black)
    c.line(M + 10, H - M - 56, W - M - 316, H - M - 56)

    rx = W - M - 300                     # 右区左边界
    vx0, vy1 = M + 56, H - M - 76        # 视图区左上
    vw_max, vh_max = rx - 40 - vx0, (vy1 - (M + 20))
    L, Ww, Hh = pp["L"], pp["W"], pp["H"]
    # 缩放反算：旧版写死 scale 上限 6.0 且间距固定 46pt。归一化模型（整体才
    # 2 个单位）时，46pt 间距直接吃掉可用宽度，视图被压成左上角一小坨、
    # 尺寸数字叠在一起。改为：间距按可用区比例给，上限只按单视图面积约束。
    GAP = max(34.0, min(52.0, 0.11 * min(vw_max, vh_max)))
    scale = min((vw_max - GAP) / max(L + Ww, 1e-6),
                (vh_max - GAP) / max(Hh + Ww, 1e-6),
                vw_max * 0.62 / max(L, 1e-6),
                vh_max * 0.62 / max(Hh, 1e-6))

    fw, fh = L * scale, Hh * scale       # 主视 X-Z
    tw, th = L * scale, Ww * scale       # 俯视 X-Y
    lw, lh = Ww * scale, Hh * scale      # 左视 Y-Z
    fx = vx0
    fy = vy1 - fh                        # 主视底边
    ty = fy - GAP - th                   # 俯视（在主视下方）
    lx = fx + fw + GAP                   # 左视（在主视右方）

    hs = [{"px": h["pos"][0], "py": h["pos"][1], "dia": h["dia"]} for h in pp["holes"]]

    # 主视 X-Z
    rect(c, fx, fy, fw, fh)
    c.setFont(FONT, 8)
    vlabel(c, fx, fy + fh + 7, "主视  X-Z")
    dim_v(c, fx + fw + 12, fy, fy + fh,
            "%s±%s%s" % (_mm(Hh), _mm(gbt(Hh)), UNIT_MARK), side=1)
    # 左视 Y-Z
    rect(c, lx, fy, lw, lh)
    vlabel(c, lx, fy + lh + 7, "左视  Y-Z")
    dim_h(c, lx, lx + lw, fy - GAP * 0.52,
            "%s±%s%s" % (_mm(Ww), _mm(gbt(Ww)), UNIT_MARK))
    # 俯视 X-Y（宽与主视对齐）
    rect(c, fx, ty, tw, th)
    vlabel(c, fx, ty + th + 7, "俯视  X-Y")
    dim_h(c, fx, fx + tw, max(M + 26, ty - GAP * 0.52),
            "%s±%s%s" % (_mm(L), _mm(gbt(L)), UNIT_MARK))
    dim_v(c, fx + tw + 12, ty, ty + th,
            "%s±%s%s" % (_mm(Ww), _mm(gbt(Ww)), UNIT_MARK), side=1)
    for h in hs[:12]:
        cx = fx + (h["px"] - (L - max(h["dia"], 0)) / 2.0) * scale if L else fx + tw / 2
        cy = ty + h["py"] * scale
        r = max(1.4, h["dia"] * scale / 2.0)
        c.setLineWidth(0.7)
        c.circle(cx, cy, r, stroke=1, fill=0)
        c.setLineWidth(0.35)
        c.line(cx - r * 1.8, cy, cx + r * 1.8, cy)
        c.line(cx, cy - r * 1.8, cx, cy + r * 1.8)
    # 中心线（点划线）：三视图各加水平/垂直对称中心线
    c.setLineWidth(0.35)
    try:
        c.setDash(7, 2.5, 1.6)
    except Exception:
        pass
    for (ox, oy, w, h) in ((fx, fy, fw, fh), (lx, fy, lw, lh), (fx, ty, tw, th)):
        c.line(ox - 4, oy + h / 2.0, ox + w + 4, oy + h / 2.0)
        c.line(ox + w / 2.0, oy - 4, ox + w / 2.0, oy + h + 4)
    # 长对正 / 高平齐 投影对齐线（主视与俯视右边界、主视与左视顶边）
    c.setLineWidth(0.25)
    try:
        c.setDash()
    except Exception:
        pass
    c.line(fx + fw, ty, fx + fw, fy + fh)
    c.line(fx + fw, fy + fh, lx + lw, fy + fh)

    # ---- 右区：复刻工艺参数（仅当走了整体成型判定） ----
    rp = pp.get("replica")
    ry = H - M - 76
    if rp and rp.get("pass"):
        c.setFont(FONT, 9)
        c.drawString(rx + 6, ry, "实体复刻工艺参数（按 STL 整体成型）")
        c.setFont(FONT, 8)
        rows = [("机床工艺", REPLICA_PROFILE["name"]),
                ("毛坯 mm", " × ".join("%g" % v for v in rp["stock_mm"])),
                ("最小壁厚 mm", "%s" % rp["min_wall_mm"]),
                ("最小特征 mm", "%s" % rp["min_feature_mm"]),
                ("悬垂面积比", "%s" % rp["overhang_frac"]),
                ("夹持厚度 mm", "%.2f" % rp["stock_mm"][2]),
                ("公差体系", REPLICA_PROFILE["tolerance_regime"])]
        for k, v in rows:
            ry -= 15
            c.drawString(rx + 6, ry, "%-12s %s" % (k, str(v)[:44]))
        ry -= 17
        c.setFillColor(colors.HexColor("#1b5e20"))
        c.drawString(rx + 6, ry, "判定：可整体成型（增材/五轴），非下料公差件")
        c.setFillColor(colors.black)
        ry -= 12

    # ---- 右区：技术要求 ----
    ty2 = H - M - 76
    c.setFont(FONT, 9)
    c.drawString(rx, ty2, "技 术 要 求")
    c.setFont(FONT, 7.4)
    req = ["1. 未注线性尺寸公差按 GB/T 1804-m；",
           "   未注形位公差按 GB/T 1184-K。",
           "2. 未注圆角 R1；锐角去毛刺 0.3×45°。",
           "3. 材料为「待指定」：资产未含材料信息，",
           "   须由使用方按工况确认后投产。",
           "4. 本图由游戏资产网格逆向测得，属参考图；",
           "   受力与安全相关尺寸须另行核算，",
           "   不得直接作为验收依据。",
           "5. 孔位坐标以俯视 X-Y 互垂直边为基准。"]
    yy = ty2 - 14
    for line in req:
        c.drawString(rx, yy, line)
        yy -= 11.5

    # ---- 右区：孔表 ----
    hy = yy - 12
    c.setFont(FONT, 9)
    c.drawString(rx, hy, "孔 表")
    c.setFont(FONT, 7.4)
    if pp["holes"]:
        c.drawString(rx, hy - 13, "序号  直径   深度   性质  轴向  圆度CV")
        for i, hc in enumerate(pp["holes"][:9], 1):
            c.drawString(rx, hy - 13 - i * 10.5,
                         "%-5d %-6s %-6s %-5s %-4s %.4f"
                         % (i, _mm(hc["dia"], 1), _mm(hc["depth"], 1),
                            "通" if hc["through"] else "盲", hc["axis"], hc["cv"]))
        y = hy - 13 - min(9, len(pp["holes"])) * 10.5
    else:
        c.drawString(rx, hy - 13, "本件未检出圆柱孔（源网格为盒体拼装）")
        y = hy - 26

    # ---- 右区：标题栏 ----
    tb_h = max(150.0, (y - M - 14))
    tb_y = M
    tb_h2 = min(tb_h, y - M - 10)
    c.setLineWidth(1.0)
    c.rect(rx, tb_y, 300, tb_h2, stroke=1, fill=0)
    rows = [("件号", pp["no"]), ("名称", pp["name"][:24]), ("类别", pp["shape"]),
            ("材料", pp["material"]), ("毛坯", "板材/型材下料"),
            ("主要尺寸 mm", "%g × %g × %g" % (round(L, 1), round(Ww, 1), round(Hh, 1))),
            ("孔数", len(pp["holes"])),
            ("网格水密", "是" if pp["watertight"] else "否（需加厚）"),
            ("体积 cm³", _mm(pp["volume_cm3"], 1) if pp["watertight"] else "—"),
            ("一般公差", "GB/T 1804-m"), ("表面", "未注 Ra6.3"),
            ("比例", "1:%g" % max(1, round(1.0 / scale)) if scale < 1 else "约 1:%g"
             % max(1, round(1.0 / scale))),
            ("阶段", "试制/自用"), ("图号", "%s-%02d" % (stamp[:6], idx))]
    yy = tb_y + tb_h2 - 15
    c.setFont(FONT, 7.8)
    for k, v in rows:
        c.line(rx, yy - 4, rx + 300, yy - 4)
        c.drawString(rx + 6, yy, k)
        c.drawString(rx + 84, yy, str(v)[:36])
        yy -= (tb_h2 - 20) / float(len(rows))
    c.showPage()


def gbt(nominal):
    t = draw.tol_m(nominal)
    return t if t is not None else 0.0


CODES = {}
UNDECLARED_UNITS = False
# 真实尺寸依据（谁声明的、按什么读法）。留空即拒绝出图，见 main 里的强制。
SIZE_BASIS = ""
UNIT_MARK = ""
REPLICA_PROFILE = None


def build(assets, outdir, per_asset=8, codes=None, undeclared=False,
          size_basis=""):
    """一个 PDF 图册（每零件一页）+ 每零件一个 DXF。"""
    os.makedirs(outdir, exist_ok=True)
    pdfp = os.path.join(outdir, "加工图册.pdf")
    c = canvas.Canvas(pdfp, pagesize=(1190.6, 841.9))
    global UNDECLARED_UNITS, UNIT_MARK
    UNDECLARED_UNITS = bool(undeclared)
    global SIZE_BASIS
    SIZE_BASIS = str(size_basis or "").strip()
    UNIT_MARK = "〔源单位〕" if undeclared else ""
    index, dxf_count, gi = [], 0, 0
    for path in assets:
        name = os.path.basename(path)
        # 旧版这里写死 parse_usda_scene，于是 make_mfg_pack 只吃 USDA：
        # C8 的 STL 与 C10 的第三方解包格式（dae/fbx/glb）根本进不了图册。
        # 现在按扩展名分派，USDA 保留多子网格，其余走通用 loader 单网格。
        if path.lower().endswith((".usda", ".usd")):
            sc = geom.parse_usda_scene(path)
        else:
            src = formats.load_welded(path, unit_override=1.0 if undeclared else None)
            if not src.get("triangles"):
                continue
            mpu = src.get("meters_per_unit") or 1.0
            pts = [(x * mpu, y * mpu, z * mpu) for x, y, z in src["points"]]
            sc = {"meshes": [{"name": os.path.splitext(name)[0],
                              "points": pts, "triangles": src["triangles"]}]}
        if not sc["meshes"]:
            continue
        stamp = seal.sha256_file(path)[:12]
        made = []
        for i, m in enumerate(sc["meshes"][:per_asset], 1):
            # 件号必须整册唯一：旧版用资产内序号，单网格资产全部得到 MP-01，
            # 一册 21 页里 21 个 MP-01，图纸等于没编号。
            gi += 1
            p = part_from_submesh(m["name"], {"points": m["points"],
                                              "triangles": m["triangles"]}, gi, "待指定",
                                  unit_mult=1.0 if UNDECLARED_UNITS else 1000.0)
            p["src_sha256"] = stamp
            if codes:
                p["code"] = codes.get(os.path.basename(path), "")
            made.append(p)
            sheet(c, p, name, i, len(sc["meshes"]), stamp)
            ents = draw.dxf_poly([(0, 0), (p["L"], 0), (p["L"], p["W"]), (0, p["W"])],
                                 "OUTLINE")
            lab = "%s±%s" % (draw._f(p["L"], 1), draw._f(gbt(p["L"]), 1))
            ents += draw.dxf_dims_linear([(0, -25, p["L"], -25, lab)])
            for hc in p["holes"][:8]:
                cx = max(hc["pos"][0], hc["dia"])
                cy = max(hc["pos"][1], hc["dia"])
                ents += _dxf_circle(cx, cy, hc["dia"] / 2.0)
            ents += draw.dxf_text(0, p["W"] + 30, 9.0,
                                  "%s  %s  材料:%s  孔%d处"
                                  % (p["no"], p["name"], p["material"], len(p["holes"])),
                                  "TEXT")
            slug = "".join(ch for ch in p["name"] if ch.isalnum() or ch in "-_")[:18]
            dp = os.path.join(outdir, "%s_%s_%s.dxf" % (stamp, p["no"], slug))
            io.open(dp, "w", encoding="utf-8").write(
                "\n".join(draw.dxf_header(["OUTLINE", "HOLE", "DIM", "TEXT", "CENTER"])
                          + ents + ["0", "ENDSEC", "0", "EOF"]) + "\n")
            dxf_count += 1
        index.append({"asset": name, "sha256": stamp, "sub_meshes": len(sc["meshes"]),
                      "drawn": len(made),
                      "parts": [{"no": q["no"], "name": q["name"], "shape": q["shape"],
                                 "L": round(q["L"], 1), "W": round(q["W"], 1),
                                  "H": round(q["H"], 1), "holes": len(q["holes"]),
                                  "watertight": q["watertight"], "grade": q["grade"],
                                  "residual": None if q["residual"] is None
                                  else round(q["residual"], 5),
                                  "volume_cm3": round(q["volume_cm3"], 1)} for q in made]})
    c.save()
    return index, pdfp, dxf_count


def _dxf_circle(xc, yc, r, seg=32):
    import math as _m
    pts = [(xc + r * _m.cos(2 * _m.pi * i / seg), yc + r * _m.sin(2 * _m.pi * i / seg))
           for i in range(seg)]
    return draw.dxf_poly(pts, "HOLE")


EXTS = (".usda", ".usd", ".obj", ".stl", ".ply", ".gltf", ".glb", ".dae", ".fbx")


def expand(inputs):
    files = []
    for x in inputs:
        if os.path.isdir(x):
            for dp, ds, fs in os.walk(x):
                ds[:] = [d for d in ds if d != "__pycache__"]
                files += [os.path.join(dp, f) for f in fs
                          if f.lower().endswith(EXTS)]
        else:
            files += sorted(glob.glob(x))
    return sorted(set(files))


if __name__ == "__main__":
    import argparse
    import glob
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    ap = argparse.ArgumentParser(description="零件加工图册（每子网格一页 A3）+ DXF")
    ap.add_argument("--assets", nargs="+", required=True, help="模型文件或目录")
    ap.add_argument("--outdir", required=True)
    ap.add_argument("--per-asset", type=int, default=8)
    ap.add_argument("--codes", default="", help="codes.json：文件名→图号，印上图签")
    ap.add_argument("--replica-profile", default="", dest="rp",
                    help="chains/machine_profiles.json 里的工艺 id，如 CAM-5X-FOAM")
    ap.add_argument("--undeclared-units", action="store_true", dest="und",
                    help="源文件无单位声明：图上数值标注为源单位，不冒充 mm")
    ap.add_argument("--size-basis", dest="sb", default="",
                    help="真实尺寸依据（谁声明、按什么读法、锚点出处），会印在每张图纸上")
    a = ap.parse_args()
    if not a.und and not str(a.sb).strip():
        # 两册"真实模型"图册都是在没写尺寸依据的情况下印出千倍/百倍尺寸的。
        # 要么声明依据，要么显式走未声明单位通道，不允许静默出图。
        print("失败：必须给 --size-basis（真实尺寸依据及其出处），"
              "或明确源无单位时加 --undeclared-units")
        raise SystemExit(7)
    codes = json.load(open(a.codes, encoding="utf-8")) if a.codes else None
    if a.rp:
        pf = json.load(open(os.path.join(ROOT, "chains",
                                         "machine_profiles.json"), encoding="utf-8"))
        hit = [x for x in pf["profiles"] if x["id"] == a.rp]
        if not hit:
            print("失败：工艺档案里没有 %s，可用 %s" % (
                a.rp, [x["id"] for x in pf["profiles"]]))
            raise SystemExit(6)
        REPLICA_PROFILE = hit[0]
        print("复刻判定工艺：%s（%s）" % (hit[0]["id"], hit[0]["name"]))
    fs = expand(a.assets)
    print("输入 %d 个模型" % len(fs))
    if not fs:
        # 实测踩过：路径写错时这里会安静地产出一个 0 页 PDF 并返回成功。
        # 空交付物不是交付，必须失败退出。
        print("失败：输入展开后没有任何可处理的模型文件")
        raise SystemExit(4)
    idx, pdfp, nd = build(fs, a.outdir, per_asset=a.per_asset, codes=codes,
          undeclared=a.und, size_basis=a.sb)
    g = {}
    for it in idx:
        for q in it["parts"]:
            g[q["grade"]] = g.get(q["grade"], 0) + 1
    ns = sum(i["drawn"] for i in idx)
    if ns == 0:
        print("失败：解析到模型但一页图纸都没出（网格全部为空或被拒绝）")
        raise SystemExit(5)
    print("图纸 %d 页 / DXF %d 个 -> %s" % (ns, nd, pdfp))
    print("代级分布:", g or "-")
