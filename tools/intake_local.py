#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""intake_local.py — 本地私有资产的接入口（链 C10）。

设计意图：把「只自用、不分发」这条边界做成代码，而不是靠人记。
  * 输入目录固定为仓库内 intake_local/，该目录已在 .gitignore 中；
  * 许可轨道恒定 internal_only，且 provenance 标 unverified —— 因为第三方
    解包模型没有可核验的许可依据；
  * distribution 判定**不受签署影响**，永久 RED；
  * 产物写入 build/intake/，同样不入库。
"""
from __future__ import annotations

import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from mill import formats, geom, license as lic_mod, recon, rules, seal  # noqa: E402

IN_DIR = os.path.join(ROOT, "intake_local")
OUT_DIR = os.path.join(ROOT, "build", "intake")
EXTS = (".obj", ".gltf", ".glb", ".stl", ".ply", ".usda", ".dae", ".fbx")


def is_tracked(path):
    """该路径是否被 git 跟踪。私有入口内的文件必须始终为 False。"""
    import subprocess
    return subprocess.run(["git", "-C", ROOT, "ls-files", "--error-unmatch", path],
                          capture_output=True).returncode == 0


def scan():
    if not os.path.isdir(IN_DIR):
        return []
    out = []
    for dp, ds, fs in os.walk(IN_DIR):
        ds[:] = [d for d in ds if d != "__pycache__"]
        for f in fs:
            if f.lower().endswith(EXTS):
                out.append(os.path.join(dp, f))
    return sorted(out)


def process(path):
    try:
        src = formats.load(path)
    except Exception as e:
        return {"file": os.path.basename(path), "stage": "S0", "error": "%s: %s"
                % (type(e).__name__, str(e)[:90])}
    if not src.get("meters_per_unit"):
        src = dict(src, meters_per_unit=1.0)
    if src.get("up_axis_src") in (None, "unknown"):
        src = dict(src, up_axis_src="Z")
    rep = geom.repair(geom.to_dcs1(src))
    a = rep["audit_after"]
    f = rules.features(rep["mesh"], dict(a, volume_rel_change=rep["volume_rel_change"]))
    hit = rules.select(f)
    boxes = recon.fit_prismatic_boxes(rep["mesh"]) if a["watertight"] else []
    res = recon.measure_residual(rep["mesh"], boxes) if boxes else None
    return {"file": os.path.basename(path), "sha256": seal.sha256_file(path),
            "watertight": a["watertight"], "rule": hit["id"],
            "dims_mm": [round((a["bbox_m"][3] - a["bbox_m"][0]) * 1000, 1),
                        round((a["bbox_m"][4] - a["bbox_m"][1]) * 1000, 1),
                        round((a["bbox_m"][5] - a["bbox_m"][2]) * 1000, 1)],
            "residual": None if not res else round(res["volume_rel"], 5),
            "usage_track": "internal_only",
            "provenance": "unverified",
            "distribution": "DENIED"}


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    files = scan()
    print("intake_local 内私有资产", len(files), "个")
    rows = [process(x) for x in files]
    with open(os.path.join(OUT_DIR, "intake_report.json"), "w", encoding="utf-8") as fh:
        json.dump(rows, fh, ensure_ascii=False, indent=1)
    for r in rows[:20]:
        print("   %-34s 水密%-5s 规则%-20s %s mm" % (
            r["file"][:32], r.get("watertight"), r.get("rule", r.get("error", "-")[:18]),
            " x ".join(str(x) for x in r.get("dims_mm", [])) or "-"))
    print("轨道：internal_only（分发永久 DENIED）；报告 -> build/intake/")
    return 0


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    raise SystemExit(main())
