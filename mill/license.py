# -*- coding: utf-8 -*-
"""license.py — 逐模型许可解析。

粗粒度"看仓库根有没有 LICENSE"对 glTF 样本库是错的：KhronosGroup/glTF-Sample-Assets
每个模型自带 README.md / license.md，许可**逐模型不同**（CC0 / CC-BY / Apple 专有…）。
整族跳过会把可派生的样本一起丢掉，整族放行更是事故。

原则：许可判定必须有**本地字节证据**（文件 + sha256 + 命中文本），
证据不足就判 UNKNOWN -> 不入语料、不出可分发图。
"""
from __future__ import annotations

import hashlib
import io
import os
import re

SPDX_PATTERNS = [
    (re.compile(r"CC0[- ]?1\.0|public domain|No Rights Reserved", re.I), "CC0-1.0"),
    (re.compile(r"CC[- ]?BY[- ]?4\.0|Creative Commons Attribution 4", re.I), "CC-BY-4.0"),
    (re.compile(r"CC[- ]?BY[- ]?NC|NonCommercial|ND\b", re.I), "CC-BY-NC"),
    (re.compile(r"MIT License|Permission is hereby granted, free of charge", re.I), "MIT"),
    (re.compile(r"Apache License", re.I), "Apache-2.0"),
    (re.compile(r"BSD[- ]?(2|3)[ -]?Clause|Redistribution and use in source", re.I),
     "BSD-3-Clause"),
    (re.compile(r"Apple (Inc\.|Computer)|All Rights Reserved", re.I), "PROPRIETARY"),
    (re.compile(r"Unity Technologies", re.I), "PROPRIETARY"),
]
DERIV_OK = {"CC0-1.0", "CC-BY-4.0", "MIT", "Apache-2.0", "BSD-3-Clause", "BSD-2-Clause",
            "ISC", "Zlib", "OFL-1.1"}
REDIST_OK = DERIV_OK - set()


def _read(path, limit=6000):
    try:
        return io.open(path, encoding="utf-8", errors="replace").read(limit)
    except OSError:
        return ""


def _sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for blk in iter(lambda: f.read(1 << 20), b""):
            h.update(blk)
    return h.hexdigest()


def _scan_text(txt):
    for pat, spdx in SPDX_PATTERNS:
        m = pat.search(txt)
        if m:
            return spdx, " ".join(txt[max(0, m.start() - 40):m.start() + 90].split())
    return None, ""


def candidates(model_path: str, root: str):
    d = os.path.dirname(model_path)
    seen, out = set(), []
    for _ in range(3):
        if not d or d.startswith(root) is False and len(d) < len(root):
            break
        for f in sorted(os.listdir(d)) if os.path.isdir(d) else []:
            up = f.upper()
            if up.startswith(("LICENSE", "COPYING", "README", "MODEL-LICENSE",
                              "ASSET-LICENSE")) or up.endswith(".MD"):
                p = os.path.join(d, f)
                if p not in seen and os.path.isfile(p):
                    seen.add(p)
                    out.append(p)
        if out:
            break
        nd = os.path.dirname(d)
        if nd == d or len(nd) < len(root):
            break
        d = nd
    return out[:6]


def _from_gltf_json(path):
    """glTF 本体里的 asset.copyright / asset.extras.license 是第一手证据。"""
    try:
        import json
        if path.lower().endswith(".glb"):
            with open(path, "rb") as f:
                blob = f.read(40000)
            off = 12
            txt = ""
            while off + 8 <= len(blob):
                ln, typ = __import__("struct").unpack("<II", blob[off:off + 8])
                data = blob[off + 8:off + 8 + ln]
                if typ == 0x4E4F534A:
                    txt = data.decode("utf-8", "replace")
                    break
                off += 8 + ln
        else:
            txt = _read(path, 40000)
        g = json.loads(txt)
        asset = g.get("asset", {})
        blob = " ".join([str(asset.get("copyright", "")),
                         json.dumps(asset.get("extras", {}), ensure_ascii=False)])
        return _scan_text(blob)
    except Exception:
        return None, ""


def resolve(model_path: str, root: str) -> dict:
    """返回 {spdx, allows_derivative, allows_redistribution, evidence}。"""
    sp, snippet = _from_gltf_json(model_path)
    if sp:
        return {"spdx": sp, "allows_derivative": sp in DERIV_OK,
                "allows_redistribution": sp in REDIST_OK,
                "evidence": {"where": "gltf:asset", "quote": snippet[:140]}}
    for p in candidates(model_path, root):
        sp, snippet = _scan_text(_read(p))
        if sp:
            rel = os.path.relpath(p, root).replace(os.sep, "/")
            return {"spdx": sp, "allows_derivative": sp in DERIV_OK,
                    "allows_redistribution": sp in REDIST_OK,
                    "evidence": {"where": rel, "sha256": _sha(p),
                                 "quote": snippet[:140]}}
    return {"spdx": "UNKNOWN", "allows_derivative": False,
            "allows_redistribution": False,
            "evidence": {"where": None,
                         "note": "模型目录与 glTF asset 字段都没找到许可声明"}}
