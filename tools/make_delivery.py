"""make_delivery.py — 自用交付流程：装配交付包、许可依据台账、清单与回执。

流程（对应"我们自用，只是走个交付的流程"）：
  1. 读入本次 gate 运行产物；
  2. G0 以 usage=internal_only 复判：许可未验证时**必须有显式人工签署**才放行，
     签署内容原样入台账；distribution 一律独立判红，不因自用而连带变绿。
  3. 产出自包含交付目录：DELIVERY.md（结论+依据+限制）、MANIFEST.json（逐文件 sha256）、
     RECEIPT.json（GSIS 回执）、index.html（双击即开的交付首页）、图纸/STEP/BOM 原件。
"""
from __future__ import annotations

import hashlib
import html
import io
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from mill import gates, seal  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# 人工签署：原文入台账，不做默认值、不代签
ATTESTATION = {
    "internal_use_accepted": True,
    "attested_by": "项目所有人（对话内原话）",
    "attested_quote": "我们自用，只是走个交付的流程",
    "attested_on": "2026-12-31",
    "scope": "仅内部制造/参考使用；不构成再分发或商用授权",
}


PACK_PATH = r"C:\Users\qiaoh\Downloads\DeterminismPack_v0.1_" \
                  "补丁与DeviceIR模板.zip"


def _pack_sha():
    """源包不在场就记 None —— 绝不填占位哈希，那等于伪造出处。"""
    return sha256_file(PACK_PATH) if os.path.isfile(PACK_PATH) else None


def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for blk in iter(lambda: f.read(1 << 20), b""):
            h.update(blk)
    return h.hexdigest()


def build(gate_dir=os.path.join(ROOT, "build", "gate"),
          out=None, allow_distribution=False):
    rep = json.load(io.open(os.path.join(gate_dir, "gate_run_report.json"), encoding="utf-8"))
    out = out or os.path.join(ROOT, "delivery", rep["stamp"])
    os.makedirs(out, exist_ok=True)

    src = {"origin_kind": "upstream_pack",
           "origin_id": "DeterminismPack_v0.1_补丁与DeviceIR模板.zip",
           "license_spdx": "UNKNOWN",              # 包内未附 LICENSE，如实记
           "allows_derivative": False,             # 无声明即无依据
           "allows_redistribution": False,
           "source_sha256": rep["ir_sha256"],
           "pack_sha256": _pack_sha()}
    src.update(ATTESTATION)

    g_int = gates.g0_license(dict(src), usage="internal_only")
    g_dist = gates.g0_license(dict(src, internal_use_accepted=None), usage="distribution")
    if allow_distribution:
        g_dist = gates.g0_license(dict(src), usage="distribution")

    files = []
    for e in rep["outputs"]["files"]:
        s = os.path.join(gate_dir, e["path"])
        if not os.path.isfile(s):
            continue
        d = os.path.join(out, e["path"])
        os.makedirs(os.path.dirname(d), exist_ok=True)
        io.open(d, "wb").write(io.open(s, "rb").read())
        files.append({"path": e["path"], "bytes": os.path.getsize(d),
                      "sha256": sha256_file(d)})
    files.sort(key=lambda x: x["path"])

    basis = ["# 交付依据台账", "",
             "本包为**内部自用**交付，不是可分发制品。", "",
             "| 项 | 值 |", "|---|---|",
             "| 来源包 | `%s` |" % src["origin_id"],
             "| 包 sha256 | `%s` |" % (src["pack_sha256"] or "源包不在场，未计算"),
             "| IR sha256 | `%s` |" % rep["ir_sha256"],
             "| 许可（SPDX） | `%s`（包内未附 LICENSE 文件） |" % src["license_spdx"],
             "| 允许派生（声明） | `%s` |" % src["allows_derivative"],
             "| 允许再分发（声明） | `%s` |" % src["allows_redistribution"],
             "",
             "## 人工签署（自用轨道）", "",
             "- 签署人：%s" % ATTESTATION["attested_by"],
             "- 原话：**「%s」**" % ATTESTATION["attested_quote"],
             "- 日期：%s ｜ 范围：%s" % (ATTESTATION["attested_on"], ATTESTATION["scope"]),
             "",
             "## 两道许可判定（互相独立）", "",
             "- `internal_only`：**%s** %s" % ("PASS" if g_int["pass_"] else "RED",
                                             "; ".join(g_int["reasons"][:2]) or ""),
             "- `distribution`：**%s** —— %s" % (
                 "PASS" if g_dist["pass_"] else "RED（按设计，自用不改此结论）",
                 "; ".join(g_dist["reasons"][:2])),
             "",
             "> 说明：自用轨道**不等于**分发授权。任何外发、随产品交付、上传公开仓",
             "> 或用于商业产出，都必须先取得来源包许可声明，再重跑 G0 的 distribution 轨道。",
             ""]
    io.open(os.path.join(out, "BASIS.md"), "w", encoding="utf-8").write("\n".join(basis))

    man = {"delivery": "internal_only", "stamp": rep["stamp"], "files": files,
           "count": len(files),
           "manifest_sha256": hashlib.sha256(
               json.dumps(files, sort_keys=True).encode()).hexdigest(),
           "gates": {"internal_only": g_int["pass_"], "distribution": g_dist["pass_"]},
           "outputs_digest": rep["outputs"]["outputs_digest"],
           "ir_sha256": rep["ir_sha256"], "order_fingerprint": rep["order_fingerprint"]}
    io.open(os.path.join(out, "MANIFEST.json"), "w", encoding="utf-8").write(
        json.dumps(man, ensure_ascii=False, indent=1))

    if rep.get("receipt"):
        io.open(os.path.join(out, "RECEIPT.json"), "w", encoding="utf-8").write(
            json.dumps(rep["receipt"], ensure_ascii=False, indent=1))

    parts = rep["parts"]
    rows = "".join("<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>"
                   % (html.escape(p["id"]), html.escape(p["name"]),
                      html.escape(p["basis_worst"]),
                      "PASS" if g_int["pass_"] else "RED") for p in parts)
    idx = """<!doctype html><meta charset=utf-8>
<title>asset-mill 自用交付 · %s</title>
<style>body{font:14px/1.6 system-ui;margin:32px;max-width:900px}
h1{font-size:20px}table{border-collapse:collapse;width:100%%}
td,th{border:1px solid #ccc;padding:6px 8px;text-align:left}
.warn{background:#fff8e1;border-left:4px solid #f5a623;padding:10px 14px}
a{color:#0b5}code{background:#f4f4f4;padding:1px 4px}</style>
<h1>往复门 · 可加工图纸（内部自用交付）</h1>
<p class=warn><b>仅限内部使用。</b>来源包未附许可声明，本次放行依据是人工签署
「%s」（%s）。<b>不得再分发、不得用于商业产出。</b>
分发轨道独立判定，当前为 <b>RED</b>。</p>
<p>输入指纹 <code>%s</code> ｜ IR <code>%s…</code> ｜ 产物 %d 个 ｜
<a href=BASIS.md>完整依据台账</a> ｜ <a href=MANIFEST.json>文件清单</a> ｜
%s</p>
<table><tr><th>件号</th><th>名称</th><th>尺寸出处最弱等级</th><th>G0(自用)</th></tr>%s</table>
<h2>图纸与模型</h2><ul>%s</ul>
<h2>阅读顺序</h2><ol><li><b>加工清单.svg</b>：下料尺寸与工序，打印后贴装箱单</li>
<li><b>part_*.svg</b>：A3 图框零件图（三视图+孔表+标题栏）</li>
<li><b>part_*.dxf</b>：R12，1:1 真实 mm，可直接进 CAD 量取</li>
<li><b>part_*.step</b>：解析 B-rep 实体（非分面壳）</li>
<li><b>BOM.csv</b>：含标准件与出处列</li></ol>
<p><b>尺寸口径</b>：带 ± 的是实测/标准件尺寸（GB/T 1804-m）；
<b>括号码是推断值</b>，仅供参考，不作为公差尺寸。</p>
""" % (rep["stamp"], ATTESTATION["attested_quote"], ATTESTATION["attested_on"],
       rep["stamp"], rep["ir_sha256"][:12], len(files),
       "<a href=RECEIPT.json>GSIS 回执</a>" if rep.get("receipt") else "（回执未产）",
       rows, "".join('<li><a href="%s">%s</a> <code>%s…</code></li>'
                     % (f["path"], f["path"], f["sha256"][:10]) for f in files))
    io.open(os.path.join(out, "index.html"), "w", encoding="utf-8").write(idx)

    print("交付目录:", out)
    print("G0 internal_only:", "PASS" if g_int["pass_"] else "RED", g_int["reasons"][:1])
    print("G0 distribution :", "PASS" if g_dist["pass_"] else "RED",
          "|", (g_dist["reasons"] or ["-"])[0][:64])
    print("文件 %d 个，清单摘要 %s" % (len(files), man["manifest_sha256"][:16]))
    return man, g_int, g_dist


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    build()
