#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""make_videos.py — 把渲染帧编成 mp4（交付里的"效果"部分必须可复算）。

之前 mp4 是临时脚本产的、不在仓里，等于交付物不可复现；这里固化成工具。
朝向依赖 mill/render.py 的相机基（该基在此前是手性反的，图会上下颠倒）。
"""
from __future__ import annotations

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))

from mill import formats, render  # noqa: E402

FPS = 60


def encode(pngs, out, fps=FPS, cw=1280, chh=720):
    import imageio_ffmpeg
    import numpy as np
    from PIL import Image
    if not pngs:
        print("无帧可编")
        return None
    w = imageio_ffmpeg.write_frames(
        out, (cw, chh), fps=fps, codec="libx264",
        output_params=["-pix_fmt", "yuv420p", "-crf", "20"])
    w.send(None)
    for p in pngs:
        im = Image.open(p).convert("RGB")
        im.thumbnail((cw, chh), Image.LANCZOS)
        cv = Image.new("RGB", (cw, chh), (246, 247, 250))
        cv.paste(im, ((cw - im.width) // 2, (chh - im.height) // 2))
        w.send(np.asarray(cv).tobytes())
    w.close()
    return out


def gate_cycle(frames_dir, out):
    d = os.path.join(frames_dir, "png")
    pngs = sorted(os.path.join(d, f) for f in os.listdir(d) if f.endswith(".png"))
    print("机构循环帧", len(pngs))
    return encode(pngs, out)


def turntable(stl, out, n=48, w=760, h=560):
    src = formats.read_stl(stl)
    mpu = src.get("meters_per_unit") or 0.001
    pts = [(x * mpu, y * mpu, z * mpu) for x, y, z in src["points"]]
    tris = src["triangles"]
    bb = render._bbox(pts)
    tmp = os.path.join(ROOT, "build", "tt")
    os.makedirs(tmp, exist_ok=True)
    pngs = []
    for i in range(n):
        az = -2 * 3.141592653589793 * i / n
        buf = render.render_view(w, h, pts, tris, bb, az, 0.30)
        p = os.path.join(tmp, "t_%03d.png" % i)
        render.write_png(p, w, h, buf)
        pngs.append(p)
    print("转台帧", len(pngs))
    return encode(pngs, out, fps=24, cw=w, chh=h)


if __name__ == "__main__":
    import argparse
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    ap = argparse.ArgumentParser()
    ap.add_argument("--frames", default=os.path.join(ROOT, "build", "frames"))
    ap.add_argument("--stl", default="", help="要做转台的模型（如稻妻城装配体）")
    ap.add_argument("--outdir", required=True)
    a = ap.parse_args()
    os.makedirs(a.outdir, exist_ok=True)
    r1 = gate_cycle(a.frames, os.path.join(a.outdir, "gate_cycle.mp4"))
    r2 = turntable(a.stl, os.path.join(a.outdir, "turntable.mp4")) if a.stl else None
    for x in (r1, r2):
        if x:
            print("  %s  %.0f KB" % (x, os.path.getsize(x) / 1024))
