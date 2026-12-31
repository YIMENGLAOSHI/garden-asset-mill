#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""export.py — 把本地资产库变成可投喂大模型的语料 + 带许可证据的来源台账。

学自 score-universal-ir 的两条纪律：
  * `corpus/expand.py`：每条语料登记来源与许可，许可不过的**根本不进语料**；
  * 语料是训练资产，不是在线接口拉来的黑盒 —— 这里全部由本地字节现算。
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from mill import formats, geom, recon, rules  # noqa: E402
from mill import license as lic_mod          # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

SOURCES = [
    {"id": "sand3d-samples", "kind": "game_asset_library",
     "root": r"D:\github-music\garden-sand3d-adapter\_dl\s3d_samples",
     "origin": "Sandflow / sand3d 导出样本（本地既有）",
     "license_spdx": None},
    {"id": "assimp-testmodels", "kind": "multi_format_test_corpus",
     "root": r"D:\github-music\asset-libraries\assimp-testmodels",
     "origin": "https://github.com/assimp/assimp test/models",
     "license_spdx": None},
    {"id": "bosl2", "kind": "parametric_cad",
     "root": r"D:\github-music\asset-libraries\scad3dlib",
     "origin": "https://github.com/revarbat/BOSL2",
     "license_spdx": None},
    {"id": "gltf-khronos", "kind": "engine_ready_gltf",
     "root": r"D:\github-music\asset-libraries\gltf-khronos",
     "origin": "https://github.com/KhronosGroup/glTF-Sample-Assets",
     "license_spdx": None},
    {"id": "gltf-old", "kind": "engine_ready_gltf",
     "root": r"D:\github-music\asset-libraries\gltf-old",
     "origin": "https://github.com/KhronosGroup/glTF-Sample-Models",
     "license_spdx": None},
    {"id": "trimesh-models", "kind": "general_mesh_library",
     "root": r"D:\github-music\asset-libraries\trimesh-models",
     "origin": "https://github.com/mikedh/trimesh models",
     "license_spdx": None},
]
DERIV_OK = {"MIT", "Apache-2.0", "CC0-1.0", "BSD-3-Clause", "BSD-2-Clause",
            "ISC", "OFL-1.1", "CC-BY-4.0", "Zlib"}
LICENSE_NAMES = {
    "许可，不保证": "MIT", "mit": "MIT", "apache": "Apache-2.0",
    "cc0": "CC0-1.0", "bsd": "BSD-3-Clause", "isc": "ISC",
}


def detect_license(root: str):
    """从**本地** LICENSE 文件判许可，不查在线 API。返回 (spdx, 证据) 。"""
    for dp, ds, fs in os.walk(root):
        ds[:] = [d for d in ds if d not in (".git", "__pycache__", "node_modules")][:1]
        for f in fs:
            if f.upper().startswith(("LICENSE", "COPYING", "UNLICENSE")):
                p = os.path.join(dp, f)
                txt = io.open(p, encoding="utf-8", errors="replace").read(4000)
                h = hashlib.sha256(io.open(p, "rb").read()).hexdigest()
                low = txt.lower()
                spdx = None
                for k, v in LICENSE_NAMES.items():
                    if k in low:
                        spdx = v
                        break
                if spdx is None and "creative commons" in low:
                    spdx = "CC-BY-4.0" if "attribution" in low else "CC (未细分)"
                return spdx or "UNKNOWN", {"file": os.path.relpath(p, root)
                                           .replace(os.sep, "/"), "sha256": h,
                                           "head": " ".join(txt.split())[:120]}
    return "NOT_FOUND", {}


def sha256_bytes(b):
    return hashlib.sha256(b).hexdigest()


def features_row(mesh, audit, rep, rule_res, residual):
    f = rules.features(rep["mesh"], dict(audit, volume_rel_change=rep["volume_rel_change"]))
    f["rule_id"] = rule_res.get("rule_id")
    f["boxes"] = residual.get("box_count", 0)
    f["volume_rel"] = residual.get("volume_rel")
    f["surf_m"] = residual.get("hausdorff_mesh_to_boxes_m")
    f["label_prismatic"] = 1 if residual.get("pass_volume") and residual.get("pass_surface") else 0
    f["watertight"] = 1 if audit["watertight"] else 0
    f["conserved"] = 1 if rep["conserved"] else 0
    return f


def export(max_per_source=140, size_cap=8 << 20, outdir=None):
    outdir = outdir or os.path.join(ROOT, "corpus", "out")
    os.makedirs(outdir, exist_ok=True)
    rows, srcs, skipped = [], {}, []
    for s in SOURCES:
        root = s["root"]
        if not os.path.isdir(root):
            skipped.append({"id": s["id"], "why": "目录不存在（下载未完成或失败）"})
            continue
        spdx, ev = detect_license(root)
        # 根目录许可只作记录：Khronos 样本库是**逐模型**标许可的，
        # 按根目录一刀切会把可派生样本整族丢掉，也会把专有样本整族放行。
        srcs[s["id"]] = dict(s, root_license_spdx=spdx, license_evidence=ev,
                             license_mode="per_model")
        files = []
        for dp, ds, fs in os.walk(root):
            ds[:] = [d for d in ds if d not in (".git", "__pycache__")]
            for f in fs:
                if formats.sniff(f) in formats.SUPPORTED:
                    p = os.path.join(dp, f)
                    try:
                        if os.path.getsize(p) <= size_cap:
                            files.append(p)
                    except OSError:
                        pass
        files.sort()
        files = files[:max_per_source]
        by_lic, got = {}, 0
        for p in files:
            try:
                src = formats.load(p)
                if not src["points"]:
                    continue
                if s["id"] == "trimesh-models" and src.get("src_units") == "mm_assumed":
                    src = formats.normalize_units(src, "mm_assumed")
                if src.get("up_axis_src") in ("unknown",):
                    src = dict(src, up_axis_src="Z")
                mesh = geom.to_dcs1(src) if src.get("up_axis_src") in ("Z", "Y", "-Z", "-Y") \
                    else geom.to_dcs1(dict(src, up_axis_src="Z"))
                rep = geom.repair(mesh)
                a0, a1 = rep["audit_before"], rep["audit_after"]
                boxes = recon.fit_prismatic_boxes(rep["mesh"]) if a1["watertight"] else []
                resid = recon.measure_residual(rep["mesh"], boxes) if boxes else {
                    "volume_rel": 1.0, "hausdorff_mesh_to_boxes_m": float("inf"),
                    "pass_volume": False, "pass_surface": False, "box_count": 0}
                # 注意：特征必须与**修复后**的网格配套。早期版本传 a0，
                # 导致 weld 前的开边把 watertight 判成 False，棱柱规则永远命不中。
                feats = features_row(mesh, a1, rep, {"rule_id": None}, resid)
                rset = rules.load_rules()
                hit = rules.select(feats, rset)
                feats["rule_id"] = hit["id"]
                feats["rel_path"] = os.path.relpath(p, root).replace(os.sep, "/")
                feats["source_id"] = s["id"]
                feats["ext"] = formats.sniff(p)
                feats["verts"] = a0["vertices"]
                feats["tris"] = a0["triangles"]
                L = lic_mod.resolve(p, root)
                feats["license_spdx"] = L["spdx"]
                feats["allows_derivative"] = L["allows_derivative"]
                by_lic[L["spdx"]] = by_lic.get(L["spdx"], 0) + 1
                if L["allows_derivative"]:
                    rows.append(feats)
                    got += 1
                else:
                    skipped.append({"id": s["id"], "file": p,
                                    "why": "许可 %s 不允许派生或证据不足：不入语料"
                                           % L["spdx"]})
            except Exception as e:
                skipped.append({"id": s["id"], "why": "%s: %s" % (type(e).__name__,
                                                                 str(e)[:70]), "file": p})
        print("  %-18s 扫描 %3d  许可分布 %s  入语料 %d"
              % (s["id"], len(files),
                 " ".join("%s:%d" % kv for kv in sorted(by_lic.items())), got))

    j = os.path.join(outdir, "mesh2ir.jsonl")
    buf = "\n".join(json.dumps(r, ensure_ascii=False, sort_keys=True) for r in rows)
    io.open(j, "w", encoding="utf-8").write(buf + ("\n" if buf else ""))
    io.open(os.path.join(outdir, "sources.json"), "w", encoding="utf-8").write(
        json.dumps(srcs, ensure_ascii=False, indent=1))
    io.open(os.path.join(outdir, "skipped.json"), "w", encoding="utf-8").write(
        json.dumps(skipped[:400], ensure_ascii=False, indent=1))
    dig = sha256_bytes(buf.encode("utf-8"))
    io.open(os.path.join(outdir, "mesh2ir.jsonl.sha256"), "w", encoding="utf-8").write(dig + "\n")
    pos = sum(r["label_prismatic"] for r in rows)
    stat = {"rows": len(rows), "label_prismatic_pos": pos,
            "pos_rate_percent": round(100.0 * pos / len(rows), 2) if rows else 0.0,
            "by_source": {k: len([r for r in rows if r["source_id"] == k]) for k in srcs},
            "by_ext": {k: len([r for r in rows if r.get("ext") == k])
                       for k in {r.get("ext") for r in rows}},
            "jsonl_sha256": dig, "skipped": len(skipped)}
    io.open(os.path.join(outdir, "corpus_stats.json"), "w", encoding="utf-8").write(
        json.dumps(stat, ensure_ascii=False, indent=1))
    print("\n语料 %d 条，正例 %d (%.2f%%)，台账 sha256=%s"
          % (stat["rows"], stat["label_prismatic_pos"], stat["pos_rate_percent"], dig[:16]))
    print("按来源:", stat["by_source"])
    print("按格式:", stat["by_ext"])
    return stat


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    export(max_per_source=int(os.environ.get("MAXP", "140")))
