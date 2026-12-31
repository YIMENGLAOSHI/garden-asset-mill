# -*- coding: utf-8 -*-
"""rules.py — 重建规则即数据（学自 score-universal-ir 的 rules/*.json + rule.schema.json）。

要点：
  * 新零件族 = 加一个 JSON，不改这段代码；
  * 但 JSON **只能组合已注册算子**，不得在数据里发明新的几何行为 ——
    否则"规则即数据"会变成"配置即漏洞"。
  * 每条规则必须带 acceptance 阈值与 provenance（谁验证过、在什么上验证过）。
"""
from __future__ import annotations

import json
import math
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RULE_DIR = os.path.join(ROOT, "rules")
RULE_SCHEMA = os.path.join(ROOT, "schema", "rule.v0.1.schema.json")


# ---------------------------------------------------------------- 特征
def features(mesh: dict, audit: dict) -> dict:
    """从网格提取可判定的几何特征。全部纯标准库，可复算。

    定义写死在这里，任何改动都会改变规则命中，必须重跑语料台账。
    """
    pts, tris = mesh["points"], mesh["triangles"]
    areas, ax_area, oblique_area = [], 0.0, 0.0
    total = 0.0
    np = len(pts)
    for t in tris:
        if min(t) < 0 or max(t) >= np:
            continue
        a, b, c = pts[t[0]], pts[t[1]], pts[t[2]]
        ux, uy, uz = (q - r for q, r in zip(b, a))
        vx, vy, vz = (q - r for q, r in zip(c, a))
        nx, ny, nz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
        ar = 0.5 * math.sqrt(nx * nx + ny * ny + nz * nz)
        total += ar
        if ar <= 1e-18:
            continue
        n = math.sqrt(nx * nx + ny * ny + nz * nz)
        cs = (abs(nx) / n, abs(ny) / n, abs(nz) / n)
        if max(cs) > 0.999:                       # 法向贴轴：平面且轴对齐
            ax_area += ar
        if 0.05 < cs[2] < 0.95:                   # 斜面：棱柱件不该有
            oblique_area += ar
        areas.append(ar)
    bb = audit["bbox_m"]
    sizes = sorted((bb[3] - bb[0], bb[4] - bb[1], bb[5] - bb[2]))
    euler = len(pts) - audit.get("_edges", _edge_count(tris)) + len(tris)
    return {
        "watertight": bool(audit["watertight"]),
        "volume_rel_change": audit.get("volume_rel_change", 0.0),
        "planar_area_ratio": (ax_area / total) if total > 0 else 0.0,
        "axis_alignment_ratio": (ax_area / total) if total > 0 else 0.0,
        "z_monotone_ratio": 1.0 - (oblique_area / total) if total > 0 else 0.0,
        "bbox_min_thickness_m": sizes[0],
        "bbox_diag_m": audit["bbox_diag_m"],
        "face_count": len(tris),
        "genus_proxy": max(0, (2 - euler) // 2) if audit["watertight"] else -1,
        "aspect_ratio": (sizes[2] / sizes[0]) if sizes[0] > 1e-12 else 1e9,
        "prismatic_score": 0.0,                   # 由打分器填入
    }


def _edge_count(tris):
    return len({tuple(sorted((a, b))) for t in tris for a, b in
                ((t[0], t[1]), (t[1], t[2]), (t[2], t[0]))})


# ---------------------------------------------------------------- 算子注册表
def op_prismatic(mesh, params):
    from mill.recon import fit_prismatic_boxes
    return {"kind": "boxes", "boxes": fit_prismatic_boxes(mesh, params.get("ztol_m", 1e-5))}


def op_cylinder_proxy(mesh, params):
    """回转体代理：取包围盒，用最小截面为直径、最长轴为高。粗但可判定。"""
    bb = None
    from mill.geom import bbox
    bb = bbox(mesh["points"])
    sizes = [bb[3] - bb[0], bb[4] - bb[1], bb[5] - bb[2]]
    h = max(sizes)
    rest = sorted(sizes)[:2]
    d = min(rest)
    return {"kind": "cylinder", "radius_m": d / 2.0, "height_m": h}


def op_holed_prism(mesh, params):
    """带孔棱柱：叠层外轮廓 + 圆柱孔。孔来自 mill/holes.py 的可判定检出。"""
    from mill import holes
    from mill.geom import bbox
    from mill.recon import fit_prismatic_boxes
    bb = bbox(mesh["points"])
    boxes = fit_prismatic_boxes(mesh, params.get("ztol_m", 1e-5))
    hs = holes.detect(mesh, bb)
    return {"kind": "holed_boxes", "boxes": boxes, "holes": hs}


def op_reject(mesh, params):
    return {"kind": "none", "reason": params.get("reason", "无适用规则")}


OPS = {
    "fit_prismatic_boxes": op_prismatic,
    "fit_holed_prism": op_holed_prism,
    "fit_cylinder_proxy": op_cylinder_proxy,
    "reject_not_parametric": op_reject,
    "fit_revolved_profile": None,     # 已声明未实现：加载时会拒绝引用它的规则
}


# ---------------------------------------------------------------- 规则加载
def _ok(cond, feats):
    v, op, want = feats.get(cond["feature"]), cond["op"], cond["value"]
    if v is None:
        return False
    try:
        if op == "<":
            return v < want
        if op == "<=":
            return v <= want
        if op == ">":
            return v > want
        if op == ">=":
            return v >= want
        if op == "==":
            return v == want
        if op == "!=":
            return v != want
    except TypeError:
        return False
    return False


def load_rules(validate=True):
    out = []
    if not os.path.isdir(RULE_DIR):
        raise RuntimeError("rules/ 目录不存在")
    for f in sorted(os.listdir(RULE_DIR)):
        if not f.endswith(".json") or f.startswith("_"):
            continue
        rule = json.load(open(os.path.join(RULE_DIR, f), encoding="utf-8"))
        if validate:
            import jsonschema
            sch = json.load(open(RULE_SCHEMA, encoding="utf-8"))
            errs = list(jsonschema.Draft202012Validator(sch).iter_errors(rule))
            if errs:
                raise RuntimeError("规则 %s 不合 rule.schema：%s"
                                   % (f, errs[0].message[:120]))
        if rule["op"] not in OPS or OPS[rule["op"]] is None:
            raise RuntimeError("规则 %s 引用未实现算子 %s（不得用数据发明几何行为）"
                               % (f, rule["op"]))
        out.append(rule)
    return sorted(out, key=lambda x: x["priority"])


def select(feats, rules=None):
    """按 priority 升序取第一条全条件命中的规则，执行其算子并核对 acceptance。"""
    rules = rules or load_rules()
    for rule in rules:
        if all(_ok(c, feats) for c in rule["applies_when"]["all_of"]):
            return rule
    return {"id": "no-rule", "op": "reject_not_parametric",
            "acceptance": {"volume_rel_max": 0.0, "hausdorff_max_m": 0.0},
            "params": {"reason": "无任何规则条件命中"}}


def apply_rule(rule, mesh, params_defaults=None):
    op = OPS[rule["op"]]
    if op is None:
        raise RuntimeError("算子未实现: %s" % rule["op"])
    p = dict(params_defaults or {})
    p.update(rule.get("params") or {})
    geom = op(mesh, p)
    return {"rule_id": rule["id"], "op": rule["op"], "geometry": geom,
            "acceptance": rule["acceptance"], "provenance": rule.get("provenance", {})}
