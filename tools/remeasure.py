#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""remeasure.py — 规则族扩展前后的同样本对照。

同一批资产、同一套几何、只换规则表：
  A) 旧口径：只有叠层棱柱（不算孔）
  B) 新口径：规则引擎（叠层棱柱 + 带孔棱柱 + 回转体代理 + 兜底拒绝）
不接受"换样本换出提升"。
"""
from __future__ import annotations

import io
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from mill import formats, geom, recon, rules  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SOURCES = {
    "sand3d": r"D:\github-music\garden-sand3d-adapter\_dl\s3d_samples",
    "assimp": r"D:\github-music\asset-libraries\assimp-testmodels",
    "gltf": r"D:\github-music\asset-libraries\gltf-khronos",
    "gltf_old": r"D:\github-music\asset-libraries\gltf-old",
    "trimesh": r"D:\github-music\asset-libraries\trimesh-models",
}
SIZE_CAP = 8 << 20


def pick(root, n):
    fs = []
    for dp, ds, fns in os.walk(root):
        ds[:] = [d for d in ds if d not in (".git", "__pycache__")]
        for f in fns:
            if formats.sniff(f) in formats.SUPPORTED:
                p = os.path.join(dp, f)
                try:
                    if os.path.getsize(p) <= SIZE_CAP:
                        fs.append(p)
                except OSError:
                    pass
    fs.sort()
    step = max(1, len(fs) // max(1, n))
    return fs[::step][:n]


def one(p):
    try:
        src = formats.load(p)
    except Exception as e:
        return {"stage": "S0_parse", "why": "%s" % type(e).__name__}
    if not src["points"]:
        return {"stage": "S0_empty", "why": "无顶点"}
    if src.get("up_axis_src") == "unknown":
        src = dict(src, up_axis_src="Z")
    mesh = geom.to_dcs1(src)
    rep = geom.repair(mesh)
    a1 = rep["audit_after"]
    if not a1["watertight"]:
        return {"stage": "S1_notwatertight", "old_pass": False, "new_pass": False,
                "rule": "-", "boxes": 0, "holes": 0, "resid_old": 1.0, "resid_new": 1.0,
                "why": "open=%d nonmanifold=%d" % (a1["open_edges"], a1["nonmanifold_edges"])}
    if a1["scale_anomaly"]:
        return {"stage": "S1_scale", "old_pass": False, "new_pass": False, "rule": "-",
                "boxes": 0, "holes": 0, "resid_old": 1.0, "resid_new": 1.0,
                "why": "diag=%.4f m" % a1["bbox_diag_m"]}
    boxes = recon.fit_prismatic_boxes(rep["mesh"])
    r_old = recon.measure_residual(rep["mesh"], boxes) if boxes else {
        "volume_rel": 1.0, "hausdorff_mesh_to_boxes_m": float("inf"),
        "pass_volume": False, "pass_surface": False, "box_count": 0}
    g_old = recon.g2_reconstruction(r_old)
    from mill import holes
    hs = holes.detect(rep["mesh"], a1["bbox_m"])
    r_new = recon.measure_residual(rep["mesh"], boxes, holes_=hs) if boxes else r_old
    f = rules.features(rep["mesh"], dict(a1, volume_rel_change=rep["volume_rel_change"]))
    hit = rules.select(f)
    acc = hit["acceptance"]
    new_ok = (hit["op"] != "reject_not_parametric"
              and r_new["volume_rel"] <= acc["volume_rel_max"]
              and r_new["hausdorff_mesh_to_boxes_m"] <= acc["hausdorff_max_m"])
    return {"stage": "S2_evaluated",
            "old_pass": bool(g_old["pass"]), "new_pass": bool(new_ok),
            "rule": hit["id"], "boxes": len(boxes), "holes": len(hs),
            "resid_old": r_old["volume_rel"], "resid_new": r_new["volume_rel"],
            "hole_vol_m3": r_new.get("volume_holes_m3", 0.0)}


def run(per=60):
    agg = {"n": 0, "old_pass": 0, "new_pass": 0, "gained": [], "by_rule": {},
           "by_src": {}, "stages": {}, "s1_whys": []}
    for sid, root in SOURCES.items():
        if not os.path.isdir(root):
            continue
        st = {"n": 0, "old": 0, "new": 0, "with_holes": 0}
        for p in pick(root, per):
            try:
                r = one(p)
            except Exception:
                continue
            if r is None:
                continue
            stage = r.get("stage", "?")
            agg["stages"][stage] = agg["stages"].get(stage, 0) + 1
            if stage.startswith("S0") or stage.startswith("S1"):
                agg.setdefault("early_whys", []).append(
                    {"file": os.path.basename(p)[:48], "stage": stage,
                     "why": r.get("why", "-")})
                continue          # 未进入 S2 判定的样本不计入通过率分母
            agg["n"] += 1
            st["n"] += 1
            agg["old_pass"] += 1 if r["old_pass"] else 0
            agg["new_pass"] += 1 if r["new_pass"] else 0
            st["old"] += 1 if r["old_pass"] else 0
            st["new"] += 1 if r["new_pass"] else 0
            st["with_holes"] += 1 if r["holes"] else 0
            agg["by_rule"][r["rule"]] = agg["by_rule"].get(r["rule"], 0) + 1
            if r["new_pass"] and not r["old_pass"]:
                agg["gained"].append({"file": os.path.basename(p)[:56], "src": sid,
                                      "holes": r["holes"],
                                      "resid_old": round(r["resid_old"], 4),
                                      "resid_new": round(r["resid_new"], 4),
                                      "rule": r["rule"]})
        agg["by_src"][sid] = st
    n = max(1, agg["n"])
    print("样本 %d 件（同批同几何，只换规则表）" % agg["n"])
    print("旧口径通过 %d = %.1f%%   新口径通过 %d = %.1f%%"
          % (agg["old_pass"], 100.0 * agg["old_pass"] / n,
             agg["new_pass"], 100.0 * agg["new_pass"] / n))
    print("规则命中分布:", agg["by_rule"])
    print("阶段归因:", agg["stages"])
    from collections import Counter as _C
    print("未进 S2 的原因分布:", dict(_C(x["stage"] + " " + x["why"].split(" ")[0] for x in agg["early_whys"])))
    for sid, st in agg["by_src"].items():
        if st["n"]:
            print("  %-9s n=%3d 旧=%3d 新=%3d 检出孔=%d"
                  % (sid, st["n"], st["old"], st["new"], st["with_holes"]))
    print("新通过而旧不通过的样本（前 12）:")
    for g in agg["gained"][:12]:
        print("   %-46s 孔%2d 残差 %.4f -> %.4f  [%s]"
              % (g["file"][:46], g["holes"], g["resid_old"], g["resid_new"], g["rule"]))
    out = os.path.join(ROOT, "build", "remeasure.json")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    json.dump(agg, io.open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("明细 ->", out)
    return agg


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    run(int(sys.argv[1]) if len(sys.argv) > 1 else 60)
