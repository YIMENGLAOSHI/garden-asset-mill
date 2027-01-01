#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""CI 冒烟：造一个三件小装配体，把索引套与带图号零件图册真跑一遍。

只验『生成成功』不够，必须验规矩的闭合条件：
  1 GP-00…GP-03 四张套图齐全；
  2 零件图册每一页都印了图号（四处一致的那一处落地）；
  3 codes.json 覆盖全部构件；
  4 图号语法合法且唯一。
"""
import json
import os
import re
import shutil
import sys

import numpy as np
import trimesh

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))
import make_key_plan as mk  # noqa: E402

GRAMMAR = re.compile(r"^[A-Z]{3}-[A-Z0-9]{2,7}-\d{2}$")


def build_fixture(d):
    os.makedirs(d, exist_ok=True)
    made = {}
    spec = [("Base | Plinth", [70.0, 70.0, 12.0], [0.0, 0.0, 0.0]),
            ("Column | Timber", [10.0, 10.0, 60.0], [-22.0, 0.0, 12.0]),
            ("Roof | Curved roof", [80.0, 60.0, 8.0], [0.0, 0.0, 72.0])]
    for i, (name, dim, c) in enumerate(spec, 1):
        m = trimesh.creation.box(extents=dim)
        m.apply_translation(c)
        fn = "SMK%03d.stl" % i
        m.export(os.path.join(d, fn))
        made[fn] = name
    return made


def main():
    tmp = os.path.join(ROOT, "build", "_ci_smoke_parts")
    out = os.path.join(ROOT, "build", "_ci_smoke_out")
    for p in (tmp, out):
        if os.path.isdir(p):
            shutil.rmtree(p)
    nm = build_fixture(tmp)
    json.dump(nm, open(os.path.join(tmp, "namemap.json"), "w", encoding="utf-8"))
    items = mk.assign_numbers(mk.load_items(tmp, nm), "SMK")
    if len(items) != 3:
        print("装配体应有 3 件，实得 %d" % len(items))
        return 1
    mk.main(tmp, out, "SMK", "冒烟装配体", "1:1", "CI 合成件，无真实基准", nm)
    errs = []
    for f in ("GP-00_rules.png", "GP-01_front.png", "GP-02_side.png",
              "GP-03_plans.png"):
        fp = os.path.join(out, f)
        if not os.path.isfile(fp) or os.path.getsize(fp) < 20000:
            errs.append("缺图或图过小：%s" % f)
    codes = json.load(open(os.path.join(out, "codes.json"), encoding="utf-8"))
    if set(codes) != set(nm):
        errs.append("codes.json 未覆盖全部构件：%s vs %s" % (len(codes), len(nm)))
    cs = list(codes.values())
    if len(set(cs)) != len(cs):
        errs.append("图号重复")
    for c in cs:
        if not GRAMMAR.match(c):
            errs.append("图号不合语法：%s" % c)
    import subprocess
    base = [sys.executable, "tools/make_mfg_pack.py",
            "--assets", "build/_ci_smoke_parts",
            "--outdir", out + "_atlas",
            "--codes", os.path.join(out, "codes.json")]
    # 反向用例：缺尺寸依据必须拒绝出图。两册"真实模型"图册就是在这种情况下
    # 印出了千倍尺寸，所以这条拒绝行为本身要进 CI，而不是靠人记得写。
    r0 = subprocess.run(base, cwd=ROOT, capture_output=True, text=True,
                        timeout=900)
    if r0.returncode == 0:
        errs.append("未给 --size-basis 却成功出图：尺寸依据闸门失效")
    r = subprocess.run(base + ["--size-basis", "CI 冒烟件：按 1 单位 = 1 mm 出图"],
                       cwd=ROOT, capture_output=True, text=True, timeout=900)
    if r.returncode:
        errs.append("零件图册生成失败：" + ((r.stdout or "") + (r.stderr or "")).strip()[-160:])
    else:
        try:
            import pymupdf
        except Exception as e:                    # noqa: BLE001
            errs.append("无法反读图册核验图号（缺 PyMuPDF？%s）——核验未执行，"
                        "不得当作通过" % type(e).__name__)
        else:
            d = pymupdf.open(os.path.join(out + "_atlas", "加工图册.pdf"))
            n = d.page_count
            hit = sum(1 for pg in d if "图号" in pg.get_text())
            if n != len(cs):
                errs.append("图册页数 %d ≠ 构件数 %d" % (n, len(cs)))
            if hit != n:
                errs.append("有 %d/%d 页未印图号" % (n - hit, n))
            print("图册 %d 页，全部带图号：%s" % (n, hit == n))
    if errs:
        print("冒烟不合格：")
        for e in errs:
            print("   -", e)
        return 1
    print("索引套与图号闭合冒烟通过 ✓")
    return 0


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    raise SystemExit(main())
