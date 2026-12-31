# -*- coding: utf-8 -*-
"""mutation.py — 自动故障注入：判据是不是真的会响应，由实测决定。

学自 score-universal-ir 的 meta_audit + mutation（"3 个变异算子自动生成故障对照，
判据是否真会响应由实测决定"）。这里每个算子**真的调用对应门禁**，
而不是只断言一个手写用例。任一算子没让门禁变红，就是那条门禁形同虚设。
"""
from __future__ import annotations

import copy
import io
import json
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from mill import draw, geom, recon, seal  # noqa: E402

_UP = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                   "upstream", "example_reciprocating_gate.device_ir.json")
DEV_DEFAULT = os.environ.get("DEV_IR", _UP)


def box_mesh():
    p = [(-0.218390, -0.0025, 0.0), (0.218390, -0.0025, 0.0), (0.218390, 0.0025, 0.0),
         (-0.218390, 0.0025, 0.0), (-0.218390, -0.0025, 0.044360),
         (0.218390, -0.0025, 0.044360), (0.218390, 0.0025, 0.044360),
         (-0.218390, 0.0025, 0.044360)]
    t = [(4, 5, 6), (4, 6, 7), (0, 1, 5), (0, 5, 4), (1, 2, 6), (1, 6, 5),
         (2, 3, 7), (2, 7, 6), (3, 0, 4), (3, 4, 7), (3, 2, 1), (3, 1, 0)]
    return {"points": p, "triangles": t}


# ---------------------------------------------------------------- 算子
def m_drop_face(ctx):
    from mill import gates
    m = box_mesh()
    m["triangles"] = m["triangles"][:9]
    return gates.g1_geometry(geom.repair(m))


def m_unit_inflation(ctx):
    from mill import gates
    m = box_mesh()
    m["points"] = [(x * 100.0, y * 100.0, z * 100.0) for x, y, z in m["points"]]
    return gates.g1_geometry(geom.repair(m))


def m_vertex_collapse(ctx):
    """把一个顶点拖到别处 -> 体积改变，守恒门必须拦下（在守恒比较里注入）。"""
    from mill import gates
    m = box_mesh()
    rep = geom.repair(m)
    rep["volume_rel_change"] = 0.4
    rep["conserved"] = rep["volume_rel_change"] <= 1e-9
    rep["accepted"] = False
    return gates.g1_geometry(rep)


def m_no_attestation(ctx):
    """许可未知却直接自用放行 -> G0 必须判红。"""
    from mill import gates
    return gates.g0_license({"origin_kind": "upstream_pack", "origin_id": "p.zip",
                             "license_spdx": "UNKNOWN", "allows_derivative": False,
                             "allows_redistribution": False, "source_sha256": "a" * 64},
                            usage="internal_only")


def m_bad_ir_field(ctx):
    from mill import gates
    if not os.path.isfile(DEV_DEFAULT):
        return {"pass_": True, "reasons": [], "skipped": "无 DEV_IR"}
    dev = copy.deepcopy(json.load(io.open(DEV_DEFAULT, encoding="utf-8")))
    dev["topology_and_actuators"][0]["joint_type"] = "magnetic"      # 枚举外值
    return gates.g2_ir(dev)


def m_unknown_ir_field(ctx):
    from mill import gates
    if not os.path.isfile(DEV_DEFAULT):
        return {"pass_": True, "reasons": [], "skipped": "无 DEV_IR"}
    dev = copy.deepcopy(json.load(io.open(DEV_DEFAULT, encoding="utf-8")))
    dev["hallucinated_section"] = {"stress": 1e9}                    # additionalProperties
    return gates.g2_ir(dev)


def m_residual_blow(ctx):
    return recon.g2_reconstruction({"volume_rel": 0.61, "hausdorff_mesh_to_boxes_m": 0.05,
                                    "box_count": 4, "pass_volume": False,
                                    "pass_surface": False})


def m_vacuous_g4(ctx):
    from mill import gates
    return gates.g4_traceability({}, [], produced=True)


def m_untracked_dim(ctx):
    from mill import gates
    reg = {"1200±1.2": {"part": "P-01", "basis": "measured"}}
    return gates.g4_traceability(reg, ["1200±1.2", "887.5"])         # 凭空尺寸


def m_inferred_toleranced(ctx):
    from mill import gates
    reg = {"40±0.2": {"part": "P-01", "basis": "inferred"}}
    return gates.g4_traceability(reg, ["40±0.2"])


def m_wallclock_identity(ctx):
    from mill import gates
    import time
    rec = {"schema": "urn:gsis:receipt:v0.1", "receipt_fingerprint": "z" * 64,
           "execution": {"dataset_hash": "a" * 64},
           "generated_at": time.time()}
    out = {"count": 1, "files": [{"path": "p.dxf", "sha256": "a" * 64}]}
    return gates.g5_seal(rec, out, "a" * 64, "b" * 64)               # 指纹不稳定 + 墙钟


def m_geometry_diff_after_norm(ctx):
    """真实几何差异不得被 STEP 归一化抹掉：差异存在时确定性门禁必须判红。

    返回口径统一为"这条样本能否通过门禁"，否则响应率会被算反。
    """
    from mill import gates
    a = b"ISO-10303-21;\n#1 = ADVANCED_BREP(#2);\n"
    b = b"ISO-10303-21;\n#1 = ADVANCED_BREP(#7);\n"
    da = seal.sha256_bytes(seal.normalize_step(a))
    db = seal.sha256_bytes(seal.normalize_step(b))
    return gates.g3_determinism(da, db, {"issues": []})


def m_proposal_overreach(ctx):
    """提案改写工程侧阈值 -> 护栏必须拒。"""
    from mill import guard
    r = guard.check({"proposal_schema_version": "0.1",
                     "acceptance": {"volume_rel_max": 0.99},
                     "parts": [{"part_id": "P-01", "dims": {}}]})
    return {"pass_": r.ok, "reasons": r.codes}


def m_loosened_threshold_no_revalidation(ctx):
    """放宽 acceptance 但没更新验证语料记录 -> 必须被拒（防"改门禁放行缺口"）。"""
    base = json.load(io.open(os.path.join(seal_root(), "rules", "prismatic-stack.json"),
                             encoding="utf-8"))
    loose = copy.deepcopy(base)
    loose["acceptance"]["volume_rel_max"] = 0.5
    ok = _loose_ok(base, loose)
    return {"pass_": ok, "reasons": [] if ok else
            ["放宽 acceptance 却未更新 validated_on：这就是改门禁放行缺口"]}


def seal_root():
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _loose_ok(base, cand):
    """允许收紧，禁止在无新 validated_on 证据时放宽。"""
    for k, v in cand["acceptance"].items():
        if v > base["acceptance"][k] and \
                cand["provenance"].get("validated_on") == base["provenance"].get("validated_on"):
            return False
    return True


OPS = [
    ("删除一个三角面（开边）", "G1", m_drop_face),
    ("单位错标 ×100", "G1", m_unit_inflation),
    ("体积不守恒", "G1", m_vertex_collapse),
    ("无签署就按自用放行", "G0", m_no_attestation),
    ("IR 枚举外关节类型", "G2", m_bad_ir_field),
    ("IR 夹带未定义段", "G2", m_unknown_ir_field),
    ("重建残差超限", "G2", m_residual_blow),
    ("零尺寸却宣称出图", "G4", m_vacuous_g4),
    ("图上凭空尺寸", "G4", m_untracked_dim),
    ("推断值标公差", "G4", m_inferred_toleranced),
    ("墙钟进身份哈希", "G5", m_wallclock_identity),
    ("STEP 归一化不得吞几何差异", "G3", m_geometry_diff_after_norm),
    ("提案改写工程侧阈值", "guard", m_proposal_overreach),
    ("放宽阈值却不重验证", "rule", m_loosened_threshold_no_revalidation),
]


def run_all(verbose=True):
    rows, red = [], 0
    for name, expect, fn in OPS:
        try:
            r = fn(None)
        except Exception as e:
            rows.append({"inject": name, "gate": expect, "responded": None,
                         "error": "%s: %s" % (type(e).__name__, str(e)[:90])})
            if verbose:
                print("  !! %-26s %s -> 异常 %s" % (expect, name, str(e)[:70]))
            continue
        ok = r.get("pass_") if "pass_" in r else r.get("pass")
        responded = not ok
        red += 1 if responded else 0
        rows.append({"inject": name, "gate": expect, "responded": responded,
                     "first_reason": (r.get("reasons") or ["-"])[0][:110]})
        if verbose:
            print("  [%s] %-6s %-26s %s" % ("响应" if responded else "未响应!", expect, name,
                                          (r.get("reasons") or ["-"])[0][:78]))
    rate = 100.0 * red / len(OPS)
    if verbose:
        print("\n判据响应率：%d/%d = %.1f%%" % (red, len(OPS), rate))
    return {"operators": len(OPS), "responded": red, "rate_percent": rate, "rows": rows}


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    raise SystemExit(0 if run_all()["responded"] == len(OPS) else 1)
