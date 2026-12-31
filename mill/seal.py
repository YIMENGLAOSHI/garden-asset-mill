# -*- coding: utf-8 -*-
"""seal.py — S5 封装、回执与 IR 自哈希补全。

关键纪律：
  * 回执契约**不 fork**。直接引用 garden-adapter-core 的 `core.gsis`（权威来源）。
    本机没有该仓时**显式报错**，绝不退化成"自己写一个差不多的校验"。
    CI 里按 garden-sand3d-adapter 的既有先例，先 clone 该仓再做互检。
  * 身份指纹不含墙钟：gsis 回执本身没有 time 字段，本模块也拒绝塞入。
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import sys

CORE_REPO = os.environ.get("GARDEN_ADAPTER_CORE",
                           os.path.join(os.path.dirname(os.path.dirname(
                               os.path.dirname(os.path.abspath(__file__)))),
                               "garden-adapter-core"))
PACK_VERSION = "0.1.0"


def load_gsis():
    """从权威仓加载 core.gsis；取不到就抛错（不用本地副本冒充校验）。"""
    p = os.path.join(CORE_REPO, "core", "gsis.py")
    if not os.path.isfile(p):
        raise RuntimeError(
            "找不到 garden-adapter-core/core/gsis.py（%s）。\n"
            "回执契约必须用权威来源校验，不做本地降级。请先 clone 该仓，"
            "或设置环境变量 GARDEN_ADAPTER_CORE。" % p)
    spec = importlib.util.spec_from_file_location("gsis_authoritative", p)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def canonical_json(obj) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False).encode("utf-8")


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for blk in iter(lambda: f.read(1 << 20), b""):
            h.update(blk)
    return h.hexdigest()


def ir_selfhash(dev_ir: dict) -> dict:
    """补全上游示例里为 null 的 provenance.ir_sha256 / order_fingerprint_hex。

    自哈希必须排除自身字段，否则不可计算；created_at 属于元数据，也不进身份哈希。
    """
    from mill.mech import order_fingerprint
    body = json.loads(json.dumps(dev_ir, ensure_ascii=False))
    prov = body.get("provenance", {})
    for k in ("ir_sha256", "order_fingerprint_hex"):
        prov[k] = None
    body["metadata"] = {k: v for k, v in body.get("metadata", {}).items()
                        if k != "created_at"}
    digest = sha256_bytes(canonical_json(body))

    ids = [j["id"] for j in dev_ir.get("topology_and_actuators", [])]
    ids += [s["id"] for s in dev_ir.get("sensors_and_io", [])]
    ids += [s["id"] for s in dev_ir.get("state_machine", {}).get("states", [])]
    ofp = order_fingerprint([abs(hash(x)) % (2 ** 31) for x in sorted(ids)])
    out = json.loads(json.dumps(dev_ir, ensure_ascii=False))
    out["provenance"]["ir_sha256"] = digest
    out["provenance"]["order_fingerprint_hex"] = ofp
    return out, digest, ofp


# Open CASCADE 的 STEP 写出器把**进程内全局序号**写进 PRODUCT 名
# （实测同一输入两次导出得到 'Open CASCADE STEP translator 7.9 1' 与 '... 7.9 4'）。
# 这不是几何差异，但会破坏字节等值。处理原则：
#   * 原始 sha256 照实记录，不掩盖；
#   * 另算 normalized 摘要，**只**替换该序号，用来证明差异仅此一处；
#   * 若归一化后仍不等，说明有真实几何差异 -> 确定性门禁照样判红。
import re as _re

# Open CASCADE 的 STEP 写出器有两处**与几何无关**的不确定内容：
#   1) PRODUCT 名里的进程内全局序号：'Open CASCADE STEP translator 7.9 1' / '... 7.9 4'
#   2) FILE_NAME 里的 ISO 墙钟时间戳：'2026-12-31T09:58:52'
# 上游包自带的 examples/generated_output/gate_assembly.step 实测含该时间戳，
# 而它同时提供了 gate_assembly.step.sha256 —— 那个校验和**无法通过重新生成复现**。
# 处理原则：raw 照实记录；normalized 只中和这两处，用于证明"差异仅此两处"。
_OCC_SEQ = _re.compile(rb"('Open CASCADE STEP translator [0-9.]+ )[0-9]+")
_ISO_TS = _re.compile(rb"'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}'")


def normalize_step(data: bytes) -> bytes:
    data = _OCC_SEQ.sub(rb"\g<1><seq>", data)
    return _ISO_TS.sub(b"'<timestamp>'", data)


def sha256_file_raw(path: str) -> str:
    return sha256_file(path)


def sha256_file_normalized(path: str) -> str:
    if not path.lower().endswith((".step", ".stp")):
        return sha256_file(path)
    with open(path, "rb") as f:
        return sha256_bytes(normalize_step(f.read()))


def manifest_dir(outdir: str, only=None) -> dict:
    """逐文件 sha256 + 总摘要。

    给出 `only`（本次运行实际写出的文件清单）时**只对这些文件**建清单：
    产物清单必须等于本次运行的输出，而不是"目录里恰好有什么"。
    早期版本 walk 目录，被上一轮崩溃残留的 gate_run_report.json 污染，
    让确定性门禁误报——教训记录在 NOTICE.md。目录内也不得出现时间戳命名。
    """
    if only is not None:
        paths = [str(x) for x in only]
    else:
        paths = []
        for root, ds, fs in os.walk(outdir):
            ds[:] = [d for d in ds if d != "__pycache__"]
            for f in sorted(fs):
                paths.append(os.path.join(root, f))
    files = []
    for p in paths:
        if not os.path.isfile(p):
            continue
        files.append({
            "path": os.path.relpath(p, outdir).replace(os.sep, "/"),
            "bytes": os.path.getsize(p),
            "sha256_raw": sha256_file(p),
            "sha256": sha256_file_normalized(p),
        })
    files.sort(key=lambda x: x["path"])
    # 归一化摘要**不得**把 sha256_raw 一起序列化进去，否则归一化等于没生效
    agg = sha256_bytes(canonical_json(
        [{"path": f["path"], "sha256": f["sha256"]} for f in files]))
    agg_raw = sha256_bytes(canonical_json(
        [{"path": f["path"], "sha256": f["sha256_raw"]} for f in files]))
    return {"files": files, "count": len(files), "outputs_digest": agg,
            "outputs_digest_raw": agg_raw}


def build_receipt(*, experiment_id: str, subject_digest: str, toolchain_commit: str,
                  outputs: dict, metrics: dict, status: str, limitations: list,
                  data_origin: str = "derived_from_asset", fixture_only: bool = False,
                  deterministic: bool = True, artifacts: list = None) -> dict:
    """产出满足 GSIS v0.1 的回执。

    domain 用 `manufacturing`：该枚举值由本仓接入时提出，已在
    garden-adapter-core PR#3 合入（squash d96eb89）。此前只能借 `simulation`，
    那会让"这是一条仿真结论"的误读进入回执正文。
    """
    gsis = load_gsis()
    if not (isinstance(toolchain_commit, str) and len(toolchain_commit) == 40
            and all(c in "0123456789abcdef" for c in toolchain_commit)):
        raise ValueError("toolchain_commit 必须是 40 位十六进制真实 commit，收到 %r"
                         % (toolchain_commit,))
    receipt = gsis.make_receipt(
        experiment_id=experiment_id,
        domain="manufacturing",
        status=status,
        entity={"id": "asset-mill-pipeline", "version": PACK_VERSION,
                "name": "游戏资产 -> 工程图纸 流水线"},
        context={"data_origin": data_origin,
                 "environment": "windows-local-python312",
                 "dataset_hash": subject_digest,
                 "boundary_conditions": "DCS-1 / metres / fix32_q16_16"},
        transformation={"method": "asset_to_device_ir_to_drawings",
                        "version": PACK_VERSION},
        execution={"code_commit": toolchain_commit,
                   "dataset_hash": subject_digest,
                   "environment_hash": outputs["outputs_digest"]},
        result={"metrics": metrics, "deterministic": deterministic,
                "uncertainty": {"type": "bounded",
                                "value": outputs["outputs_digest"][:8]}},
        evidence={"level": "machine_checked",
                  "artifacts": artifacts or [f["path"] for f in outputs["files"]],
                  "tests": ["tests/test_gates.py"],
                  "fixture_only": fixture_only,
                  "limitations": limitations},
    )
    codes = gsis.validate(receipt)
    if codes:
        raise RuntimeError("回执未过权威校验: %s" % codes)
    return receipt
