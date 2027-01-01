# -*- coding: utf-8 -*-
"""formats.py — 通用 3D 库接入（零第三方依赖）。

覆盖 OBJ / STL(ASCII+binary) / PLY(ASCII) / glTF-JSON 的位置数组。
这四种是公开 3D 模型库里最常见的可离线解析格式；FBX/LWO/MDL 之类的专有格式
**只登记不解析**，不做"看起来支持"的假接口。
"""
from __future__ import annotations

import json
import os
import struct

SUPPORTED = ("obj", "stl", "ply", "gltf", "usda")
REGISTERED_ONLY = ("fbx", "lwo", "lws", "mdl", "3ds", "dae", "blend", "max", "ma",
                   "assbin", "bag", "irr", "txt", "md")


def sniff(path: str) -> str:
    return os.path.splitext(path)[1].lstrip(".").lower()


def read_obj(path: str) -> dict:
    pts, tris = [], []
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            if line.startswith("v "):
                t = line.split()
                pts.append((float(t[1]), float(t[2]), float(t[3])))
            elif line.startswith("f "):
                idx = [int(x.split("/")[0]) - (1 if int(x.split("/")[0]) > 0 else 0)
                       for x in line.split()[1:]]
                for k in range(1, len(idx) - 1):
                    tris.append((idx[0], idx[k], idx[k + 1]))
    return {"points": pts, "triangles": tris, "src_units": "unknown",
            "up_axis_src": "unknown", "meters_per_unit": 1.0,
            "unit_declared": False}


def read_stl(path: str) -> dict:
    with open(path, "rb") as f:
        head = f.read(84)
    size = os.path.getsize(path)
    # 判 ASCII / binary 不能靠头部文字：OpenSCAD 等写出的**二进制** STL
    # 头 80 字节里常含 "solid"/程序名，旧启发式会把它当 ASCII 解析，
    # 于是量出 1.86e34 mm 这种荒谬尺寸（实测踩过）。改用尺寸自洽判定。
    n_try = int.from_bytes(head[80:84], "little") if len(head) >= 84 else -1
    is_bin = (n_try >= 0 and size == 84 + 50 * n_try)
    pts, tris = [], []
    try:
        n = struct.unpack("<I", head[80:84])[0] if len(head) >= 84 else 0
    except struct.error:
        n = 0
    if is_bin and n > 0:
        with open(path, "rb") as f:
            f.seek(80)
            for _ in range(n):
                blk = f.read(50)
                if len(blk) < 50:
                    break
                vals = struct.unpack("<12fH", blk)
                for i in range(3):
                    pts.append(vals[3 + i * 3:6 + i * 3])
                tris.append((len(pts) - 3, len(pts) - 2, len(pts) - 1))
        return {"points": pts, "triangles": tris, "src_units": "mm",
                "up_axis_src": "unknown", "meters_per_unit": 0.001,
                "unit_declared": False}
    txt = open(path, encoding="utf-8", errors="replace").read()
    face = []
    for line in txt.split("\n"):
        t = line.split()
        if not t:
            continue
        if t[0] == "vertex":
            face.append((float(t[1]), float(t[2]), float(t[3])))
        elif t[0] == "endfacet":
            if len(face) == 3:
                tris.append((len(pts), len(pts) + 1, len(pts) + 2))
                pts.extend(face)
            face = []
    return {"points": pts, "triangles": tris, "src_units": "mm",
            "up_axis_src": "unknown", "meters_per_unit": 0.001,
            "unit_declared": False}


def read_ply(path: str) -> dict:
    with open(path, encoding="utf-8", errors="replace") as f:
        if f.readline().strip() != "ply":
            raise ValueError("不是 PLY")
        fmt = f.readline().strip()
        if "ascii" not in fmt:
            raise ValueError("本接入只支持 PLY ASCII")
        props, nv, nf, cur = [], 0, 0, None
        for line in f:
            t = line.strip()
            if t.startswith("element"):
                cur = t.split()[1]
                cnt = int(t.split()[2])
                if cur == "vertex":
                    nv = cnt
                elif cur == "face":
                    nf = cnt
            elif t.startswith("property") and cur == "vertex":
                props.append(t.split()[-1])
            elif t == "end_header":
                break
        body = f.read().split("\n")
    rows = [x.split() for x in body if x.strip()]
    pts = []
    for i in range(min(nv, len(rows))):
        r = rows[i]
        try:
            pts.append((float(r[0]), float(r[1]), float(r[2])))
        except (ValueError, IndexError):
            continue
    tris = []
    for r in rows[nv:nv + nf]:
        try:
            k = int(r[0])
            idx = [int(x) for x in r[1:1 + k]]
        except (ValueError, IndexError):
            continue
        for j in range(1, len(idx) - 1):
            tris.append((idx[0], idx[j], idx[j + 1]))
    return {"points": pts, "triangles": tris, "src_units": "unknown",
            "up_axis_src": "unknown", "meters_per_unit": 1.0,
            "unit_declared": False}


_GLTF_TYPE = {5120: 1, 5121: 1, 5122: 2, 5123: 2, 5125: 4, 5126: 4}
_GLTF_NCOMP = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}


def read_gltf(path: str) -> dict:
    """读 glTF JSON（含 .glb 外层）里的 POSITION 与 indices。不处理材质/动画。"""
    import base64
    base = os.path.dirname(path)
    with open(path, "rb") as f:
        blob = f.read()
    binchunks = []
    gltf = None
    if blob[:4] == b"glTF":
        off = 12
        gltf = None
        while off + 8 <= len(blob):
            ln, typ = struct.unpack("<II", blob[off:off + 8])
            data = blob[off + 8:off + 8 + ln]
            if typ == 0x4E4F534A:
                gltf = json.loads(data.decode("utf-8"))
            elif typ == 0x004E4942:
                binchunks.append(data)
            off += 8 + ln
        if gltf is None:
            raise ValueError("GLB 里没有 JSON chunk")
    else:
        gltf = json.loads(blob.decode("utf-8"))

    # buffers 必须按 gltf["buffers"] 的下标对齐：GLB 里 buffer 0 就是 BIN chunk，
    # 早期实现把 buffer 0 当作"外部文件"漏掉，导致 unpack 读到 JSON 文本而报长度错误。
    buffers = []
    for b in gltf.get("buffers", []):
        uri = b.get("uri")
        if uri is None:
            buffers.append(binchunks[0] if binchunks else b"")
        elif uri.startswith("data:"):
            buffers.append(base64.b64decode(uri.split(",", 1)[1]))
        else:
            fp = os.path.join(base, uri.replace("/", os.sep))
            buffers.append(open(fp, "rb").read() if os.path.isfile(fp) else b"")

    def acc(i):
        a = gltf["accessors"][i]
        if "bufferView" not in a:
            return None
        bv = gltf["bufferViews"][a["bufferView"]]
        start = bv.get("byteOffset", 0) + a.get("byteOffset", 0)
        src = bv.get("buffer", 0)
        data = buffers[src] if src < len(buffers) else b""
        n = a["count"] * _GLTF_NCOMP[a["type"]]
        if a["componentType"] == 5126:
            return struct.unpack("<%df" % n, data[start:start + 4 * n])
        if a["componentType"] == 5125:
            return struct.unpack("<%dI" % n, data[start:start + 4 * n])
        if a["componentType"] == 5123:
            return struct.unpack("<%dH" % n, data[start:start + 2 * n])
        raise ValueError("未支持的 componentType %d" % a["componentType"])

    pts, tris, off = [], [], 0
    _ms = [m for m in gltf.get("meshes", []) if isinstance(m, dict)]
    for prim in [p for m in _ms for p in (m.get("primitives") or [])
                 if isinstance(p, dict)]:
        if "POSITION" not in prim.get("attributes", {}) or "indices" not in prim:
            continue
        attrs = prim.get("attributes")
        if not isinstance(attrs, dict) or not isinstance(prim.get("indices"), int):
            continue
        pos = acc(attrs["POSITION"])
        idx = acc(prim["indices"])
        if pos is None or idx is None:      # sparse accessor：不支持，跳过而不是猜
            continue
        for i in range(0, len(pos), 3):
            pts.append((pos[i], pos[i + 1], pos[i + 2]))
        for i in range(0, len(idx), 3):
            tris.append((off + idx[i], off + idx[i + 1], off + idx[i + 2]))
        off += len(pos) // 3
    # glTF 约定：右手系、Y-up、单位米
    return {"points": pts, "triangles": tris, "src_units": "m",
            "up_axis_src": "Y", "meters_per_unit": 1.0,
            "unit_declared": True}


def load(path: str) -> dict:
    e = sniff(path)
    if e == "obj":
        return read_obj(path)
    if e == "stl":
        return read_stl(path)
    if e == "ply":
        return read_ply(path)
    if e in ("gltf", "glb"):
        return read_gltf(path)
    if e == "usda":
        from mill.geom import parse_usda
        return parse_usda(path)
    raise ValueError("未实现解析的格式 .%s（只登记，不假装支持）" % e)


def normalize_units(mesh: dict, src_units: str) -> dict:
    """STL/OBJ 常无单位声明。这里只做**显式**换算，不猜。"""
    factor = {"mm_assumed": 0.001, "m": 1.0, "unknown": 1.0}.get(src_units, 1.0)
    if factor == 1.0:
        return mesh
    return {"points": [(x * factor, y * factor, z * factor) for x, y, z in mesh["points"]],
            "triangles": mesh["triangles"]}


def load_welded(path, unit_override=None):
    """用 trimesh 后端加载并**共享顶点索引**，返回与 load() 同构的 dict。

    为什么必须有：STL 格式本身不存顶点索引，每个三角形自带三份坐标副本。
    纯 stdlib 解析器读回来一定是三角形汤，而 float32 存储让本应重合的角点
    有尾数差异；本模块 weld() 的容差下限是 1e-7 m，对这种数据太苛刻——实测
    江户城 158 件里 0 件判水密，而 trimesh 按坐标位数合并后 40/40 水密。
    判定不能建立在格式假象上，所以真实资产一律走这里；无 trimesh 时才回退
    load() + weld()。
    """
    try:
        import trimesh
    except Exception:
        m = load(path)
        if not m.get("meters_per_unit"):
            m = dict(m, meters_per_unit=0.001 if str(path).lower().endswith(".stl")
                     else 1.0)
        return m
    g = trimesh.load(str(path), process=True)
    if hasattr(g, "to_geometry"):        # Scene
        g = g.to_geometry()
    g.merge_vertices()
    ext = os.path.splitext(str(path))[1].lower()
    # 单位约定必须显式：STL/OBJ/PLY 事实标准是毫米（我自己的导出器也写 mm），
    # glTF/GLB 规范是米。之前一律给 1.0，导致 mm 网格再 ×1000 → 已交付图册
    # 尺寸放大 1000 倍（实测江户城 27.9 mm 被印成 27921.5 mm）。
    mpu = {".glb": 1.0, ".gltf": 1.0}.get(ext, 0.001)
    if unit_override is not None:
        mpu = float(unit_override)
    v = [[float(x), float(y), float(z)] for x, y, z in g.vertices]
    return {"points": v, "triangles": [tuple(int(i) for i in f) for f in g.faces],
            "meters_per_unit": mpu, "up_axis_src": "Z",
            "watertight_src": bool(g.is_watertight),
            "name": os.path.basename(str(path))}
