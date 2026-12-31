# -*- coding: utf-8 -*-
"""render.py — 零依赖软件光栅器 + PNG 编码。

用途只有一个：**把源网格本身长什么样画出来**，供人与图纸对照。
因此刻意不用图像模型生成（那是伪造外观），也不贴图（资产多数无材质）。

做法：正交投影 + z-buffer + 平面明暗（法向·光向），三视图并排。
PNG 用手写编码器（zlib 是标准库），无第三方依赖，可在 CI 里跑。
"""
from __future__ import annotations

import math
import struct
import zlib

BG = (248, 248, 250)
BASE = 96
LIGHT = (-0.42, -0.66, 0.62)


def _norm(a, b, c):
    ux, uy, uz = (q - r for q, r in zip(b, a))
    vx, vy, vz = (q - r for q, r in zip(c, a))
    nx, ny, nz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
    n = math.sqrt(nx * nx + ny * ny + nz * nz)
    return (nx / n, ny / n, nz / n) if n > 1e-18 else (0.0, 0.0, 1.0)


def _cam(az, el):
    """返回 (right, up, fwd) 正交基。"""
    ca, sa = math.cos(az), math.sin(az)
    ce, se = math.cos(el), math.sin(el)
    fwd = (-ca * ce, -sa * ce, -se)
    right = (-sa, ca, 0.0)
    # up 必须是 right × fwd：用 fwd × right 会得到左手系基，世界 Z-up 在
    # 屏幕上变成向下，整幅图上下颠倒（对称的岩石/机械件看不出来，
    # 建筑一眼就露馅）。
    up = (right[1] * fwd[2] - right[2] * fwd[1],
          right[2] * fwd[0] - right[0] * fwd[2],
          right[0] * fwd[1] - right[1] * fwd[0])
    return right, up, fwd


def _bbox(pts):
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    zs = [p[2] for p in pts]
    return (min(xs), min(ys), min(zs), max(xs), max(ys), max(zs))


def _project(pts, bb, w, h, az, el, pad=0.08):
    right, up, fwd = _cam(az, el)
    cx = (bb[0] + bb[3]) / 2.0
    cy = (bb[1] + bb[4]) / 2.0
    cz = (bb[2] + bb[5]) / 2.0
    span = max(bb[3] - bb[0], bb[4] - bb[1], bb[5] - bb[2]) or 1.0
    s = min(w, h) * (1.0 - 2 * pad) / span
    out = []
    for (x, y, z) in pts:
        dx, dy, dz = x - cx, y - cy, z - cz
        sx = (dx * right[0] + dy * right[1] + dz * right[2]) * s + w / 2.0
        sy = h / 2.0 - (dx * up[0] + dy * up[1] + dz * up[2]) * s
        dp = dx * fwd[0] + dy * fwd[1] + dz * fwd[2]
        out.append((sx, sy, dp))
    return out


def shade(nrm, base=BASE):
    lv = abs(nrm[0] * LIGHT[0] + nrm[1] * LIGHT[1] + nrm[2] * LIGHT[2])
    v = int(base * (0.42 + 0.58 * lv))
    v = max(38, min(246, v))
    tint = (int(v * 0.93), int(v * 0.97), v)          # 轻微冷色，便于和线稿区分
    return tint


def render_view(w, h, pts, tris, bb, az, el, max_tris=400000):
    buf = [BG] * (w * h)
    zf = [float("inf")] * (w * h)
    P = _project(pts, bb, w, h, az, el)
    tris = tris[:max_tris]
    for (i, j, k) in tris:
        if max(i, j, k) >= len(P) or min(i, j, k) < 0:
            continue
        a, b, c = P[i], P[j], P[k]
        nrm = _norm(pts[i], pts[j], pts[k])
        col = shade(nrm)
        x0 = max(0, int(math.floor(min(a[0], b[0], c[0]))))
        x1 = min(w - 1, int(math.ceil(max(a[0], b[0], c[0]))))
        y0 = max(0, int(math.floor(min(a[1], b[1], c[1]))))
        y1 = min(h - 1, int(math.ceil(max(a[1], b[1], c[1]))))
        d = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
        if abs(d) < 1e-9:
            continue
        inv = 1.0 / d
        for py in range(y0, y1 + 1):
            row = py * w
            for px in range(x0, x1 + 1):
                pxf, pyf = px + 0.5, py + 0.5
                w0 = ((b[0] - pxf) * (c[1] - pyf) - (b[1] - pyf) * (c[0] - pxf)) * inv
                w1 = ((c[0] - pxf) * (a[1] - pyf) - (c[1] - pyf) * (a[0] - pxf)) * inv
                w2 = 1.0 - w0 - w1
                if w0 < -1e-9 or w1 < -1e-9 or w2 < -1e-9:
                    continue
                z = w0 * a[2] + w1 * b[2] + w2 * c[2]
                idx = row + px
                if z < zf[idx]:
                    zf[idx] = z
                    buf[idx] = col
    return buf


def compose(views, vw, vh, gap=6):
    W = vw * len(views) + gap * (len(views) + 1)
    H = vh + gap * 2
    out = [BG] * (W * H)
    for n, vb in enumerate(views):
        ox = gap + n * (vw + gap)
        oy = gap
        for y in range(vh):
            srow = y * vw
            drow = (oy + y) * W + ox
            out[drow:drow + vw] = vb[srow:srow + vw]
    return out, W, H


def write_png(path, w, h, buf):
    raw = bytearray()
    for y in range(h):
        raw.append(0)                                   # filter: None
        row = buf[y * w:(y + 1) * w]
        for (r, g, b) in row:
            raw += bytes((r, g, b))
    def chunk(typ, data):
        c = struct.pack(">I", len(data)) + typ + data
        return c + struct.pack(">I", zlib.crc32(typ + data) & 0xFFFFFFFF)
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n")
        f.write(chunk(b"IHDR", ihdr))
        f.write(chunk(b"IDAT", zlib.compress(bytes(raw), 6)))
        f.write(chunk(b"IEND", b""))
    return path


VIEWS = (("等轴", -0.72, 0.62), ("正视", -1.5708, 0.0), ("俯视", -1.5708, 1.5553))


def render_asset(mesh, path, vw=300, vh=240):
    """三视图拼一张 PNG。返回 {path, views, tris, verts}。"""
    pts = mesh["points"]
    tris = mesh["triangles"]
    if not pts:
        raise ValueError("空网格")
    bb = _bbox(pts)
    views = [render_view(vw, vh, pts, tris, bb, az, el) for _, az, el in VIEWS]
    buf, W, H = compose(views, vw, vh)
    write_png(path, W, H, buf)
    return {"path": path, "width": W, "height": H, "views": [v[0] for v in VIEWS],
            "tris": len(tris), "verts": len(pts)}
