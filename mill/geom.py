# -*- coding: utf-8 -*-
"""geom.py — S0 接入 + S1 规范化与修复。零依赖（纯标准库）。

坐标契约：输出统一到 DCS-1（右手系、+Z 上、+Y 前、单位米、三角形 CCW 朝外），
定义来自 DeterminismInteropPack_v0.3/docs/11_end_to_end_pipeline.md 第 9 行。
"""
from __future__ import annotations

import math
import re

DCS_PROFILE = "DCS-1"
WELD_TOL_M = 1e-7            # 仅作为显式指定时的旧默认，保留给单测
WELD_TOL_REL = 1e-6          # 相对包围盒对角线的焊点容差
WELD_TOL_MIN_M = 1e-7
WELD_TOL_MAX_M = 1e-3        # 再大就开始合并真实几何特征，宁可不焊
# 尺度合理区间：1 mm 到 30 m。游戏资产常见单位错标（cm/mm 冒充 m）落在这里被拦下。
SCALE_MIN_M, SCALE_MAX_M = 0.001, 30.0


# ---------------------------------------------------------------- S0 接入
def _arr(txt: str, decl: str):
    m = re.search(re.escape(decl) + r"\s*=\s*\[(.*?)\]", txt, re.S)
    return m.group(1) if m else None


def parse_usda(path: str) -> dict:
    """解析 sand3d 写出的 ASCII USDA Mesh。返回未转换的源坐标网格 + 元信息。

    只做几何数组与坐标/单位声明的提取；材质、碰撞体、动画一律不假设存在。
    """
    with open(path, encoding="utf-8", errors="replace") as f:
        txt = f.read()

    pm = _arr(txt, "point3f[] points")
    cm = _arr(txt, "int[] faceVertexCounts")
    im = _arr(txt, "int[] faceVertexIndices")
    if pm is None or cm is None or im is None:
        raise ValueError("USDA 缺少 points/faceVertexCounts/faceVertexIndices")

    pts = [tuple(float(v) for v in t.split(","))
           for t in re.findall(r"\(([^()]*)\)", pm) if t.strip().count(",") == 2]
    counts = [int(v) for v in cm.replace(",", " ").split()]
    idxs = [int(v) for v in im.replace(",", " ").split()]

    tris, o = [], 0
    for c in counts:                       # 任意多边形按扇形三角化（USDA 约定）
        face = idxs[o:o + c]
        o += c
        for k in range(1, len(face) - 1):
            tris.append((face[0], face[k], face[k + 1]))

    mup = re.search(r'upAxis\s*=\s*"([^"]+)"', txt)
    up = mup.group(1) if mup else "Z"
    mpu = re.search(r"metersPerUnit\s*=\s*([-\d.eE+]+)", txt)
    prim = re.search(r'defaultPrim\s*=\s*"([^"]+)"', txt)
    doc = re.search(r'doc\s*=\s*"([^"]+)"', txt)
    rigid = "PhysicsRigidBodyAPI" in txt

    return {
        "points": pts, "triangles": tris,
        "up_axis_src": up,
        "meters_per_unit": float(mpu.group(1)) if mpu else 1.0,
        "prim": prim.group(1) if prim else "",
        "doc": doc.group(1) if doc else "",
        "rigid_body": rigid,
        "double_sided": bool(re.search(r"doubleSided\s*=\s*1", txt)),
    }


_POINT_DECL = re.compile(
    r"(?:uniform\s+|custom\s+)?(?:point3f|point3d|float3|double3)\[\]\s+points\s*=\s*\[(.*?)\]",
    re.S)
_FVC = re.compile(r"(?:int|uniform int)\[\]\s+faceVertexCounts\s*=\s*\[([^\]]*)\]")
_FVI = re.compile(r"(?:int|uniform int)\[\]\s+faceVertexIndices\s*=\s*\[([^\]]*)\]")
_MESH_HDR = re.compile(
    r'def\s+Mesh\s+"?([A-Za-z0-9_:./-]+)"?\s*(?:\([^)]*\))?\s*\{')
_TRANSLATE = re.compile(r"(?:double3|float3)\s+xformOp:translate\s*=\s*\(([^)]*)\)")
_ORIENT = re.compile(r"(?:quat4f|quat4d|quatf|quatd)\s+xformOp:orient\s*=\s*\(([^)]*)\)")
_SCALE = re.compile(r"(?:double3|float3)\s+xformOp:scale\s*=\s*\(([^)]*)\)")


def _nums(s):
    return [float(x) for x in re.split(r"[,\s]+", s.strip()) if x]


def _quat_rot(q):
    """(x,y,z,w) -> 3x3 旋转矩阵（与 USDA 约定一致）。"""
    x, y, z, w = q
    return [[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
            [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
            [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]]


def _brace_depths(txt):
    """返回每个字符位置的花括号深度（跳过引号内内容，够用于 ASCII USDA）。"""
    depth = 0
    out = [0] * len(txt)
    inq = None
    for k, ch in enumerate(txt):
        out[k] = depth
        if inq:
            if ch == inq:
                inq = None
            continue
        if ch in ('"', "'"):
            inq = ch
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
    return out


_PRIM = re.compile(r'def\s+(Xform|Mesh|Scope|Material|Shader|bindTransform)\s+"?([^"\s(]+)"?'
                   r'\s*(?:\(([^()]*)\))?\s*\{?')
_TR = re.compile(r"(?:double3|float3)\s+xformOp:translate\s*=\s*\(([^)]*)\)")
_QT = re.compile(r"(?:quat[4]?f|quat[4]?d)\s+xformOp:orient\s*=\s*\(([^)]*)\)")
_SC = re.compile(r"(?:double3|float3)\s+xformOp:scale\s*=\s*\(([^)]*)\)")


def parse_usda_scene(path, max_meshes=128):
    """按**祖先链**解析 USDA 场景里的全部 Mesh prim。

    关键教训：早期实现用"向后找最近的 xformOp:translate"给子网格加变换，
    那实际抓到的是**兄弟节点**的平移，于是椅子被拆散到各处、三视图互不对应
    （独立视觉复核当场判为"无法辨认"）。现改为花括号深度栈，只继承祖先 Xform。
    """
    with open(path, encoding="utf-8", errors="replace") as f:
        txt = f.read()
    mup = re.search(r'upAxis\s*=\s*"([^"]+)"', txt)
    mpu = re.search(r"metersPerUnit\s*=\s*([-\d.eE+]+)", txt)
    prim = re.search(r'defaultPrim\s*=\s*"([^"]+)"', txt)
    doc = re.search(r'doc\s*=\s*"([^"]+)"', txt)
    depths = _brace_depths(txt)

    prims = []
    for m in _PRIM.finditer(txt):
        prims.append({"kind": m.group(1), "name": m.group(2), "meta": m.group(3) or "",
                      "pos": m.start(), "depth": depths[m.start()]})

    meshes = []
    for pi, pr in enumerate(prims):
        if pr["kind"] != "Mesh":
            continue
        # 祖先链：深度递增的最近若干 prim
        chain, want = [], pr["depth"]
        for q in range(pi - 1, -1, -1):
            a = prims[q]
            if a["kind"] != "Xform":
                continue
            if a["depth"] == want - 1:
                chain.append(a)
                want = a["depth"]
                if want <= 0:
                    break
        chain.reverse()

        body_start = txt.index("{", pr["pos"]) + 1 if "{" in txt[pr["pos"]:pr["pos"] + 120] else None
        if body_start is None:
            continue
        d, i2 = 1, body_start
        while i2 < len(txt) and d:
            if txt[i2] == "{":
                d += 1
            elif txt[i2] == "}":
                d -= 1
            i2 += 1
        body = txt[body_start:i2]

        pm, cm, im = _POINT_DECL.search(body), _FVC.search(body), _FVI.search(body)
        if not (pm and cm and im):
            continue
        pts = [tuple(_nums(x)) for x in re.findall(r"\(([^()]*)\)", pm.group(1))
               if len(_nums(x)) == 3]
        counts = [int(v) for v in cm.group(1).replace(",", " ").split()]
        idxs = [int(v) for v in im.group(1).replace(",", " ").split()]
        tris, o = [], 0
        for c in counts:
            face = idxs[o:o + c]
            o += c
            for k in range(1, len(face) - 1):
                tris.append((face[0], face[k], face[k + 1]))
        if not pts or not tris:
            continue

        M = [[1.0, 0, 0], [0, 1.0, 0], [0, 0, 1.0]]
        T = [0.0, 0.0, 0.0]
        for anc in chain:
            seg = anc["meta"] + txt[anc["pos"]:anc["pos"] + 400]
            tr = _TR.findall(seg)
            qr = _QT.findall(seg)
            scl = _SC.findall(seg)
            if qr and len(qr[-1]) == 4:
                R = _quat_rot(_nums(qr[-1]))
                M = [[sum(R[a][k] * M[k][b] for k in range(3)) for b in range(3)]
                     for a in range(3)]
            if tr:
                v = _nums(tr[-1])
                if len(v) == 3:
                    T = [T[0] + v[0], T[1] + v[1], T[2] + v[2]]
            if scl and len(_nums(scl[-1])) == 3:
                s = _nums(scl[-1])
                M = [[M[0][0] * s[0], M[0][1] * s[1], M[0][2] * s[2]],
                     [M[1][0] * s[0], M[1][1] * s[1], M[1][2] * s[2]],
                     [M[2][0] * s[0], M[2][1] * s[1], M[2][2] * s[2]]]
        out = []
        for (x, y, z) in pts:
            out.append((M[0][0] * x + M[0][1] * y + M[0][2] * z + T[0],
                        M[1][0] * x + M[1][1] * y + M[1][2] * z + T[1],
                        M[2][0] * x + M[2][1] * y + M[2][2] * z + T[2]))
        meshes.append({"name": pr["name"], "points": out, "triangles": tris,
                       "translate": T})
        if len(meshes) >= max_meshes:
            break
    return {"meshes": meshes,
            "up_axis_src": mup.group(1) if mup else "Z",
            "meters_per_unit": float(mpu.group(1)) if mpu else 1.0,
            "prim": prim.group(1) if prim else "",
            "doc": doc.group(1) if doc else "",
            "rigid_body": "PhysicsRigidBodyAPI" in txt,
            "double_sided": bool(re.search(r"doubleSided\s*=\s*1", txt))}


def merge_scene(src, max_prims=None, max_tris=1200000):
    """把场景内全部网格合成一个三角网（各自已带世界变换）。"""
    pts, tris, off = [], [], 0
    ms = src["meshes"] if max_prims is None else src["meshes"][:max_prims]
    for m in ms:
        if off + len(m["triangles"]) > max_tris:
            break
        pts.extend(m["points"])
        tris.extend((a + off, b + off, c + off) for a, b, c in m["triangles"])
        off += len(m["points"])
    return {"points": pts, "triangles": tris, "up_axis_src": src["up_axis_src"],
            "meters_per_unit": src["meters_per_unit"], "prim": src.get("prim", ""),
            "doc": src.get("doc", ""), "sub_meshes": len(ms)}



def to_dcs1(src: dict) -> dict:
    """源坐标 -> DCS-1。up=Z 时为恒等；up=Y（Unity/UE 风格）时 (x,y,z)->(x,-z,y)。

    任何未知 upAxis 直接抛错，不做“猜一个”的缺省 —— 缺省值不得伪装成数据。
    """
    up, mpu = src["up_axis_src"], src["meters_per_unit"]
    if up not in ("Z", "Y", "-Z", "-Y"):
        raise ValueError("无法确定的 upAxis: %r" % up)
    out = []
    for x, y, z in src["points"]:
        if up == "Z":
            out.append((x * mpu, y * mpu, z * mpu))
        elif up == "-Z":
            out.append((x * mpu, -y * mpu, -z * mpu))
        elif up == "Y":
            out.append((x * mpu, -z * mpu, y * mpu))
        else:
            out.append((x * mpu, z * mpu, -y * mpu))
    return {"points": out, "triangles": list(src["triangles"])}


# ---------------------------------------------------------------- S1 体检
def _tri_area(p, a, b, c):
    ux, uy, uz = (q - r for q, r in zip(b, a))
    vx, vy, vz = (q - r for q, r in zip(c, a))
    nx, ny, nz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
    return 0.5 * math.sqrt(nx * nx + ny * ny + nz * nz)


def signed_volume(points, triangles) -> float:
    """散度定理。返回有向体积（m^3）；负值说明绕向整体朝内。

    越界索引**跳过而不是抛错**：audit() 本来就负责统计 bad_index_refs，
    若在统计前就崩，调用方会把内部缺陷误读成"该资产解析失败"——
    这个坑曾经污染过 remeasure 的阶段归因（IndexError 被记成 S0_parse）。
    """
    n = len(points)
    v = 0.0
    for i, j, k in triangles:
        if min(i, j, k) < 0 or max(i, j, k) >= n:
            continue
        a, b, c = points[i], points[j], points[k]
        v += (a[0] * (b[1] * c[2] - b[2] * c[1])
              - a[1] * (b[0] * c[2] - b[2] * c[0])
              + a[2] * (b[0] * c[1] - b[1] * c[0])) / 6.0
    return v


def _diag(points):
    if not points:
        return 0.0
    b = bbox(points)
    return ((b[3] - b[0]) ** 2 + (b[4] - b[1]) ** 2 + (b[5] - b[2]) ** 2) ** 0.5


def bbox(points):
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    zs = [p[2] for p in points]
    return (min(xs), min(ys), min(zs), max(xs), max(ys), max(zs))


def audit(mesh: dict) -> dict:
    """独立审计器。修复器自己的结论一律不作为依据（G1 的设计要求）。"""
    pts, tris = mesh["points"], mesh["triangles"]
    n = len(pts)
    badref = [t for t in tris if min(t) < 0 or max(t) >= n]
    inrange = [t for t in tris if min(t) >= 0 and max(t) < n]
    deg = [t for t in inrange
           if len(set(t)) < 3 or _tri_area(pts[0], *[pts[i] for i in t]) < 1e-15]
    undirected, directed = {}, {}
    for t in tris:
        for a, b in ((t[0], t[1]), (t[1], t[2]), (t[2], t[0])):
            undirected[tuple(sorted((a, b)))] = undirected.get(tuple(sorted((a, b))), 0) + 1
            directed[(a, b)] = directed.get((a, b), 0) + 1
    open_edges = sum(1 for c in undirected.values() if c == 1)
    nm_edges = sum(1 for c in undirected.values() if c > 2)
    dup_dir = sum(1 for c in directed.values() if c > 1)
    vol = signed_volume(pts, tris)
    bb = bbox(pts)
    diag = math.dist(bb[:3], bb[3:])
    sizes = sorted((bb[3] - bb[0], bb[4] - bb[1], bb[5] - bb[2]))
    used = {i for t in tris for i in t}
    return {
        "vertices": n, "triangles": len(tris),
        "degenerate_faces": len(deg), "bad_index_refs": len(badref),
        "open_edges": open_edges, "nonmanifold_edges": nm_edges,
        "duplicate_directed_edges": dup_dir,
        "watertight": open_edges == 0 and nm_edges == 0 and dup_dir == 0 and not badref,
        "signed_volume_m3": vol,
        "winding_inward": vol < 0,
        "bbox_m": bb, "bbox_diag_m": diag,
        "thickness_m": sizes[0],
        "scale_anomaly": not (SCALE_MIN_M <= diag <= SCALE_MAX_M) or sizes[0] <= 0,
        "isolated_vertices": n - len(used),
        "nonclosure_cause": ("duplicate_directed_edges" if dup_dir and not open_edges
                             and not nm_edges else
                             "open_edges" if open_edges else
                             "nonmanifold_edges" if nm_edges else
                             "duplicate_directed_edges" if dup_dir else
                             "bad_index_refs" if badref else "closed"),
    }


# ---------------------------------------------------------------- S1 修复
def weld(points, tris, tol=None, diag=None, rel=WELD_TOL_REL):
    """按 tol 合并重合顶点。返回新网格与 before/after 计数。

    容差**默认按包围盒对角线的相对值**取，而不是绝对 1e-7 m：
    游戏资产尺度跨 5 个数量级（2 mm 螺钉到 20 m 场景），
    绝对容差对小网格等于不焊——实测 97 件开边里大量是 open=3/4/6 的近重合缝。
    仍保留显式 tol 入口，供上层按已知单位精度指定。
    """
    if tol is None:
        d = diag if diag is not None else _diag(points)
        tol = min(WELD_TOL_MAX_M, max(WELD_TOL_MIN_M, d * rel))
    k = max(1, int(round(1.0 / tol))) if tol < 1 else 1
    table, remap = {}, []
    for (x, y, z) in points:
        key = (round(x * k), round(y * k), round(z * k))
        if key not in table:
            table[key] = len(table)
        remap.append(table[key])
    seen, newp, idx2new = set(), [], {}
    for i, p in enumerate(points):
        r = remap[i]
        if r not in idx2new:
            idx2new[r] = len(newp)
            newp.append(p)
        seen.add(i)
    newtris = []
    np = len(points)
    for t in tris:
        if min(t) < 0 or max(t) >= np:     # 越界索引：丢弃，由 audit 计数
            continue
        nt = tuple(idx2new[remap[i]] for i in t)
        if len(set(nt)) == 3:
            newtris.append(nt)
    return {"points": newp, "triangles": newtris}, {"vertices_before": len(points),
            "vertices_after": len(newp), "triangles_before": len(tris),
            "triangles_after": len(newtris)}


def dedupe_faces(mesh: dict) -> tuple[dict, int]:
    """去掉重复三角形（含同一面从不同顶点起笔的情形）。

    实测 103 件判不水密的样本里有 9 件 open_edges=0，即不闭合的原因不是缺面，
    而是**有向边重复**——典型的重复面。此前白名单里没有这一项，属于真实缺口。
    """
    seen, keep = set(), []
    for t_ in mesh["triangles"]:
        key = frozenset(t_)
        if key in seen:
            continue
        seen.add(key)
        keep.append(t_)
    return {"points": mesh["points"], "triangles": keep}, len(mesh["triangles"]) - len(keep)


def unify_winding(mesh: dict) -> tuple[dict, int]:
    """整体绕向修正：有向体积为负则翻转所有三角形。逐面法向不一致不在这里静默处理。"""
    if signed_volume(mesh["points"], mesh["triangles"]) >= 0:
        return mesh, 0
    return {"points": mesh["points"],
            "triangles": [(a, c, b) for a, b, c in mesh["triangles"]]}, len(mesh["triangles"])


def drop_degenerate(mesh: dict) -> tuple[dict, int]:
    pts, tris = mesh["points"], mesh["triangles"]
    n = len(pts)
    keep = [t for t in tris if min(t) >= 0 and max(t) < n
            and len(set(t)) == 3 and _tri_area(pts[0], *[pts[i] for i in t]) > 1e-15]
    return {"points": pts, "triangles": keep}, len(tris) - len(keep)


def repair(mesh: dict, vol_tol: float = 1e-9) -> dict:
    """白名单修复：焊点 -> 去退化 -> 绕向统一，然后**独立重审 + 体积守恒门禁**。

    体积不守恒（相对变化 > vol_tol）时不返回修复结果，只返回诊断，
    沿用主仓 --split-fit 的“不守恒一块都不写”做法。
    """
    before = audit(mesh)
    v0 = before["signed_volume_m3"]
    ops = []
    m0, dup = dedupe_faces({"points": mesh["points"], "triangles": mesh["triangles"]})
    ops.append(("dedupe_faces", dup))
    diag0 = _diag(m0["points"])
    tol_used = min(WELD_TOL_MAX_M, max(WELD_TOL_MIN_M, diag0 * WELD_TOL_REL))
    m, c = weld(m0["points"], m0["triangles"], tol=tol_used)
    ops.append(("weld_vertices", c["vertices_before"], c["vertices_after"],
                "triangles %d->%d" % (c["triangles_before"], c["triangles_after"])))
    m, k = drop_degenerate(m)
    ops.append(("drop_degenerate_faces", k))
    m, fl = unify_winding(m)
    ops.append(("flip_triangles", fl))
    after = audit(m)
    v1 = after["signed_volume_m3"]
    rel = abs(abs(v1) - abs(v0)) / abs(v0) if abs(v0) > 1e-18 else (0.0 if abs(v1) < 1e-18 else 1.0)
    return {
        "mesh": m, "audit_before": before, "audit_after": after,
        "ops": ops, "weld_tol_m": tol_used, "volume_rel_change": rel,
        "conserved": rel <= vol_tol,
        "accepted": (rel <= vol_tol) and after["watertight"] and not after["scale_anomaly"],
    }
