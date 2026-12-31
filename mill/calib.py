# -*- coding: utf-8 -*-
"""calib.py — 标定前提审计（移植 score-universal-ir/scoreir/calibration.py 的思路）。

回答"要不要权重/标定"的正确顺序不是"要不要"，而是**四个前提成不成立**：
任一不成立时，标定不是在修正误差，而是在**制造误差**，而且会让门禁显得更科学地失效。

  P1 组内可估：样本够、组内有变异。全组同一个值时，"基线"只是那个常数。
  P2 组内单峰：双峰组里取中位数落在无人区，两簇都被判偏离。
     按族平移会把少数派的真实缺陷洗成"该族常态" —— 最坏结局。
  P3 组间是平移而非少数样本驱动：η² 高不等于族效应，删一部就崩的 η² 不是证据。
  P4 标定不得洗白既有判据：被标定"救回来"的样本要逐个可解释，否则是放行缺口。
"""
from __future__ import annotations

import math
import sys
from dataclasses import dataclass, field


def _q(xs, p):
    if not xs:
        return 0.0
    s = sorted(xs)
    k = (len(s) - 1) * p
    lo, hi = int(math.floor(k)), int(math.ceil(k))
    return s[lo] if lo == hi else s[lo] + (s[hi] - s[lo]) * (k - lo)


def _mad(xs, center):
    return _q([abs(x - center) for x in xs], 0.5)


def _clusters(xs):
    """判峰：看**中位附近有没有质量**。双峰组的中位数落在无人区。

    早期版本用"相邻间隙中位数"做基准，遇到组内大量重复值时间距中位数为 0，
    判据被短路，双峰完全测不出来（自测当场抓到）。
    """
    if len(xs) < 4:
        return 1
    med = _q(xs, 0.5)
    spread = max(xs) - min(xs)
    if spread <= 0:
        return 1
    near = sum(1 for v in xs if abs(v - med) <= 0.25 * spread)
    return 2 if near / len(xs) < 0.25 else 1


@dataclass
class GroupProfile:
    name: str
    values: list = field(default_factory=list)

    @property
    def n(self):
        return len(self.values)

    @property
    def median(self):
        return _q(self.values, 0.5) if self.values else 0.0

    @property
    def mad(self):
        return _mad(self.values, self.median)

    @property
    def unique(self):
        return len({round(v, 12) for v in self.values})

    @property
    def spread(self):
        return (max(self.values) - min(self.values)) if self.values else 0.0

    @property
    def clusters(self):
        return _clusters(self.values)


def eta2(groups):
    """组间方差占比。"""
    allv = [v for g in groups for v in g.values]
    if len(allv) < 2:
        return 0.0
    gm = sum(allv) / len(allv)
    # SS_between 用组均值（标准定义）。用中位数会让"少数离群样本抬高组间差异"
    # 这种情形被掩盖，而 P3 要审的正是它。
    ssb = sum(len(g.values) * ((sum(g.values) / len(g.values)) - gm) ** 2 for g in groups)
    sst = sum((v - gm) ** 2 for v in allv)
    return ssb / sst if sst > 1e-18 else 0.0


def loo_eta2(groups):
    """逐个剔除后 η² 的最小值：删一部就崩，说明效应由离群样本驱动。"""
    base = eta2(groups)
    if base <= 0:
        return 0.0, 0.0
    worst = base
    for gi, g in enumerate(groups):
        for vi in range(len(g.values)):
            cut = [GroupProfile(h.name, list(h.values)) for h in groups]
            cut[gi].values.pop(vi)
            cut = [h for h in cut if h.values]
            worst = min(worst, eta2(cut))
    return base, worst


def assess(groups, min_n=8, require_variation=True, max_clusters=1,
           loo_tolerance=0.35):
    """返回 (findings, calibratable)。findings 是带严重度的条目。"""
    findings = []
    for g in groups:
        if g.n < min_n:
            findings.append({"premise": "P1", "severity": "block", "group": g.name,
                             "detail": "样本 %d < %d，组内基线不可估" % (g.n, min_n)})
        if require_variation and g.unique <= 1:
            findings.append({"premise": "P1", "severity": "block", "group": g.name,
                             "detail": "组内取值全相同（唯一值 %d）：所谓基线就是那个常数"
                                       % g.unique})
        if g.clusters > max_clusters:
            findings.append({"premise": "P2", "severity": "block", "group": g.name,
                             "detail": "组内 %d 峰（n=%d，中位 %.4f，MAD %.4f）："
                                       "平移会把少数派的真实缺陷洗成该组常态"
                                       % (g.clusters, g.n, g.median, g.mad)})
    base, loo = loo_eta2(groups)
    collapse = 1.0 - (loo / base) if base > 1e-12 else 0.0
    # 判据用"崩塌比例"而不是 η² 绝对值：单个极端样本会同时抬高组间差与总方差，
    # 使 η² 停在很低的位置（实测 0.053，与离群值取 30 还是 300 无关），
    # 但删掉那个样本 η² 就归零。只看 η²>=0.1 会把这种假效应整个漏掉。
    if base >= 0.02 and collapse > loo_tolerance:
        findings.append({"premise": "P3", "severity": "warn", "group": "<all>",
                         "detail": "η²=%.4f 但留一后跌到 %.4f（崩塌 %.1f%%）："
                                   "组间差异由少数样本驱动，不是族效应"
                                   % (base, loo, 100.0 * collapse)})
    calibratable = not [f for f in findings if f["severity"] == "block"]
    return findings, {"eta2": round(base, 4), "loo_eta2": round(loo, 4),
                      "collapse_ratio": round(collapse, 4),
                      "calibratable": calibratable,
                      "groups": [{"name": g.name, "n": g.n, "unique": g.unique,
                                  "median": round(g.median, 6), "mad": round(g.mad, 6),
                                  "clusters": g.clusters} for g in groups]}


def p4_washed_out(before, after):
    """before/after: {样本id: 判据是否通过}。统计被标定从 RED 翻成 PASS 的样本。"""
    rescued = [k for k in before if not before[k] and after.get(k)]
    return {"rescued_count": len(rescued), "rescued_ids": rescued[:20],
             "requires_explanation": bool(rescued),
             "detail": "被标定救回 %d 个原判红样本，每个都必须逐条给出可解释理由，"
                       "否则这就是放行缺口" % len(rescued)}


# ---------------------------------------------------------------- 自检
def selftest():
    ok = True
    g_small = GroupProfile("small", [0.1] * 5)
    f, s = assess([g_small])
    assert any(x["premise"] == "P1" for x in f), "P1 样本不足未识别"
    print("  [ok] P1 样本不足 -> block")

    g_flat = GroupProfile("flat", [0.2] * 12)
    f, s = assess([g_flat])
    assert any("全相同" in x["detail"] for x in f), "P1 无变异未识别"
    print("  [ok] P1 组内无变异 -> block")

    g_bi = GroupProfile("bimodal", [0.01] * 9 + [0.9] * 9)
    f, s = assess([g_bi])
    assert any(x["premise"] == "P2" for x in f), "P2 双峰未识别"
    print("  [ok] P2 双峰 -> block（拒绝平移标定）")

    good = [GroupProfile("a", [0.10, 0.11, 0.12, 0.09, 0.115, 0.105, 0.1, 0.12]),
            GroupProfile("b", [0.30, 0.31, 0.29, 0.32, 0.3, 0.28, 0.33, 0.31])]
    f, s = assess(good)
    assert s["calibratable"], "干净的两组应可标定：%s" % f
    print("  [ok] 两组单峰有变异 -> calibratable=%s η²=%.3f"
          % (s["calibratable"], s["eta2"]))

    # a 组里那一个极大值把组均值抬起来，制造出"看起来有组间效应"；
    # 删掉它 η² 就塌 —— 正是要拦的形态。
    outl = [GroupProfile("a", [0.10] * 9 + [30.0]),
            GroupProfile("b", [0.11] * 9 + [0.00])]
    f, s = assess(outl)
    hit = any(x["premise"] == "P3" for x in f)
    assert hit, "P3 离群驱动未识别：eta2=%s loo=%s" % (s["eta2"], s["loo_eta2"])
    print("  [ok] P3 删样本即崩 η²=%.3f -> loo=%.3f" % (s["eta2"], s["loo_eta2"]))

    w = p4_washed_out({"x1": False, "x2": False, "x3": True},
                      {"x1": True, "x2": False, "x3": True})
    assert w["rescued_count"] == 1 and w["requires_explanation"], "P4 未识别被救回样本"
    print("  [ok] P4 救回样本必须解释 -> %s" % w["rescued_ids"])
    return 0 if ok else 1


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    raise SystemExit(selftest())
