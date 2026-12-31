# -*- coding: utf-8 -*-
"""gates.py — G0..G5 六道门禁。

每道门禁返回 {"id","pass","reasons",...}。任何一段过不了，后续阶段**不产出可分发图纸**，
只产出诊断。这是"功能性"的定义：宁可不出图，也不出错图。
"""
from __future__ import annotations

import json
import os
import re

SCHEMA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "schemas")

_NUM = re.compile(r"^-?\d+(?:\.\d+)?$")


def _g(gid, reasons, **extra):
    return dict(id=gid, pass_=not reasons, reasons=reasons, **extra)


# ---------------------------------------------------------------- G0 许可与来源
G0_FIELDS = ("origin_kind", "origin_id", "license_spdx", "allows_derivative",
             "allows_redistribution", "source_sha256")


DERIV_OK = {"MIT", "Apache-2.0", "CC0-1.0", "BSD-3-Clause", "BSD-2-Clause",
            "ISC", "Zlib", "OFL-1.1", "CC-BY-4.0"}
NONCOMMERICAL = {"CC-BY-NC", "CC-BY-NC-4.0", "CC-BY-NC-SA", "CC-BY-NC-ND"}
USAGE_MODES = ("internal_only", "distribution")


def g0_license(src: dict, usage: str = "internal_only") -> dict:
    """许可与来源门禁。

    **自用与分发是两个独立判据**，不能合成一个开关：
      * `internal_only`：只问"我们能不能在内部把它做成派生物并使用"。
        许可未知时**不放行**，除非有人显式签署 `internal_use_accepted=true`
        —— 那是人的决定，不是代码的默认值。签署后产物必须带未验证水印。
      * `distribution`：额外要求 `allows_derivative` 与 `allows_redistribution`
        都为 true，且许可在可再分发集合内。
    含 NC 条款的许可在自用下放行，但写明"不得进入任何商业产出"。
    """
    reasons, notes = [], []
    for k in G0_FIELDS:
        if k not in src:
            reasons.append("source_manifest 缺字段 %s（不得用默认值补）" % k)
    if usage not in USAGE_MODES:
        reasons.append("usage=%r 必须是 %s" % (usage, list(USAGE_MODES)))
    if not reasons:
        if not re.match(r"^[0-9a-f]{64}$", str(src["source_sha256"])):
            reasons.append("source_sha256 不是 64 位十六进制")
        spdx = str(src["license_spdx"]).strip()
        if usage == "distribution":
            if spdx not in DERIV_OK:
                reasons.append("分发要求许可在可再分发集合内，当前 %r" % (spdx or "空"))
            if src["allows_derivative"] is not True:
                reasons.append("分发要求 allows_derivative=true")
            if src["allows_redistribution"] is not True:
                reasons.append("分发要求 allows_redistribution=true")
        else:
            if spdx in ("", "UNKNOWN", "NOT_FOUND"):
                if src.get("internal_use_accepted") is not True:
                    reasons.append(
                        "许可未确认（%r）：自用需要人工显式签署 internal_use_accepted=true，"
                        "代码不得默认放行" % (spdx or "空"))
                else:
                    notes.append("许可未验证，已按人工签署放行**仅内部使用**；"
                                 "产物带未验证水印，禁止分发")
            elif spdx in NONCOMMERICAL:
                notes.append("许可 %s 含非商业条款：仅限内部非商业使用，"
                             "不得进入任何商业产出" % spdx)
            elif spdx not in DERIV_OK:
                reasons.append("许可 %r 既不在可派生集合也非已知非商业集合" % spdx)
            if src["allows_derivative"] is False and spdx in DERIV_OK:
                reasons.append("许可 %s 可派生，但来源登记 allows_derivative=false，"
                               "以登记为准拒绝" % spdx)
        if spdx in NONCOMMERICAL and usage == "distribution":
            reasons.append("NC 许可不得分发")
    return _g("G0-license", reasons, usage=usage, notes=notes,
              checked=list(G0_FIELDS), redistribution=src.get("allows_redistribution"))


# ---------------------------------------------------------------- G1 几何合法性
def g1_geometry(repair: dict) -> dict:
    a = repair["audit_after"]
    reasons = []
    if not repair["conserved"]:
        reasons.append("体积相对变化 %.3e 超过守恒阈值：整块不放行" % repair["volume_rel_change"])
    if not a["watertight"]:
        reasons.append("独立审计仍不水密：open_edges=%d nonmanifold=%d dup_directed=%d"
                       % (a["open_edges"], a["nonmanifold_edges"], a["duplicate_directed_edges"]))
    if a["scale_anomaly"]:
        reasons.append("尺度异常：包围盒对角 %.4f m（合理区间 0.001..30 m，最小厚度 %.4e m）"
                       % (a["bbox_diag_m"], a["thickness_m"]))
    if a["bad_index_refs"]:
        reasons.append("存在越界索引 %d 个" % a["bad_index_refs"])
    if a["signed_volume_m3"] <= 0:
        reasons.append("修复后有向体积非正，实体取向仍不可信")
    return _g("G1-geometry", reasons, audit_after=a,
              volume_rel_change=repair["volume_rel_change"])


# ---------------------------------------------------------------- G2 契约 + 残差
def _validator(name):
    import jsonschema
    with open(os.path.join(SCHEMA_DIR, name), encoding="utf-8") as f:
        sch = json.load(f)
    return jsonschema.Draft202012Validator(sch)


def g2_ir(dev_ir: dict, scene_ir: dict = None, residual_gate: dict = None) -> dict:
    reasons, detail = [], {}
    for label, obj, sname in (("device_ir", dev_ir, "device_ir.v0.1.schema.json"),
                              ("scene_ir", scene_ir, "scene_ir.v0.1.schema.json")):
        if obj is None:
            continue
        try:
            v = _validator(sname)
        except FileNotFoundError:
            reasons.append("schema 文件缺失：%s（不得跳过校验）" % sname)
            continue
        errs = sorted(v.iter_errors(obj), key=lambda e: list(e.absolute_path))
        if errs:
            reasons.append("%s 有 %d 处 schema 违规，首条：%s"
                           % (label, len(errs), errs[0].message[:120]))
        detail[label + "_errors"] = len(errs)
    if residual_gate is not None:
        detail["residual"] = residual_gate
        if not residual_gate["pass"]:
            reasons.extend("%s" % r for r in residual_gate["reasons"])
    return _g("G2-ir", reasons, **detail)


# ---------------------------------------------------------------- G3 确定性与机构
def g3_determinism(run_a: str, run_b: str, mech: dict) -> dict:
    reasons = []
    if run_a != run_b:
        reasons.append("两次全链运行产出不一致：%s != %s" % (run_a[:12], run_b[:12]))
    for it in mech.get("issues", []):
        if it["severity"] == "error":
            reasons.append("[%s] %s" % (it["id"], it["detail"]))
    return _g("G3-determinism", reasons, state_hash=mech.get("state_hash_fix"),
              issues=mech.get("issues", []))


# ---------------------------------------------------------------- G4 尺寸可追溯
def g4_traceability(dim_registry: dict, emitted_tokens: list, produced: bool = True) -> dict:
    """图上每个尺寸数字都要能反查到 IR 字段。反查不到即判红。

    `produced=True` 时**零尺寸视为缺陷而不是通过**：
    实测中本门禁在"本次没画任何零件图"的运行里空转过绿（47 次 PASS 对 14 件出图），
    那种绿毫无信息量，属于「绿着跳过」的同一种病。
    """
    reasons, untracked = [], []
    if produced and not dim_registry:
        reasons.append("宣称已出图但尺寸登记为 0：无可追溯内容，不能算通过")
    for tok in emitted_tokens:
        core = tok.strip().strip("()")
        if "±" in core:
            core = core.split("±")[0]
        if not re.search(r"\d", core):
            continue
        if tok not in dim_registry:
            untracked.append(tok)
    if untracked:
        reasons.append("图上 %d 个尺寸无法反查到 IR 字段：%s"
                       % (len(untracked), ", ".join(untracked[:6])))
    inferred = [t for t, m in dim_registry.items() if m.get("basis") == "inferred"
                and "±" in t]
    if inferred:
        reasons.append("推断值被标了公差（必须以括号显示且不给公差）：%s" % inferred[:4])
    return _g("G4-traceability", reasons, registered=len(dim_registry),
              untracked=untracked)


# ---------------------------------------------------------------- G5 封装可复算
def g5_seal(receipt: dict, outputs: dict, ir_digest: str, recompute: str) -> dict:
    reasons = []
    if receipt.get("schema") != "urn:gsis:receipt:v0.1":
        reasons.append("回执 schema 非 GSIS v0.1")
    if receipt.get("receipt_fingerprint") != recompute:
        reasons.append("回执指纹不稳定：存储 %s != 重算 %s"
                       % (str(receipt.get("receipt_fingerprint"))[:12], recompute[:12]))
    if not outputs.get("files"):
        reasons.append("manifest 里没有任何产物文件")
    for f in outputs.get("files", []):
        if not re.match(r"^[0-9a-f]{64}$", f["sha256"]):
            reasons.append("产物 %s 的 sha256 非法" % f["path"])
    if any(re.search(r"(?i)(now|today|datetime\.now|time\.time)",
                     json.dumps(r, ensure_ascii=False)) for r in [receipt]):
        reasons.append("回执内容含墙钟痕迹，破坏身份确定性")
    if ir_digest != receipt["execution"]["dataset_hash"]:
        reasons.append("IR 摘要与回执 dataset_hash 不一致")
    return _g("G5-seal", reasons, fingerprint=receipt.get("receipt_fingerprint"),
              file_count=outputs.get("count"))


ALL = [g0_license, g1_geometry, g2_ir, g3_determinism, g4_traceability, g5_seal]
