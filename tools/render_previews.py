#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""render_previews.py — 为"出过图"的资产生成源网格三视图，并与图纸配对。

图的性质必须写清楚：**这是我从源网格自渲的几何预览，不是美术效果图**。
资产目录里没有任何官方预览文件（实测 s3d_samples 内图片数 = 0），
用生成模型"补"一张效果图等于伪造证据，所以不做。
"""
import html
import io
import json
import os
import shutil
import sys
import time

items_index = {}

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from mill import draw, formats, geom, render, seal  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
S3D = r"D:\github-music\garden-sand3d-adapter\_dl\s3d_samples"
KH = os.path.join(ROOT, "..", "asset-libraries", "gltf-khronos")


def load_mesh(path):
    """优先按**整个场景**读：sand3d 一个文件常是 6~53 个子网格的装配体。

    实测：旧实现只读第一个 Mesh，把一把椅子（4120 面 / 6 件）读成 12 面，
    于是"残差 0.0000"量的是椅背小板，不是资产本身 —— 结论失真，此处修正。
    """
    if path.lower().endswith(".usda"):
        sc = geom.parse_usda_scene(path)
        if len(sc["meshes"]) > 1:
            src = geom.merge_scene(sc)
        else:
            src = geom.parse_usda(path)
    else:
        src = formats.load(path)
    if not src.get("meters_per_unit"):
        src = dict(src, meters_per_unit=1.0)
    if src.get("up_axis_src") in (None, "unknown"):
        src = dict(src, up_axis_src="Z")
    return geom.to_dcs1(src), src


def main(batch_json, outdir, limit=20):
    os.makedirs(outdir, exist_ok=True)
    b = json.load(io.open(batch_json, encoding="utf-8"))
    rows = [r for r in b["rows"] if r.get("produced")][:limit]
    # 座椅滑轨单独加上（前面演示用的那件）
    rail = None
    for f in sorted(os.listdir(S3D)):
        if "rear_seat_rail" in f:
            rail = os.path.join(S3D, f)
            break
    items = []
    t0 = time.time()
    for r in rows:
        p = os.path.join(S3D, r["f"])
        if not os.path.isfile(p):
            cands = [x for x in os.listdir(S3D) if x.startswith(r["f"][:24])]
            if not cands:
                continue
            p = os.path.join(S3D, cands[0])
        items_index[p] = len(items) + 1
        items.append((p, r))
    if rail:
        items_index[rail] = 99
        items.append((rail, {"f": os.path.basename(rail), "rule": "prismatic-stack",
                             "vol": 0.0, "boxes": 1}))
    made = []
    for p, r in items:
        name = os.path.basename(p)
        stem = "%02d_%s" % (items_index.get(p, 0), os.path.splitext(name)[0][-42:])
        try:
            mesh, src = load_mesh(p)
            rep = geom.repair(mesh)
            sc = geom.parse_usda_scene(p) if p.lower().endswith(".usda") else None
            part_names = [m["name"] for m in (sc or {}).get("meshes", [])][:12]
            info = render.render_asset(rep["mesh"], os.path.join(outdir, stem + ".png"))
            bb = rep["audit_after"]["bbox_m"]
            dims = [round((bb[3] - bb[0]) * 1000, 1), round((bb[4] - bb[1]) * 1000, 1),
                    round((bb[5] - bb[2]) * 1000, 1)]
            made.append({"stem": stem, "file": name, "png": stem + ".png",
                         "sub_meshes": (len(part_names) if part_names
                                        else len(rep["mesh"]["points"]) and 1),
                         "part_names": part_names,
                         "src_sha256": seal.sha256_file(p), "rule": r.get("rule"),
                         "verts": info["verts"], "tris": info["tris"], "dims_mm": dims,
                         "residual_vol": r.get("vol")})
        except Exception as e:
            made.append({"stem": stem, "file": name, "error": "%s: %s"
                         % (type(e).__name__, str(e)[:80])})
    json.dump(made, io.open(os.path.join(outdir, "renders.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print("渲染 %d 件，失败 %d，耗时 %.1fs -> %s"
          % (len([m for m in made if "png" in m]), len([m for m in made if "error" in m]),
             time.time() - t0, outdir))
    return made


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    main(os.path.join(ROOT, "build", "assets", "batch.json"),
         os.path.join(ROOT, "build", "previews"),
         int(sys.argv[1]) if len(sys.argv) > 1 else 20)
