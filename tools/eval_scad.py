#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""eval_scad.py — OpenSCAD 求值桥（C8 链）。

C8 之前是 declared_not_run：本机无求值器。现已装 OpenSCAD 并按官方 sha512 校验，
本脚本把 .scad 求值成 STL，交给 S1 起的通用链，避免为 C8 另写一套几何口径。
"""
import json
import os
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from mill import formats, geom, recon, rules  # noqa: E402

CANDIDATES = [
    os.environ.get("OPENSCAD_EXE", ""),
    r"D:\github-music\bin\openscad\OpenSCAD-2026.10.05-x86-64\openscad.exe",
    shutil.which("openscad") or "",
]
LIBS = [p for p in ['D:\\github-music\\asset-libraries\\scad3dlib\\BOSL2-master'] if p]


def find_exe():
    for c in CANDIDATES:
        if c and os.path.isfile(c):
            return c
    return None


def eval_scad(scad, out_stl, defs=None, timeout=600):
    exe = find_exe()
    if not exe:
        return {"ok": False, "why": "OpenSCAD 未安装（C8 阻塞原因）"}
    cmd = [exe, "-o", out_stl]
    for lib in LIBS:
        if os.path.isdir(lib):
            cmd += ["--add-library", lib]
    for k, v in (defs or {}).items():
        cmd += ["-D", "%s=%s" % (k, v)]
    cmd.append(scad)
    # 必须按字节捕获：OpenSCAD 在中文 Windows 上会输出 GBK 提示，
    # 用 text=True 直接解码会抛 UnicodeDecodeError（实测踩过）。
    r = subprocess.run(cmd, capture_output=True, timeout=timeout)
    err = (r.stderr or b"").decode("utf-8", "replace")
    if "�" in err:
        err = (r.stderr or b"").decode("gbk", "replace")
    ok = r.returncode == 0 and os.path.isfile(out_stl)
    return {"ok": ok, "rc": r.returncode, "stderr": err[-300:],
            "stl": out_stl if ok else None, "exe": os.path.basename(exe)}


def chain(stl, outdir):
    os.makedirs(outdir, exist_ok=True)
    src = formats.read_stl(stl)
    mesh = geom.to_dcs1(dict(src, up_axis_src="Z"))
    rep = geom.repair(mesh)
    a1 = rep["audit_after"]
    f = rules.features(rep["mesh"], dict(a1, volume_rel_change=rep["volume_rel_change"]))
    hit = rules.select(f)
    boxes = recon.fit_prismatic_boxes(rep["mesh"]) if a1["watertight"] else []
    resid = recon.measure_residual(rep["mesh"], boxes) if boxes else None
    out = {"watertight": a1["watertight"], "rule": hit["id"],
           "boxes": len(boxes), "dims_mm": [round((a1["bbox_m"][3] - a1["bbox_m"][0]) * 1000, 1),
                                            round((a1["bbox_m"][4] - a1["bbox_m"][1]) * 1000, 1),
                                            round((a1["bbox_m"][5] - a1["bbox_m"][2]) * 1000, 1)],
           "residual_vol": None if not resid else round(resid["volume_rel"], 5),
           "g2_pass": None if not resid else bool(recon.g2_reconstruction(resid)["pass"])}
    json.dump(out, open(os.path.join(outdir, "c8_report.json"), "w",
                        encoding="utf-8"), ensure_ascii=False, indent=1)
    return out


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    print("exe:", find_exe())
