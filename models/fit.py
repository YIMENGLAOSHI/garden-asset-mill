#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""fit.py — 「要不要训练/权重」的实测回答，不是意见。

做法：零依赖逻辑回归（确定性零初始化，无随机数），在本地语料上拟合
"该网格能否被棱柱规则成功重建"，并**与单特征阈值基线做消融对比**。

结论的取法：
  * 若单个几何特征就已给出高 AUC，那就不该引入权重 —— 规则+残差门禁已经够；
  * 只有当模型显著超过基线，权重才成为管线的一部分（写入 prismatic_score 供规则使用）。
权重与指标全部落盘，可离线复算；不装 torch、不接在线接口。
"""
from __future__ import annotations

import hashlib
import io
import json
import math
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

SPLITS = os.path.join(ROOT, "models", "splits")
WEIGHTS = os.path.join(ROOT, "models", "weights")
FEATS = ["planar_area_ratio", "z_monotone_ratio", "genus_proxy",
         "log_faces", "log_aspect", "log_min_thick", "log_diag"]


def _log(x):
    return math.log1p(max(x, 0.0))


def vectorize(r):
    return [float(r.get("planar_area_ratio", 0.0)), float(r.get("z_monotone_ratio", 0.0)),
            float(max(r.get("genus_proxy", 0), 0)), _log(r.get("tris", 0)),
            _log(min(r.get("aspect_ratio", 1.0), 1e6)),
            _log(r.get("bbox_min_thickness_m", 0.0)), _log(r.get("bbox_diag_m", 0.0))]


def load(tag="v1"):
    rows = []
    for line in io.open(os.path.join(ROOT, "corpus", "out", "mesh2ir.jsonl"),
                        encoding="utf-8"):
        if line.strip():
            rows.append(json.loads(line))
    key = lambda r: "%s::%s" % (r["source_id"], r["rel_path"])
    tr = set(json.load(io.open(os.path.join(SPLITS, "%s-train.json" % tag), encoding="utf-8")))
    va = set(json.load(io.open(os.path.join(SPLITS, "%s-val.json" % tag), encoding="utf-8")))
    return [r for r in rows if key(r) in tr], [r for r in rows if key(r) in va], rows


def auc(pos, neg):
    """Mann-Whitney U，精确计算，不用抽样近似。"""
    if not pos or not neg:
        return 0.0
    allv = sorted((s, 1 if s in set(pos) else 0) for s in pos + neg)
    ranks, i = {}, 0
    vals = pos + neg
    sv = sorted(range(len(vals)), key=lambda k: vals[k])
    r = 0
    while r < len(sv):
        q = r
        while q + 1 < len(sv) and vals[sv[q + 1]] == vals[sv[r]]:
            q += 1
        avg = (r + q) / 2.0 + 1
        for k in range(r, q + 1):
            ranks[sv[k]] = avg
        r = q + 1
    sp = sum(ranks[i] for i in range(len(pos)))
    n1, n2 = len(pos), len(neg)
    return (sp - n1 * (n1 + 1) / 2.0) / (n1 * n2)


def boot_ci(pos, neg, iters=2000, seed=42):
    """确定性 bootstrap：AUC 点估计必须有区间，否则 29 个样本能给出 1.0 的假象。"""
    import random
    if not pos or not neg:
        return {"auc": None, "ci95": None, "note": "某类为空，AUC 不可估"}
    rnd = random.Random(seed)
    vals = []
    for _ in range(iters):
        bp = [pos[rnd.randrange(len(pos))] for _ in range(len(pos))]
        bn = [neg[rnd.randrange(len(neg))] for _ in range(len(neg))]
        vals.append(auc(bp, bn))
    vals.sort()
    return {"auc": round(auc(pos, neg), 4),
            "ci95": [round(vals[int(0.025 * len(vals))], 4),
                     round(vals[min(len(vals) - 1, int(0.975 * len(vals)))], 4)],
            "iters": iters, "n_pos": len(pos), "n_neg": len(neg),
            "note": "样本量小，区间宽度就是诚实性的一部分"}


def premise_audit(tr, va):
    """用 calib.py 的前提审计反过来审这个模型自己够不够格进主链。"""
    from mill.calib import GroupProfile, assess
    g_pos = GroupProfile("val_pos", [float(r["label_prismatic"]) for r in va
                                     if r["label_prismatic"]])
    g_neg = GroupProfile("val_neg", [0.0 for r in va if not r["label_prismatic"]])
    f, s = assess([GroupProfile("val_n", [float(len(va))]),
                   GroupProfile("val_pos_n", [float(len(tr) and 1)])], min_n=30)
    return {"val_n": len(va), "val_pos": len(g_pos.values), "val_neg": len(g_neg.values),
            "min_val_required": 30,
            "enough_samples": len(va) >= 30,
            "assess_findings": [x["detail"] for x in f][:2],
            "calibratable_claim": len(va) >= 30}


def _verdict(model_auc, rule_auc, n_pos, n_neg):
    ci_lo = None
    if n_pos >= 30 and n_neg >= 30:
        if model_auc - rule_auc < 0.05:
            return "单特征阈值已接近模型：权重不进主链，规则+残差门禁足够"
        return "模型显著优于基线且样本量达标：权重作为规则特征 prismatic_score 使用"
    return ("样本量不达标（val 正 %d / 负 %d，<30）：AUC 仅作观察值，"
            "不得据此把权重接入主链；先扩语料再判" % (n_pos, n_neg))


def train(tag="v1", epochs=4000, lr=0.35, l2=1e-3):
    tr, va, rows = load(tag)
    if not tr or not va:
        raise SystemExit("训练/验证集为空：先跑 split.py")
    X = [vectorize(r) for r in tr]
    y = [float(r["label_prismatic"]) for r in tr]
    mean = [sum(col) / len(col) for col in zip(*X)]
    std = [math.sqrt(sum((v - m) ** 2 for v in col) / len(col)) or 1.0
           for col, m in zip(zip(*X), mean)]

    def zs(row):
        return [(v - m) / s for v, m, s in zip(vectorize(row), mean, std)]

    def sigmoid(z):
        return 1.0 / (1.0 + math.exp(-max(-50.0, min(50.0, z))))

    w = [0.0] * len(FEATS)                  # 确定性零初始化：训练过程不含随机数
    b = 0.0
    Z = [zs(r) for r in tr]
    n = len(tr)
    for _ in range(epochs):
        gw = [0.0] * len(FEATS)
        gb = 0.0
        for xi, yi in zip(Z, y):
            e = sigmoid(b + sum(a * c for a, c in zip(w, xi))) - yi
            gb += e
            for j, v in enumerate(xi):
                gw[j] += e * v
        w = [wj - lr * (g / n + l2 * wj) for wj, g in zip(w, gw)]
        b -= lr * gb / n

    def score(rows_):
        return [sigmoid(b + sum(a * c for a, c in zip(w, zs(r)))) for r in rows_]

    sp, sn = [], []
    for r, s in zip(va, score(va)):
        (sp if r["label_prismatic"] else sn).append(s)
    pred = [1 if s >= 0.5 else 0 for s in score(va)]
    truth = [r["label_prismatic"] for r in va]
    acc = sum(1 for a, c in zip(pred, truth) if a == c) / max(1, len(truth))
    rec_pos = sum(1 for a, c in zip(pred, truth) if a == 1 and c == 1) / max(
        1, sum(truth))
    rec_neg = sum(1 for a, c in zip(pred, truth) if a == 0 and c == 0) / max(
        1, len(truth) - sum(truth))
    model_auc = auc(sp, sn)

    # 消融：不训练、直接用单几何特征阈值，能到多少
    abl = {}
    for f in ("planar_area_ratio", "z_monotone_ratio"):
        pv = [r[f] for r in va if r["label_prismatic"] == 1]
        nv = [r[f] for r in va if r["label_prismatic"] == 0]
        abl[f] = round(auc(pv, nv), 4)
    rule_auc = auc([r["planar_area_ratio"] for r in va if r["label_prismatic"]],
                   [r["planar_area_ratio"] for r in va if not r["label_prismatic"]])

    corpus_sha = hashlib.sha256(io.open(
        os.path.join(ROOT, "corpus", "out", "mesh2ir.jsonl"), "rb").read()).hexdigest()
    ledger = json.load(io.open(os.path.join(SPLITS, "%s-ledger.json" % tag), encoding="utf-8"))
    obj = {
        "model": "asset-mill/prismatic-logreg", "version": "1.0.0",
        "features": FEATS, "mean": mean, "std": std, "weights": w, "bias": b,
        "hyperparams": {"epochs": epochs, "lr": lr, "l2": l2, "init": "zeros",
                        "randomness": "none"},
        "metrics": {"train_n": n, "val_n": len(va), "auc": round(model_auc, 4),
                    "accuracy": round(acc, 4), "recall_pos": round(rec_pos, 4),
                    "recall_neg": round(rec_neg, 4)},
        "ablation_single_feature_auc": abl,
        "val_ci": boot_ci(sp, sn),
        "premise_audit": premise_audit(tr, va),
        "verdict": _verdict(model_auc, rule_auc, len(sp), len(sn)),
        "provenance": {"corpus_sha256": corpus_sha,
                       "split_ledger": ledger.get("train_list_sha256"),
                       "val_list": ledger.get("val_list_sha256"),
                       "seed": ledger.get("seed"), "trained_on": "local corpus only"},
    }
    os.makedirs(WEIGHTS, exist_ok=True)
    p = os.path.join(WEIGHTS, "prismatic_v1.json")
    io.open(p, "w", encoding="utf-8").write(json.dumps(obj, ensure_ascii=False, indent=1))
    print("训练完成：val AUC=%.4f  acc=%.4f  recall_pos=%.4f  recall_neg=%.4f"
          % (model_auc, acc, rec_pos, rec_neg))
    print("单特征基线 AUC:", abl)
    print("结论:", obj["verdict"])
    print("权重 ->", p)
    return obj


def verify(tag="v1"):
    """重训一次，必须与已提交权重逐位相同；再前向复算指标，必须一致。"""
    p = os.path.join(WEIGHTS, "prismatic_v1.json")
    a = json.load(io.open(p, encoding="utf-8"))
    b_ = train(tag)
    same = a["weights"] == b_["weights"] and a["bias"] == b_["bias"]
    print("重训权重逐位一致:", same)
    print("指标一致:", a["metrics"] == b_["metrics"])
    return 0 if same and a["metrics"] == b_["metrics"] else 1


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    if len(sys.argv) > 1 and sys.argv[1] == "verify":
        raise SystemExit(verify())
    train(sys.argv[1] if len(sys.argv) > 1 else "v1")
