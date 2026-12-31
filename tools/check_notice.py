#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""check_notice.py — 校验 NOTICE.md 里**仓内可核验**的哈希证据。

刻意不在 CI 里做跨仓 vendor 比对：本仓之外的源仓在 CI 上不存在，
那种步骤要么假绿、要么 FileNotFoundError。跨仓字节互检属于本地/夜间任务，
（做法见 garden-sand3d-adapter 的 audit.yml：先 clone 源仓再比）。
"""
import hashlib
import io
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NEEDED = {
    "upstream/example_reciprocating_gate.device_ir.json": None,
    "upstream/gate_assembly.step": None,
    "schemas/device_ir.v0.1.schema.json": None,
    "schemas/scene_ir.v0.1.schema.json": None,
    "schemas/mesh_asset.v0.1.schema.json": None,
    "rules/prismatic-stack.json": None,
}


def sha(p):
    return hashlib.sha256(io.open(p, "rb").read()).hexdigest()


def main():
    bad = []
    notice = io.open(os.path.join(ROOT, "NOTICE.md"), encoding="utf-8").read()
    # 1) NOTICE 里写过的仓内文件哈希必须与当前字节一致
    for m in re.finditer(r"`([A-Za-z0-9_./-]+)`[^\n]{0,40}?sha256[^0-9a-f]{0,12}"
                         r"([0-9a-f]{64})", notice):
        rel, want = m.group(1), m.group(2)
        p = os.path.join(ROOT, rel.replace("/", os.sep))
        if not os.path.isfile(p):
            bad.append("NOTICE 引用了仓内不存在的文件：%s" % rel)
            continue
        got = sha(p)
        if got != want:
            bad.append("%s 哈希漂移：NOTICE=%s… 现值=%s…" % (rel, want[:12], got[:12]))
    # 2) 关键证据文件必须随仓存在
    for rel in NEEDED:
        if not os.path.isfile(os.path.join(ROOT, rel.replace("/", os.sep))):
            bad.append("证据文件缺失：%s" % rel)
    # 3) 上游样例里那行墙钟必须还在（它是"不可复现"结论的证据本身）
    st = os.path.join(ROOT, "upstream", "gate_assembly.step")
    if os.path.isfile(st):
        raw = io.open(st, "rb").read()
        if not re.search(rb"FILE_NAME\([^,]+,'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}'", raw):
            bad.append("upstream/gate_assembly.step 不再含墙钟：不可复现结论的证据已失效")
    if bad:
        print("NOTICE 证据校验失败：")
        for b in bad:
            print("  -", b)
        return 1
    print("NOTICE 仓内证据校验通过（%d 个必备文件，跨仓互检见本地 audit）" % len(NEEDED))
    return 0


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    raise SystemExit(main())
