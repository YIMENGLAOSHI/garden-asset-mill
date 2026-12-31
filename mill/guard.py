# -*- coding: utf-8 -*-
"""guard.py — LLM 提案护栏（学自 score-universal-ir 的 scoreir/ai_output_guard.py）。

原则：LLM 只允许提交**受 schema 约束的提案对象**，任何越界形态在进门禁之前就被拒，
而不是靠门禁兜底。护栏管"形态"，门禁管"数值对不对"。
"""
from __future__ import annotations

import re
import sys

BASIS = ("measured", "standard", "inferred")
# 这些形态一旦出现在提案里，说明模型在输出"结论"而不是"数据"
BANNED = (
    (re.compile(r"```"), "fenced_markdown"),
    (re.compile(r"<EV[:>]"), "raw_token_leak"),
    (re.compile(r"\bTODO\b|\bTBD\b|待定|待补", re.I), "placeholder_text"),
    (re.compile(r"^\s*(?:[-|=]{3,}|\+{3,})", re.M), "ascii_art"),
    (re.compile(r"我(?:已|已经)?(?:成功|完成|通过)"), "self_declared_success"),
    (re.compile(r"\b(?:approximately|约)\s*\d", re.I), "prose_number"),
)
# 提案里不许出现的字段：阈值与门禁属于工程侧，不接受被生成物改写
IMMUTABLE_KEYS = ("acceptance", "threshold", "thresholds", "gates", "tolerance_override")


class GuardResult:
    def __init__(self, codes):
        self.codes = list(codes)

    @property
    def ok(self):
        return not self.codes

    def __repr__(self):
        return "GuardResult(%s)" % (self.codes or "PASS")


def _walk_immutable(obj, path=""):
    hits = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k in IMMUTABLE_KEYS:
                hits.append("%s/%s" % (path, k))
            hits += _walk_immutable(v, "%s/%s" % (path, k))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            hits += _walk_immutable(v, "%s[%d]" % (path, i))
    return hits


def check(proposal, ir=None, ir_paths=None, rule=None):
    """proposal: LLM 产出的零件提案 dict。ir_paths: 允许反查的字段路径集合。"""
    codes = []
    if not isinstance(proposal, dict):
        return GuardResult(["提案必须是对象，收到 %s" % type(proposal).__name__])
    if proposal.get("proposal_schema_version") != "0.1":
        codes.append("缺 proposal_schema_version=0.1（版本不明的生成物不进管线）")

    txt = repr(proposal)
    for pat, name in BANNED:
        if pat.search(txt):
            codes.append("提案含被禁形态 %s" % name)

    bad = _walk_immutable(proposal)
    if bad:
        codes.append("提案试图改写工程侧字段：%s" % ", ".join(bad[:3]))

    parts = proposal.get("parts")
    if not isinstance(parts, list) or not parts:
        codes.append("parts 必须是非空数组")
        return GuardResult(codes)

    allowed = set((rule or {}).get("allowed_primitives", [])) or None
    for i, p in enumerate(parts):
        if not isinstance(p, dict):
            codes.append("parts[%d] 不是对象" % i)
            continue
        for miss in ("part_id", "dims"):
            if miss not in p:
                codes.append("parts[%d] 缺 %s" % (i, miss))
        for axis, d in (p.get("dims") or {}).items():
            where = "parts[%d].dims.%s" % (i, axis)
            if not isinstance(d, dict):
                codes.append("%s 必须是 {value_mm,basis,source} 对象" % where)
                continue
            b = d.get("basis")
            if b not in BASIS:
                codes.append("%s.basis=%r 不在 %s" % (where, b, BASIS))
            if not str(d.get("source", "")).strip():
                codes.append("%s.source 为空：没有出处的数字不得进图" % where)
            v = d.get("value_mm")
            if not isinstance(v, (int, float)) or v != v or v in (float("inf"), float("-inf")):
                codes.append("%s.value_mm 非有限数" % where)
            if b == "measured" and not d.get("residual_ref"):
                codes.append("%s 自称 measured 却没有残差凭据 residual_ref" % where)
            if allowed and p.get("primitive") and p["primitive"] not in allowed:
                codes.append("%s 基元 %s 不在命中规则允许集合内" % (where, p["primitive"]))
        if ir_paths is not None:
            for axis, d in (p.get("dims") or {}).items():
                src = str((d or {}).get("source", ""))
                head = re.split(r"[\[ .]", src.strip())[0] if src.strip() else ""
                if head and not any(k.startswith(head) or head.startswith(k)
                                    for k in ir_paths):
                    codes.append("parts[%d].dims.%s 的出处 %r 在 IR 里查不到" % (i, axis, src[:40]))
    return GuardResult(codes)


def ir_paths_of(dev_ir):
    """把 DeviceIR 展平成可反查路径集合（提案里的 source 必须落在这里或标准件表）。"""
    out = set()

    def walk(o, p):
        if isinstance(o, dict):
            for k, v in o.items():
                walk(v, "%s.%s" % (p, k) if p else k)
        elif isinstance(o, list):
            for i, v in enumerate(o):
                walk(v, "%s[%d]" % (p, i))
        else:
            out.add(p.split("[")[0])
            out.add(p)
    walk(dev_ir, "")
    return {x for x in out if x}


SELFTEST = [
    ("正常提案", {"proposal_schema_version": "0.1", "parts": [
        {"part_id": "P-01", "dims": {"L": {"value_mm": 1200.0, "basis": "measured",
                                          "source": "topology_and_actuators[0].limits",
                                          "residual_ref": "res/t2.json"}}}]}, True),
    ("散文结论", {"proposal_schema_version": "0.1", "note": "我已成功重建该模型", "parts": []}, False),
    ("无出处数字", {"proposal_schema_version": "0.1", "parts": [
        {"part_id": "P-01", "dims": {"L": {"value_mm": 12.0, "basis": "standard",
                                          "source": ""}}}]}, False),
    ("measured 无残差", {"proposal_schema_version": "0.1", "parts": [
        {"part_id": "P-01", "dims": {"L": {"value_mm": 12.0, "basis": "measured",
                                          "source": "x"}}}]}, False),
    ("改写阈值", {"proposal_schema_version": "0.1", "acceptance": {"volume_rel_max": 0.99},
                 "parts": []}, False),
    ("markdown 围栏", {"proposal_schema_version": "0.1", "raw": "```json", "parts": []}, False),
    ("缺版本", {"parts": [{"part_id": "P", "dims": {}}]}, False),
]


def selftest():
    bad = 0
    for name, prop, want in SELFTEST:
        r = check(prop)
        hit = (r.ok == want)
        print("  [%s] %-14s -> %s" % ("ok" if hit else "FAIL", name,
                                      "PASS" if r.ok else r.codes[:1]))
        bad += 0 if hit else 1
    print("\nguard selftest：%d 项失败" % bad)
    return 1 if bad else 0


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    raise SystemExit(selftest())
