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


def manifest_dir(outdir: str) -> dict:
    """逐文件 sha256 + 总摘要。目录内不允许出现时间戳命名，否则不可复算。"""
    files = []
    for root, ds, fs in os.walk(outdir):
        ds[:] = [d for d in ds if d != "__pycache__"]
        for f in sorted(fs):
            p = os.path.join(root, f)
            files.append({
                "path": os.path.relpath(p, outdir).replace(os.sep, "/"),
                "bytes": os.path.getsize(p),
                "sha256": sha256_file(p),
            })
    files.sort(key=lambda x: x["path"])
    agg = sha256_bytes(canonical_json(files))
    return {"files": files, "count": len(files), "outputs_digest": agg}


def build_receipt(*, experiment_id: str, subject_digest: str, toolchain_commit: str,
                  outputs: dict, metrics: dict, status: str, limitations: list,
                  data_origin: str = "derived_from_asset", fixture_only: bool = False,
                  deterministic: bool = True, artifacts: list = None) -> dict:
    """产出满足 GSIS v0.1 的回执。domain 用 simulation（当前枚举无制造类，见 PR 提案）。"""
    gsis = load_gsis()
    if not (isinstance(toolchain_commit, str) and len(toolchain_commit) == 40
            and all(c in "0123456789abcdef" for c in toolchain_commit)):
        raise ValueError("toolchain_commit 必须是 40 位十六进制真实 commit，收到 %r"
                         % (toolchain_commit,))
    receipt = gsis.make_receipt(
        experiment_id=experiment_id,
        domain="simulation",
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
