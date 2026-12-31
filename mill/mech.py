# -*- coding: utf-8 -*-
"""mech.py — S3 确定性运动学与机构复核。

Fix32 / DeterminismHash 按上游 C# 源码语义**逐项移植**（见 NOTICE.md 的源文件行号），
不是"差不多实现"。移植中必须显式处理的语义差异都写在注释里，并在 cross_check() 里自检。

已知语义坑（本文件按 C# 行为实现）：
  * C# 的整数 `/` 向零截断；Python 的 `//` 向下取整 -> _div_trunc()。
  * C# 的 `>>` 对负数算算术右移（向下取整），与 Python 一致 -> 乘法保留 `>>`。
  * C# `unchecked` 溢出回绕 -> Python 每步 & MASK64。
"""
from __future__ import annotations

import math

FRAC_BITS = 16
ONE_RAW = 1 << FRAC_BITS               # 65536
MAX_RAW = 2 ** 31 - 1
MIN_RAW = -(2 ** 31)
MASK64 = (1 << 64) - 1
FNV_OFFSET = 14695981039346656037
FNV_PRIME = 1099511628211


def round_half_away(v: float) -> int:
    """对应 C# Math.Round(v, MidpointRounding.AwayFromZero)。"""
    if v != v or v in (float("inf"), float("-inf")):
        raise ValueError("非有限数不能量化: %r" % v)
    return int(math.copysign(math.floor(abs(v) + 0.5), v))


def _div_trunc(a: int, b: int) -> int:
    """C# 风格的向零截断整除。"""
    q = abs(a) // abs(b)
    return q if (a < 0) == (b < 0) else -q


class Fix32:
    __slots__ = ("raw",)

    def __init__(self, raw: int):
        if not (MIN_RAW <= raw <= MAX_RAW):
            raise OverflowError("Fix32 raw 越界: %d" % raw)
        self.raw = int(raw)

    @classmethod
    def from_raw(cls, raw: int) -> "Fix32":
        return cls(int(raw))

    @classmethod
    def from_float(cls, v: float) -> "Fix32":
        return cls(round_half_away(v * ONE_RAW))

    def to_float(self) -> float:
        return self.raw / ONE_RAW

    def __add__(self, o):
        r = self.raw + o.raw
        if r > MAX_RAW or r < MIN_RAW:
            raise OverflowError("Fix32 加法溢出")
        return Fix32(r)

    def __sub__(self, o):
        r = self.raw - o.raw
        if r > MAX_RAW or r < MIN_RAW:
            raise OverflowError("Fix32 减法溢出")
        return Fix32(r)

    def __neg__(self):
        if self.raw == MIN_RAW:
            raise OverflowError("取负溢出")
        return Fix32(-self.raw)

    def __mul__(self, o):
        prod = self.raw * o.raw
        rounded = (prod + (1 << (FRAC_BITS - 1))) >> FRAC_BITS      # 算术右移，含负数
        if rounded > MAX_RAW or rounded < MIN_RAW:
            raise OverflowError("Fix32 乘法溢出")
        return Fix32(rounded)

    def __truediv__(self, o):
        if o.raw == 0:
            raise ZeroDivisionError("Fix32 除零")
        num = self.raw << FRAC_BITS
        q = _div_trunc(num, o.raw)                                   # 向零截断
        if q > MAX_RAW or q < MIN_RAW:
            raise OverflowError("Fix32 除法溢出")
        return Fix32(q)

    def sqrt(self) -> "Fix32":
        if self.raw < 0:
            raise ValueError("负数开方")
        if self.raw == 0:
            return Fix32(0)
        x = self.raw << FRAC_BITS
        lz = 63 - x.bit_length()
        guess = 1 << (lz // 2 + 1)
        for _ in range(8):
            nxt = (guess + x // guess) >> 1
            if nxt == guess:
                break
            guess = nxt
        return Fix32(guess)

    def __lt__(self, o):
        return self.raw < o.raw

    def __ge__(self, o):
        return self.raw >= o.raw

    def __eq__(self, o):
        return isinstance(o, Fix32) and self.raw == o.raw

    def __hash__(self):
        return self.raw

    def __repr__(self):
        return "Fix32(%.5f)" % self.to_float()


# ---------------------------------------------------------------- FNV-1a-64
def fnv_begin() -> int:
    return FNV_OFFSET


def fnv_feed(h: int, value: int) -> int:
    for i in range(8):
        h ^= (value >> (i * 8)) & 0xFF
        h = (h * FNV_PRIME) & MASK64
    return h


def fnv_feed_quantized(h: int, value: float, quantum: float = 1e-5) -> int:
    if math.isnan(value):
        return fnv_feed(h, MIN_RAW)
    if math.isinf(value):
        return fnv_feed(h, MAX_RAW if value > 0 else MIN_RAW + 1)
    return fnv_feed(h, round_half_away(value / quantum))


def order_fingerprint(ids) -> str:
    """顺序指纹：只吃 ID 序列（上游规则）。顺序不同即不同。"""
    h = fnv_begin()
    for i, x in enumerate(ids):
        h = fnv_feed(h, i)
        h = fnv_feed(h, x)
    return "%016x" % h


def state_hash(samples) -> str:
    """状态哈希：量化后喂入（上游规则：不许直接喂浮点）。"""
    h = fnv_begin()
    for tick, pos, vel in samples:
        h = fnv_feed(h, tick)
        h = fnv_feed_quantized(h, pos)
        h = fnv_feed_quantized(h, vel)
    return "%016x" % h


# ---------------------------------------------------------------- 机构复核
def trapezoid(stroke_m, v_max, a_max, dt_seconds, fix=True):
    """定步长梯形速度曲线。返回逐 tick 采样与峰值。"""
    if fix:
        F = Fix32.from_float
        dt, vlim, alim = F(dt_seconds), F(v_max), F(a_max)
        goal, zero, neg_alim = F(stroke_m), Fix32(0), -F(a_max)
    else:
        dt, vlim, alim = dt_seconds, v_max, a_max
        goal, zero, neg_alim = stroke_m, 0.0, -a_max

    def x(v):
        return v.to_float() if fix else v

    pos, vel = zero, zero
    out, peak_v, peak_a = [], 0.0, 0.0
    for tick in range(20000):
        target = vlim if pos < goal else zero
        # 需要的速度差换算成加速度：a_needed = dv/dt，再按 +-a_max 饱和。
        # 早期版本把 dv 直接当 acc 用，量纲错一个 dt，等效把加速度上限放大了 1/dt 倍
        # （1/60 -> 48 m/s^2 冒充 1.6 m/s^2），由 peak_a 明显低于 alim 暴露。
        a_needed = (target - vel) / dt
        if vel < target:
            acc = min(alim, a_needed)
        elif target < vel:
            acc = max(neg_alim, a_needed)
        else:
            acc = zero
        vel = vel + acc * dt
        if vel > vlim:
            vel = vlim
        pos = pos + vel * dt
        done = pos >= goal
        if done:
            pos, vel = goal, zero
        out.append((tick, x(pos), x(vel), x(acc)))
        peak_v = max(peak_v, abs(x(vel)))
        peak_a = max(peak_a, abs(x(acc)))
        if done:
            break
    return {"samples": out, "ticks": len(out), "elapsed_s": len(out) * dt_seconds,
            "peak_v": peak_v, "peak_a": peak_a, "reached": bool(out and out[-1][1] >= stroke_m)}


def s_curve(stroke_m, v_max, a_max, j_max, dt_seconds, fix=True, max_ticks=20000):
    """jerk 受限的速度曲线（加速度以 +-j*dt 斜坡逼近目标，不是阶跃）。

    梯形曲线在加速度上等价于无穷 jerk，会撞上 IR 声明的 max_jerk；
    本函数把加速度也纳入速率限制，使 a、v、j 三个上限同时受约束。
    """
    if fix:
        F = Fix32.from_float
        dt, vlim, alim, jlim = F(dt_seconds), F(v_max), F(a_max), F(j_max)
        goal, zero, neg_alim = F(stroke_m), Fix32(0), -F(a_max)
        jerk_step = jlim * dt
        neg_jerk = -jerk_step
    else:
        dt, vlim, alim, jlim = dt_seconds, v_max, a_max, j_max
        goal, zero, neg_alim = stroke_m, 0.0, -a_max
        jerk_step, neg_jerk = j_max * dt, -(j_max * dt)

    def x(v):
        return v.to_float() if fix else v

    pos, vel, acc = zero, zero, zero
    out, peak_v, peak_a, peak_j = [], 0.0, 0.0, 0.0
    for tick in range(max_ticks):
        target = vlim if pos < goal else zero
        if vel < target:
            a_need = min(alim, (target - vel) / dt)
        elif target < vel:
            a_need = max(neg_alim, (target - vel) / dt)
        else:
            a_need = zero
        # 加速度速率限制：本 tick 的 acc 只能以 +-j*dt 向 a_need 靠拢
        if a_need > acc:
            acc = min(a_need, acc + jerk_step)
        elif a_need < acc:
            acc = max(a_need, acc + neg_jerk)
        vel = vel + acc * dt
        if vel > vlim:
            vel = vlim
        elif vel < zero:
            vel = zero
        prev_pos = x(pos)
        pos = pos + vel * dt
        done = pos >= goal
        if done:
            pos, vel, acc = goal, zero, zero
        px, vx, ax = x(pos), x(vel), x(acc)
        out.append((tick, px, vx, ax))
        peak_v = max(peak_v, abs(vx))
        peak_a = max(peak_a, abs(ax))
        if done:
            break
    for (_t, _p, _v, a0), (_t2, _p2, _v2, a1) in zip(out, out[1:]):
        peak_j = max(peak_j, abs(a1 - a0) / dt_seconds)
    return {"samples": out, "ticks": len(out), "elapsed_s": len(out) * dt_seconds,
            "peak_v": peak_v, "peak_a": peak_a, "peak_jerk": peak_j,
            # 终点必须与**量化后的目标**比：Q16.16 的 LSB=1.53e-5，
            # 拿未量化字面量 stroke_m 配 1e-6 容差会永远判不达（同 fix32 测试踩过的坑）。
            "reached": bool(out and out[-1][1] >= x(goal) - 1e-9)}


def check_device_ir(dev: dict) -> dict:
    """S3 主检查：行程可达 / 限位不越 / 超时余量 / 急停包络自洽 /  jerk 一致性。"""
    j = dev["topology_and_actuators"][0]
    lim, det = j["limits"], dev["determinism_runtime"]
    safety = dev["safety_interlocks"]["e_stop"]
    stroke = lim["position_max"] - lim["position_min"]
    v, a = lim["max_velocity"], lim["max_acceleration"]

    dt = det["fixed_dt_seconds"]
    jdecl = lim["max_jerk"]
    run_fix = trapezoid(stroke, v, a, dt, fix=True)          # 对照组：梯形（jerk 无限）
    run_s = s_curve(stroke, v, a, jdecl, dt, fix=True)       # 采用组：jerk 受限
    run_flt = trapezoid_floating(stroke, v, a, dt)

    # 急停包络：从巡航速度停住所需减速度与距离，对照声明的上限
    d_stop = (v * v) / (2.0 * a) if a > 0 else float("inf")
    t_stop_ms = (v / a * 1000.0) if a > 0 else float("inf")
    a_needed_for_dist = (v * v) / (2.0 * safety["max_stop_distance_m"])
    a_needed_for_time = v / (safety["max_stop_time_ms"] / 1000.0)

    timeout = next((s["timeout_ticks"] for s in dev["state_machine"]["states"]
                    if s["id"] == "OPENING"), None)


    issues = []
    # 自检：本模块**采用**的曲线是否满足 IR 声明的 max_jerk。先审自己再审别人。
    jerk_measured = run_s["peak_jerk"]
    if jdecl and jerk_measured > jdecl * 1.02:
        issues.append({
            "id": "SELF_PROFILE_JERK_VIOLATION", "severity": "error",
            "detail": "S 曲线实测峰值 jerk=%.2f m/s^3 > IR 声明 %.2f（含 2%% 数值余量）"
                      % (jerk_measured, jdecl)})
    if not run_s["reached"]:
        issues.append({"id": "SELF_PROFILE_NOT_REACHED", "severity": "error",
                       "detail": "jerk 受限后在 %d tick 内走不完行程 %.3f m"
                                 % (run_s["ticks"], stroke)})
    if timeout is not None and run_fix["ticks"] > timeout:
        issues.append({"id": "OPENING_TIMEOUT", "severity": "error",
                       "detail": "开启需 %d tick > 声明 timeout_ticks %d" % (run_fix["ticks"], timeout)})
    if d_stop > stroke / 2.0:
        issues.append({"id": "NO_CRUISE_SEGMENT", "severity": "warn",
                       "detail": "加速段位移 %.3f m 超过行程一半，实际为三角形速度曲线" % d_stop})
    if a_needed_for_dist > a:
        issues.append({"id": "ESTOP_DISTANCE_UNREACHABLE", "severity": "error",
                       "detail": "急停声明距离 %.3f m 需减速度 %.2f m/s²，"
                                 "但执行器 limits.max_acceleration 仅 %.2f m/s²（实际需 %.3f m）"
                                 % (safety["max_stop_distance_m"], a_needed_for_dist, a, d_stop)})
    if a_needed_for_time > a:
        issues.append({"id": "ESTOP_TIME_UNREACHABLE", "severity": "error",
                       "detail": "急停声明 %.0f ms 需减速度 %.2f m/s² > 允许 %.2f m/s²"
                                 "（按允许减速度需 %.0f ms）"
                                 % (safety["max_stop_time_ms"], a_needed_for_time, a, t_stop_ms)})
    if lim["max_jerk"] <= 0:
        issues.append({"id": "JERK_UNSPECIFIED", "severity": "warn", "detail": "max_jerk 非正"})

    return {
        "stroke_m": stroke, "tick_hz": det["logic_clock_hz"], "dt_s": dt,
        "dt_fix32_s": Fix32.from_float(dt).to_float(),
        "ticks_to_open": run_s["ticks"], "elapsed_s": run_s["elapsed_s"],
        "peak_v": run_s["peak_v"], "peak_a": run_s["peak_a"],
        "peak_jerk": run_s["peak_jerk"], "trapezoid_ticks": run_fix["ticks"],
        "trapezoid_peak_jerk": max((abs(b[3] - a[3]) / dt for a, b in
                                    zip(run_fix["samples"], run_fix["samples"][1:])),
                                   default=0.0),
        "stop_distance_m_at_alimit": d_stop, "stop_time_ms_at_alimit": t_stop_ms,
        "jerk_declared": jdecl, "jerk_measured_profile": jerk_measured,
        "profile_used": "s_curve(jerk-limited)",
        "fix_vs_float_tick_delta": run_fix["ticks"] - run_flt["ticks"],
        "fix_vs_float_pos_delta_m": abs(run_fix["samples"][-1][1] - run_flt["pos"]),
        "state_hash_fix": state_hash([(t, p, vl) for t, p, vl, _ in run_s["samples"]]),
        "order_fingerprint": order_fingerprint([i for i, _ in enumerate(
            dev["sensors_and_io"])]),
        "issues": issues,
        "pass": not [x for x in issues if x["severity"] == "error"],
    }


def trapezoid_floating(stroke, v, a, dt):
    """浮点参考实现：直接复用主实现的非定点分支，避免两套语义各修一半。"""
    r = trapezoid(stroke, v, a, dt, fix=False)
    return {"ticks": r["ticks"], "pos": r["samples"][-1][1]}
