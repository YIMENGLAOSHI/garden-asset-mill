#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""出图规矩注册表自检：数据不完整就直接失败，别等到画错图才发现。"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONV = json.load(open(os.path.join(ROOT, "chains", "drawing_conventions.json"),
                      encoding="utf-8"))


def main():
    errs = []
    for k in ("version", "numbering", "level_codes", "level_sets", "form_codes",
              "category_codes", "project_codes", "project_category_tokens",
              "sheet_set", "mandatory_marks"):
        if k not in CONV:
            errs.append("缺字段 %s" % k)
    if errs:
        print("\n".join(errs))
        return 1
    grammar = CONV["numbering"]["grammar"]
    if "<层码>" not in grammar or "<类别码>" not in grammar:
        errs.append("图号语法未包含层码/类别码占位")
    for code, cv in CONV["category_codes"].items():
        if not cv.get("cn"):
            errs.append("类别 %s 无中文名" % code)
    for pj, toks in CONV["project_category_tokens"].items():
        for ck in toks:
            if ck not in CONV["category_codes"]:
                errs.append("项目 %s 引用未注册类别 %s" % (pj, ck))
    got = [s["code"] for s in CONV["sheet_set"]]
    want = ["GP-00", "GP-01", "GP-02", "GP-03", "GP-04"]
    if got != want:
        errs.append("图纸套不完整：%s" % got)
    for m in ("projection", "datums", "scale_bar", "title_block", "grade",
             "crossref"):
        if m not in CONV["mandatory_marks"]:
            errs.append("强制标注缺 %s" % m)
    for ls, v in CONV["level_sets"].items():
        for c in v["codes"]:
            if c not in CONV["level_codes"]:
                errs.append("level_sets[%s] 的 %s 未登记进 level_codes" % (ls, c))
    if errs:
        print("规矩注册表有问题：")
        for e in errs:
            print("   -", e)
        return 1
    print("规矩注册表自检通过：%s｜层码 %d｜类别码 %d｜项目 %d｜图纸套 %d" % (
        CONV["version"], len(CONV["level_codes"]), len(CONV["category_codes"]),
        len(CONV["project_codes"]), len(CONV["sheet_set"])))
    return 0


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    raise SystemExit(main())
