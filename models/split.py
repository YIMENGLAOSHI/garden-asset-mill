#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""split.py — 训练/验证划分（学自 score-universal-ir/models/split_asap.py）。

三条硬要求：按来源分层避免同族泄漏、固定 seed 可复现、
输出**相对路径清单**并把清单本身入 sha256 台账 —— 这样"这次训练用的是哪些样本"
是可核对的事实，而不是记忆。
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import random
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CORPUS = os.path.join(ROOT, "corpus", "out", "mesh2ir.jsonl")
SPLITS = os.path.join(ROOT, "models", "splits")


def load_rows(path=CORPUS):
    if not os.path.isfile(path):
        raise SystemExit("语料不存在：%s —— 先跑 corpus/export.py" % path)
    out = []
    for line in io.open(path, encoding="utf-8"):
        line = line.strip()
        if line:
            out.append(json.loads(line))
    return out


def key_of(r):
    """分层键：来源 + 文件所在目录。同目录样本多为同一零件族，跨集即泄漏。"""
    fam = os.path.dirname(r.get("rel_path", "")) or "."
    return "%s::%s" % (r.get("source_id", "?"), fam)


def stratified_split(rows, val_frac=0.25, seed=42):
    """按**来源分层 + 按目录分组**划分。

    分层键必须粗到能分出验证集、细到能防泄漏：
      * 分层 = source_id（每个来源内部各自按比例，防某个库全落一侧）
      * 分组 = source::dirname(rel_path)，同目录样本整体同侧
        （同一模型目录里的 gltf/glb/bin 是同一零件的近重复，拆开就是泄漏）
    早期版本把分组键当分层键用，导致每个目录只有一条、25% 四舍五入成 0，
    验证集为空 —— 划分"看起来跑通了"其实什么都没留出来。
    """
    groups = {}
    for r in rows:
        groups.setdefault(key_of(r), []).append(r)
    by_src = {}
    for k, g in groups.items():
        src = k.split("::")[0]
        by_src.setdefault(src, []).append((k, sorted(g, key=lambda x: x.get("rel_path", ""))))

    train, val, strata = [], [], []
    for src in sorted(by_src):
        gs = sorted(by_src[src], key=lambda kv: kv[0])
        rnd = random.Random("%s|%d" % (src, seed))
        rnd.shuffle(gs)
        total = sum(len(g) for _, g in gs)
        acc = 0
        vrows, trows = [], []
        for k, g in gs:
            if acc < val_frac * total and (total - acc) > 0:
                vrows += g
                acc += len(g)
            else:
                trows += g
        val += vrows
        train += trows
        strata.append({"stratum": src, "groups": len(gs), "total": total,
                       "train": len(trows), "val": len(vrows),
                       "pos_train": sum(x["label_prismatic"] for x in trows),
                       "pos_val": sum(x["label_prismatic"] for x in vrows)})
    return train, val, strata


def rel_list(rows):
    return sorted("%s::%s" % (r.get("source_id"), r.get("rel_path")) for r in rows)


def write(out_tag="v1", val_frac=0.25, seed=42):
    rows = load_rows()
    corpus_sha = hashlib.sha256(io.open(CORPUS, "rb").read()).hexdigest()
    train, val, strata = stratified_split(rows, val_frac, seed)
    os.makedirs(SPLITS, exist_ok=True)
    ledger = {"corpus_sha256": corpus_sha, "seed": seed, "val_frac": val_frac,
              "rows": len(rows), "train": len(train), "val": len(val),
              "strata": len(strata)}
    for name, rs in (("train", train), ("val", val)):
        lst = rel_list(rs)
        p = os.path.join(SPLITS, "%s-%s.json" % (out_tag, name))
        io.open(p, "w", encoding="utf-8").write(json.dumps(lst, ensure_ascii=False, indent=1))
        ledger[name + "_list_sha256"] = hashlib.sha256(
            json.dumps(lst, ensure_ascii=False).encode("utf-8")).hexdigest()
    io.open(os.path.join(SPLITS, "%s-ledger.json" % out_tag), "w", encoding="utf-8").write(
        json.dumps(dict(ledger, strata_detail=strata), ensure_ascii=False, indent=1))
    ov = {k: ledger[k] for k in ("rows", "train", "val", "strata", "corpus_sha256")}
    print("划分写出:", ov)
    print("  train 清单 sha256:", ledger["train_list_sha256"][:16])
    print("  val   清单 sha256:", ledger["val_list_sha256"][:16])
    leak = set(rel_list(train)) & set(rel_list(val))
    print("  跨集泄漏:", len(leak), "(必须为 0)")
    return 0 if not leak else 1


def verify(out_tag="v1", seed=42, val_frac=0.25):
    """按清单重建划分，应与台账一致 —— 证明划分不是手抄的。"""
    rows = load_rows()
    train, val, _ = stratified_split(rows, val_frac, seed)
    for name, rs in (("train", train), ("val", val)):
        p = os.path.join(SPLITS, "%s-%s.json" % (out_tag, name))
        want = json.load(io.open(p, encoding="utf-8"))
        got = rel_list(rs)
        print("  %-5s 重建一致: %s (%d 条)" % (name, want == got, len(got)))
        if want != got:
            return 1
    return 0


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    if len(sys.argv) > 1 and sys.argv[1] == "--verify":
        raise SystemExit(verify(sys.argv[2] if len(sys.argv) > 2 else "v1"))
    raise SystemExit(write(sys.argv[1] if len(sys.argv) > 1 else "v1"))
