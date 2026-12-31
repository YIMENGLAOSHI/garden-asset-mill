#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""run_pipeline.py — 六段流水线编排。

用法：
  python tools/run_pipeline.py asset   <usda路径>  --out build/asset
  python tools/run_pipeline.py gate    --out build/gate          # DeviceIR -> 图纸包
  python tools/run_pipeline.py library [--max N]                 # 资产库批量体检
  python tools/run_pipeline.py twice                             # 确定性：两次运行字节比对
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from mill import draw, geom, recon, seal                          # noqa: E402
from mill.draw import dxf_dims_linear, dxf_line, dxf_poly, dxf_text      # noqa: E402
from mill.recon import Dim, PartSpec                                     # noqa: E402

VIEW_GAP = 60.0
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_UP = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                   "upstream", "example_reciprocating_gate.device_ir.json")
DEFAULT_DEV = os.environ.get("DEV_IR", _UP)



def dxf_circle(xc, yc, r, seg=32, layer="HOLE"):
    pts = [(xc + r * math.cos(2 * math.pi * i / seg),
            yc + r * math.sin(2 * math.pi * i / seg)) for i in range(seg)]
    return dxf_poly(pts, layer)


# ---------------------------------------------------------------- S2 提案
def author_gate_parts(dev: dict) -> list:
    """把 DeviceIR 的机构与 BOM 事实翻成可加工零件。每个尺寸带 basis 与反查路径。

    规则：只有 IR 里显式存在的数（或标准件表）才算 measured/standard；
    凡是为了成图而补的几何一律 inferred，画图时进括号、不给公差。
    """
    bom = dev["bom_and_dfm_summary"]
    joint = dev["topology_and_actuators"][0]["limits"]
    stroke_mm = (joint["position_max"] - joint["position_min"]) * 1000.0
    src_stroke = "topology_and_actuators[0].limits.position_max-position_min"
    src_ki = "bom_and_dfm_summary.key_items[0].spec"
    alu = bom["primary_materials"][0]
    ss = bom["primary_materials"][1]

    p1 = PartSpec("P-01", "导轨支撑梁", "box", {
        "L": Dim(stroke_mm, "measured", src_stroke),
        "W": Dim(40.0, "inferred", "为容纳 1605 模组断面而补，IR 未给"),
        "H": Dim(40.0, "inferred", "同上"),
    }, alu, "型材切割/钻孔")
    p1.holes.append({"n": 2, "d": Dim(9.0, "standard", "1605 丝杠支座安装孔（GB/T 标准件配套）"),
                     "pitch": Dim(stroke_mm - 100.0, "measured", src_stroke + " 减两端 50mm 边距"),
                     "std": "Ø9 通孔"})

    p2 = PartSpec("P-02", "驱动端板", "box", {
        "L": Dim(120.0, "inferred", "按 1605 模组宽度外扩 40mm 补"),
        "W": Dim(120.0, "inferred", "同上"),
        "H": Dim(10.0, "standard", "CNC 端板常规厚度，IR 列出 CNC 端板加工工序"),
    }, alu, "CNC 端板加工")
    p2.holes.append({"n": 4, "d": Dim(8.5, "standard", "M8 通孔（GB/T 5782 配套）"),
                     "pitch": Dim(100.0, "inferred", "等距四孔，IR 未给孔距"), "std": "4×Ø8.5 通孔"})

    p3 = PartSpec("P-03", "门体连接板", "box", {
        "L": Dim(200.0, "inferred", "门体铝框连接需要，IR 未给"),
        "W": Dim(120.0, "inferred", "同上"),
        "H": Dim(3.0, "standard", "钣金折弯常用 3mm 板厚"),
    }, ss, "钣金折弯")
    p3.holes.append({"n": 2, "d": Dim(12.0, "inferred", "避让光幕支架螺栓，IR 未给孔径"),
                     "pitch": Dim(160.0, "inferred", "同上"), "std": "2×Ø12 通孔"})
    return [p1, p2, p3]


# ---------------------------------------------------------------- S4 出图
def emit_part(part: PartSpec, outdir: str, reg: dict, stamp: str) -> dict:
    """一个零件：DXF（三视图 1:1 mm）+ SVG（A3 图框）+ 尺寸登记。"""
    L = part.dims["L"].value_mm
    W = part.dims["W"].value_mm
    H = part.dims["H"].value_mm
    ents = []

    def rect(x0, y0, w, h):
        return dxf_poly([(x0, y0), (x0 + w, y0), (x0 + w, y0 + h), (x0, y0 + h)], "OUTLINE")

    base_y = 0.0
    ents += rect(0, base_y, L, W)                                   # 俯视
    ents += rect(0, base_y + W + VIEW_GAP, L, H)                    # 主视
    ents += rect(L + VIEW_GAP, base_y + W + VIEW_GAP, W, H)         # 侧视
    for i, hp in enumerate(part.holes):
        d = hp["d"].value_mm
        pitch = hp["pitch"].value_mm if isinstance(hp["pitch"], Dim) else 0.0
        if len(part.dims) == 3 and hp["n"] > 1 and pitch > 0:
            for k in range(hp["n"]):
                x = (L - pitch) / 2.0 + k * pitch if hp["n"] > 1 else L / 2.0
                ents += dxf_circle(x, W / 2.0, d / 2.0)
        reg.setdefault("孔表%d" % i, {"part": part.part_id, "basis": hp["d"].basis,
                                      "value_mm": d, "n": hp["n"], "std": hp["std"]})

    def put(d):
        """登记尺寸出处，返回图面文字。G4 反查的就是这张表。"""
        lab = draw.dim_label(d)
        reg[lab] = {"part": part.part_id, "field": d.source, "basis": d.basis,
                    "value_mm": d.value_mm}
        return lab

    y2 = base_y + W + VIEW_GAP
    dims = [(0.0, -18.0, L, -18.0, put(part.dims["L"])),
            (L + 18.0, 0.0, L + 18.0, W, put(part.dims["W"])),
            (0.0, y2 - 18.0, L, y2 - 18.0, put(part.dims["H"]))]
    ents += dxf_dims_linear(dims)
    ents += dxf_text(0, base_y + W + VIEW_GAP + H + 26, 9.0,
                     "%s %s  %s  %s" % (part.part_id, part.name, part.material, part.process),
                     "TEXT")
    ents += dxf_text(0, base_y + W + VIEW_GAP + H + 12, 7.0,
                     "单位 mm，模型 1:1；括号尺寸为推断值，不作为公差尺寸", "TEXT")
    dxf = draw.write_dxf(ents, os.path.join(outdir, "part_%s.dxf" % part.part_id))

    sh = draw.Sheet(title="ASSET-MILL 零件图 · %s" % part.name,
                    subtitle="%s / %s / %s" % (part.part_id, part.material, part.process),
                    rows=[("输入指纹", stamp), ("比例", "见各视图标注（1:1 mm 数值）"),
                          ("一般公差", "GB/T 1804-m（仅 measured/standard 尺寸）"),
                          ("最弱出处", part.basis_worst),
                          ("热处理", "6063-T5 出厂态，无附加热处理"),
                          ("未注圆角", "R1（推断，未标注）"),
                          ("零件数", "1")])
    s, ox, oy = draw._fit((0, 0, L, W), 150.0, 90.0)
    for name, (w, h, cx, cy) in (("俯视", (L, W, 20, 20)),
                                 ("主视", (L, H, 20, 130)),
                                 ("侧视", (W, H, 200, 130))):
        k = min(150.0 / max(w, 1e-6), 70.0 / max(h, 1e-6))
        bx, by = cx, cy
        sh.poly([(bx, by), (bx + w * k, by), (bx + w * k, by + h * k), (bx, by + h * k)])
        sh.dim_h(bx, bx + w * k, by - 6, draw.dim_label(part.dims["L"]) if name != "侧视"
                 else draw.dim_label(part.dims["W"]))
        sh.dim_v(by, by + h * k, bx - 5,
                 draw.dim_label(part.dims["W"]) if name == "俯视" else draw.dim_label(part.dims["H"]))
        sh.text(bx, by + h * k + 4, name, 3.0)
    ty = 250.0
    sh.text(20, ty, "孔表", 3.4, weight="600")
    for i, hp in enumerate(part.holes):
        sh.text(20, ty - 6 - i * 5,
                "%d×%s  节距 %s" % (hp["n"], hp["std"], draw.dim_label(hp["pitch"])), 2.8)
    svg = os.path.join(outdir, "part_%s.svg" % part.part_id)
    draw._out(svg).write_text(sh.render(), encoding="utf-8")
    return {"dxf": dxf, "svg": svg}


def emit_bom(parts, dev, outdir, stamp):
    p = os.path.join(outdir, "BOM.csv")
    with open(p, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["件号", "名称", "数量", "材料", "工艺", "主要尺寸mm", "尺寸出处最弱等级",
                    "依据路径", "输入指纹"])
        for q in parts:
            w.writerow([q.part_id, q.name, 1, q.material, q.process,
                        "x".join("%s" % d.label() for d in q.dims.values()),
                        q.basis_worst,
                        "; ".join(sorted({d.source for d in q.dims.values()}))[:120], stamp])
        for it in dev["bom_and_dfm_summary"]["key_items"]:
            if it["is_standard"]:
                w.writerow(["STD-%s" % it["part_name"][:8], it["part_name"], it["qty"],
                            "标准件", "外购", it["spec"], "standard",
                            "bom_and_dfm_summary.key_items", stamp])
    return p


def emit_joblist(parts, dev, outdir, stamp):
    """1:1 加工清单：可打印后直接贴装箱单，逐件给下料尺寸与工序。"""
    bom = dev["bom_and_dfm_summary"]
    sh = draw.Sheet(title="加工清单（1:1 下料）", subtitle="来源：游戏 DeviceIR 重建",
                    rows=[("输入指纹", stamp), ("件数", str(len(parts))),
                          ("标准件占比", "%g%%" % bom["standard_parts_ratio_percent"]),
                          ("单位", "mm"), ("公差", "GB/T 1804-m（推断尺寸除外）"),
                          ("装配工时", "%d min" % bom["estimated_assembly_minutes"]),
                          ("预算", "%s %.0f" % (bom["currency"], bom["estimated_total_cost"])),
                          ("用途", "下料与自检，非验收依据")])
    y = 250.0
    for q in parts:
        sh.text(20, y, "%s  %s" % (q.part_id, q.name), 3.6, weight="600")
        dims = "  ".join("%s=%s" % (k, d.label()) for k, d in q.dims.items())
        sh.text(20, y - 5.5, "下料 %s   材料 %s   工艺 %s" % (dims, q.material, q.process), 2.8)
        holes = "；".join("%d×%s" % (h["n"], h["std"]) for h in q.holes) or "无孔"
        sh.text(20, y - 10.5, "特征：%s   出处等级：%s" % (holes, q.basis_worst), 2.8)
        y -= 22.0
    p = os.path.join(outdir, "加工清单.svg")
    draw._out(p).write_text(sh.render(), encoding="utf-8")
    return p


def emit_step(parts, outdir):
    """真实 B-rep：逐件出 STEP（加工本来就按件下发）。CadQuery 不可用时如实报未产。"""
    try:
        import cadquery as cq
    except Exception as e:
        return {"files": [], "reason": "CadQuery 不可用: %s" % type(e).__name__}
    made = []
    for q in parts:
        L, W, H = (q.dims[k].value_mm for k in ("L", "W", "H"))
        b = cq.Workplane("XY").box(L, W, H)
        pts, dia = [], None
        for h in q.holes:
            n, d = h["n"], h["d"].value_mm
            pitch = h["pitch"].value_mm if isinstance(h["pitch"], Dim) else 0.0
            dia = d if dia is None else dia
            if n > 1 and pitch:
                pts += [((L - pitch) / 2.0 + i * pitch - L / 2.0, 0.0) for i in range(n)]
        if pts:
            b = (b.faces(">Z").workplane(centerOption="CenterOfBoundBox")
                  .pushPoints(pts).hole(dia))
        p = os.path.join(outdir, "part_%s.step" % q.part_id)
        try:
            cq.exporters.export(b, p)
            made.append(p)
        except Exception as e:
            return {"files": made, "reason": "导出失败 %s: %s" % (q.part_id, str(e)[:80])}
    return {"files": made, "reason": ""}


# ---------------------------------------------------------------- Scene IR
def build_scene_ir(parts, dev, project_id="asset-mill-recip-gate") -> dict:
    ents = [{
        "canonical_id": "asset-mill:assy", "name": dev["metadata"]["name"],
        "entity_type": "assembly", "parent_id": None,
        "transform": {"translation_m": [0.0, 0.0, 0.0],
                      "rotation_xyzw": [0.0, 0.0, 0.0, 1.0], "scale": [1.0, 1.0, 1.0]},
        "geometry": {"kind": "box", "dimensions_m": [1.0, 1.0, 1.0]},
        "tags": ["device:" + dev["metadata"]["device_id"]],
    }]
    x = 0.0
    for q in parts:
        L, W, H = (q.dims[k].value_mm / 1000.0 for k in ("L", "W", "H"))
        ents.append({
            "canonical_id": "asset-mill:" + q.part_id, "name": q.name,
            "entity_type": "part", "parent_id": "asset-mill:assy",
            "transform": {"translation_m": [round(x + L / 2.0, 6), 0.0, 0.0],
                          "rotation_xyzw": [0.0, 0.0, 0.0, 1.0], "scale": [1.0, 1.0, 1.0]},
            "geometry": {"kind": "box", "dimensions_m": [L, W, H]},
            "part_number": q.part_id, "material": q.material,
            "tags": ["process:" + q.process],
            "properties": {"basis_worst": q.basis_worst,
                           "dims": {k: {"value_mm": d.value_mm, "basis": d.basis,
                                        "source": d.source} for k, d in q.dims.items()},
                           "holes": [{"n": h["n"], "std": h["std"], "basis": h["d"].basis}
                                     for h in q.holes]},
        })
        x += L + 0.05
    rels = [{"relationship_id": "rel-" + q.part_id, "kind": "contains",
             "source_id": "asset-mill:assy", "target_id": "asset-mill:" + q.part_id}
            for q in parts]
    return {"scene_schema_version": "0.1.0", "project_id": project_id,
            "name": "往复门可加工件集", "coordinate_profile": "DCS-1",
            "units": {"length": "m", "angle": "rad"},
            "entities": ents, "relationships": rels,
            "source_metadata": {"derived_from": "device_ir.v0.1",
                                "device_id": dev["metadata"]["device_id"]}}


def repo_commit() -> str:
    r = subprocess.run(["git", "-C", HERE, "rev-parse", "HEAD"],
                       capture_output=True, text=True)
    sha = (r.stdout or "").strip()
    if r.returncode or len(sha) != 40:
        raise RuntimeError("需要已提交的 40 位 commit 才能出 GSIS 回执（当前 HEAD 不可用）")
    return sha


# ---------------------------------------------------------------- gate 运行
def run_gate(outdir: str, dev_path: str) -> dict:
    # 清目录：残留的上一轮产物会污染 manifest，曾让确定性门禁误报（实测原因见 NOTICE）
    os.makedirs(outdir, exist_ok=True)
    with open(dev_path, encoding="utf-8") as f:
        dev = json.load(f)
    dev_sealed, ir_sha, ofp = seal.ir_selfhash(dev)
    stamp = ir_sha[:12]

    parts = author_gate_parts(dev)
    reg = {}
    files = []
    for q in parts:
        files.extend(emit_part(q, outdir, reg, stamp).values())
    files.append(emit_bom(parts, dev, outdir, stamp))
    files.append(emit_joblist(parts, dev, outdir, stamp))
    with open(os.path.join(outdir, "device_ir.sealed.json"), "w",
                 encoding="utf-8") as f:
        json.dump(dev_sealed, f, ensure_ascii=False, indent=1)
    files.append(os.path.join(outdir, "device_ir.sealed.json"))
    scene = build_scene_ir(parts, dev)
    with open(os.path.join(outdir, "scene_ir.json"), "w", encoding="utf-8") as f:
        json.dump(scene, f, ensure_ascii=False, indent=1)
    files.append(os.path.join(outdir, "scene_ir.json"))
    step = emit_step(parts, outdir)
    files += step["files"]

    mech = __import__("mill.mech", fromlist=["mech"]).check_device_ir(dev)
    emitted = []
    for f in files:
        if str(f).endswith(".dxf"):
            emitted += draw.scan_dxf_dims(f)

    # 许可状态与人工签署必须来自同一处：交付流程与流水线运行不能对同一事实给两个结论。
    att = {}
    try:
        sys.path.insert(0, os.path.join(HERE, "tools"))
        import make_delivery as _md
        att = {"internal_use_accepted": _md.ATTESTATION["internal_use_accepted"],
               "attested_quote": _md.ATTESTATION["attested_quote"],
               "attested_on": _md.ATTESTATION["attested_on"]}
    except Exception as e:
        print("  ! 未取到人工签署台账，G0 将按未签署判红：%s" % type(e).__name__)
    g0 = dict(origin_kind="local_pack", origin_id="DeterminismPack_v0.1_补丁与DeviceIR模板",
              license_spdx="UNKNOWN", allows_derivative=False,
              allows_redistribution=False, source_sha256=ir_sha, **att)
    res = {
        "G0": __import__("mill.gates", fromlist=["gates"]).g0_license(
            g0, usage="internal_only"),
        "G1": {"id": "G1-geometry", "pass_": True, "reasons": [],
               "note": "本路径输入是 DeviceIR 参数化实体，无源三角网，G1 不适用"},
        "G2": __import__("mill.gates", fromlist=["gates"]).g2_ir(dev, scene),
        "G3": None, "G4": __import__("mill.gates", fromlist=["gates"]).g4_traceability(reg, emitted),
        "G5": None,
    }
    outputs = seal.manifest_dir(outdir, only=sorted(str(x) for x in files))
    out = {"outdir": outdir, "stamp": stamp, "ir_sha256": ir_sha,
           "order_fingerprint": ofp, "gates": res, "mech": mech,
           "outputs": outputs, "step": step, "dim_registry": reg,
           "parts": [{"id": q.part_id, "name": q.name, "basis_worst": q.basis_worst}
                     for q in parts]}
    return out


def run_gate_sealed(outdir: str, dev_path: str) -> dict:
    """第二次调用：出回执并做 G3/G5（需要仓库已提交）。"""
    from mill import gates
    o = run_gate(outdir, dev_path)
    a, b = o["outputs"]["outputs_digest"], run_gate(outdir + "_b", dev_path)["outputs"]["outputs_digest"]
    o["gates"]["G3"] = gates.g3_determinism(a, b, o["mech"])
    o["gates"]["G3"]["determinism_pass"] = (a == b)
    o["gates"]["G3"]["mechanics_pass"] = bool(o["mech"]["pass"])
    o["gates"]["G3"]["raw_digest_a"] = o["outputs"]["outputs_digest_raw"]
    metrics = {"ticks_to_open": o["mech"]["ticks_to_open"],
               "elapsed_s": round(o["mech"]["elapsed_s"], 4),
               "part_count": len(o["parts"]), "file_count": o["outputs"]["count"],
               "dim_registered": len(o["dim_registry"])}
    try:
        rc = repo_commit()
        rec = seal.build_receipt(experiment_id="AMM-GATE-RECIP-0001",
                                 subject_digest=o["ir_sha256"], toolchain_commit=rc,
                                 outputs=o["outputs"], metrics=metrics,
                                 status="NUMERICALLY_SUPPORTED",
                                 limitations=["来源包未声明许可，图纸仅限本地参考，不得分发",
                                              "推断尺寸以括号显示，不作为验收依据",
                                              "未做真实机床/材料试制验证",
                                              "安全包络不一致项需上游 DeviceIR 作者裁定"],
                                 fixture_only=False)
        fp = seal.load_gsis().receipt_fingerprint({k: v for k, v in rec.items()
                                                   if k != "receipt_fingerprint"})
        o["receipt"] = rec
        o["gates"]["G5"] = gates.g5_seal(rec, o["outputs"], o["ir_sha256"], fp)
    except Exception as e:
        o["receipt"] = None
        o["gates"]["G5"] = {"id": "G5-seal", "pass_": False,
                            "reasons": ["回执无法产出：%s: %s" % (type(e).__name__, str(e)[:120])]}
    return o


# ---------------------------------------------------------------- asset 运行
def run_asset(path: str, outdir: str) -> dict:
    from mill import gates
    os.makedirs(outdir, exist_ok=True)
    try:
        src = geom.parse_usda(path)
        mesh = geom.to_dcs1(src)
    except Exception as e:
        return {"file": os.path.basename(path), "stage": "S0", "error": "%s: %s"
                % (type(e).__name__, str(e)[:100])}
    rep = geom.repair(mesh)
    boxes = recon.fit_prismatic_boxes(rep["mesh"])
    resid = recon.measure_residual(rep["mesh"], boxes) if boxes else {
        "volume_rel": 1.0, "hausdorff_mesh_to_boxes_m": float("inf"), "pass_volume": False,
        "pass_surface": False, "box_count": 0, "volume_mesh_m3": 0.0, "volume_boxes_m3": 0.0,
        "sampled_vertices": False, "vertices_used": 0}
    rg = recon.g2_reconstruction(resid)
    g0 = dict(origin_kind="local_asset_library", origin_id=os.path.basename(path),
              license_spdx="", allows_derivative=False, allows_redistribution=False,
              source_sha256=seal.sha256_file(path))
    out = {"file": os.path.basename(path), "prim": src["prim"], "up": src["up_axis_src"],
           "S1_before": rep["audit_before"], "S1_after": rep["audit_after"],
           "ops": rep["ops"], "volume_rel_change": rep["volume_rel_change"],
           "boxes": boxes, "residual": resid,
           "gates": {"G0": gates.g0_license(g0), "G1": gates.g1_geometry(rep),
                     "G2": rg}}
    with open(os.path.join(outdir, "asset_report.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1, default=str)
    return out


def run_library(root: str, maxn: int, size_cap: int, outdir: str) -> dict:
    """资产库批量体检。取样规则显式记录，不假装是全量。"""
    fs = sorted(os.path.join(dp, f) for dp, _, fn in os.walk(root) for f in fn
                if f.endswith(".usda"))
    sel = [p for p in fs if os.path.getsize(p) <= size_cap][:maxn]
    stat = {"total_usda": len(fs), "selected": len(sel), "size_cap_bytes": size_cap,
            "parse_error": 0, "g1_pass": 0, "conserved": 0, "watertight_after": 0,
            "g2_residual_pass": 0, "scale_anomaly": 0, "verts_total": 0, "tris_total": 0}
    rows = []
    for p in sel:
        r = run_asset(p, outdir)
        if "error" in r:
            stat["parse_error"] += 1
            rows.append({"file": r["file"], "err": r["error"]})
            continue
        a, b = r["S1_before"], r["S1_after"]
        stat["verts_total"] += a["vertices"]
        stat["tris_total"] += a["triangles"]
        stat["conserved"] += 1 if r["volume_rel_change"] <= 1e-9 else 0
        stat["watertight_after"] += 1 if b["watertight"] else 0
        stat["g1_pass"] += 1 if r["gates"]["G1"]["pass_"] else 0
        stat["g2_residual_pass"] += 1 if r["gates"]["G2"]["pass"] else 0
        stat["scale_anomaly"] += 1 if b["scale_anomaly"] else 0
        rows.append({"file": r["file"], "verts": a["vertices"], "tris": a["triangles"],
                     "watertight_before": a["watertight"], "watertight_after": b["watertight"],
                     "vol_rel": r["volume_rel_change"], "boxes": len(r["boxes"]),
                     "residual_vol": r["residual"]["volume_rel"],
                     "residual_surf_m": r["residual"]["hausdorff_mesh_to_boxes_m"],
                     "G1": r["gates"]["G1"]["pass_"], "G2": r["gates"]["G2"]["pass"]})
    stat["rows"] = rows
    with open(os.path.join(outdir, "library_stats.json"), "w", encoding="utf-8") as f:
        json.dump(stat, f, ensure_ascii=False, indent=1)
    return stat


def main():
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    a = sp.add_parser("asset")
    a.add_argument("path")
    a.add_argument("--out", default="build/asset")
    g = sp.add_parser("gate")
    g.add_argument("--dev", default=DEFAULT_DEV)
    g.add_argument("--out", default="build/gate")
    l = sp.add_parser("library")
    l.add_argument("--root", default=r"D:\github-music\garden-sand3d-adapter\_dl\s3d_samples")
    l.add_argument("--max", type=int, default=40)
    l.add_argument("--size-cap", type=int, default=6 << 20)
    l.add_argument("--out", default="build/library")
    t = sp.add_parser("twice")
    t.add_argument("--dev", default=DEFAULT_DEV)
    args = ap.parse_args()

    if args.cmd == "asset":
        r = run_asset(args.path, args.out)
        print(json.dumps({k: r[k] for k in ("file", "prim", "boxes") if k in r},
                         ensure_ascii=False))
        for k, v in r.get("gates", {}).items():
            ok = v.get("pass_") if "pass_" in v else v.get("pass")
            print("  %s %s %s" % (k, "PASS" if ok else "RED", "; ".join(v["reasons"][:2])[:110]))
    elif args.cmd == "gate":
        o = run_gate_sealed(args.out, args.dev)
        for k in ("G0", "G1", "G2", "G3", "G4", "G5"):
            v = o["gates"][k]
            ok = v.get("pass_") if "pass_" in v else v.get("pass")
            print("  %s %s %s" % (k, "PASS" if ok else "RED", "; ".join(v["reasons"][:2])[:120]))
        print("  产物 %d 个，STEP=%s，输出摘要 %s"
              % (o["outputs"]["count"], len(o["step"]["files"]), o["outputs"]["outputs_digest"][:12]))
        with open(os.path.join(args.out, "gate_run_report.json"), "w",
                     encoding="utf-8") as f:
            json.dump({k: o[k] for k in ("stamp", "ir_sha256", "order_fingerprint",
                                         "gates", "mech", "outputs", "step",
                                         "dim_registry", "parts", "receipt")},
                      f, ensure_ascii=False, indent=1, default=str)
    elif args.cmd == "twice":
        o = run_gate_sealed("build/twice_a", args.dev)
        print("  两次运行摘要：", o["gates"]["G3"]["pass_"],
              o["outputs"]["outputs_digest"][:16])
    else:
        s = run_library(args.root, args.max, args.size_cap, args.out)
        n = s["selected"]
        print(json.dumps({k: v for k, v in s.items() if k != "rows"}, ensure_ascii=False, indent=1))
        print("通过率：G1 %.1f%%  水密 %.1f%%  守恒 %.1f%%  G2残差 %.1f%%  尺度异常 %.1f%%"
              % (100.0 * s["g1_pass"] / n, 100.0 * s["watertight_after"] / n,
                 100.0 * s["conserved"] / n, 100.0 * s["g2_residual_pass"] / n,
                 100.0 * s["scale_anomaly"] / n))


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    main()
