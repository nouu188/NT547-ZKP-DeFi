"""Tests for the mixed error metric (errors.py), the composable cores (methods.py) and the DeFi
workload builders (workloads.py)."""
import math
import random
import sys
from pathlib import Path

import mpmath
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from zkapprox import defi_refs as dr  # noqa: E402
from zkapprox import errors  # noqa: E402
from zkapprox import workloads as wl  # noqa: E402
from zkapprox.ir import Circuit, ConstraintViolation  # noqa: E402
from zkapprox.methods import (  # noqa: E402
    build_exp_rr,
    build_lut,
    build_pwp,
    div_core,
    div_pow2_core,
    exp_rr_core,
    ln_rr_core,
    lut_core,
    pwp_core,
    sqrt_core,
)
from zkapprox.optimize import evaluate_config, optimize  # noqa: E402

F = 32
EXP_DOM = (-16.0, 16.0)
LN_DOM = (2.0 ** -8, 2.0 ** 16)


# ---------------------------------------------------------------- mixed metric

def test_e_mix_absolute_below_one_relative_above():
    assert errors.e_mix(0.5, 0.25) == pytest.approx(0.25)  # |y| < 1: absolute error
    assert errors.e_mix(1.5, 1.0) == pytest.approx(0.5)    # |y| = 1: both coincide
    assert errors.e_mix(100.5, 100.0) == pytest.approx(0.005)  # |y| >= 1: relative error
    assert errors.e_mix(-2.2, -2.0) == pytest.approx(0.1)


def test_mix_err_bits_formula():
    assert errors.mix_err_bits_of(2.0 ** -20, 32) == pytest.approx(12.0)
    assert errors.mix_err_bits_of(1e-30, 32) == 0.0  # clamped at 0 (below one ulp)


def test_measure_reports_mix_and_mix_never_exceeds_abs():
    c = build_pwp("exp", EXP_DOM, F, s=6, d=4)
    res = errors.measure(c)
    assert res["max_mix_err"] <= res["max_abs_err"] + 1e-30
    assert res["mix_err_bits"] == pytest.approx(errors.mix_err_bits_of(res["max_mix_err"], F))
    # exp reaches 8.9e6: the mixed error is far below the absolute error there
    assert res["max_mix_err"] < res["max_abs_err"] / 1e3


def test_measure_abort_on_mix_metric():
    c = build_lut("exp", EXP_DOM, F, s=4)
    res = errors.measure(c, abort_above=2.0 ** -30, metric="mix")
    assert res["aborted"] is True


def test_optimizer_mix_target_is_met_and_frontier_is_monotone():
    eps = 2.0 ** -5  # (s <= 4, d <= 4) cannot reach 2^-12 mixed error on [-16, 16)
    best_mix, front_mix = optimize("exp", EXP_DOM, F, eps, "r1cs", families=["pwp"],
                                   s_range=range(0, 5), d_range=range(1, 5), modes=("lazy",))
    assert best_mix["max_mix_err"] <= eps
    assert best_mix["cost"] == min(e["cost"] for e in front_mix)
    mixes = [e["max_mix_err"] for e in front_mix]
    assert mixes == sorted(mixes, reverse=True)
    # the mixed metric never exceeds the absolute one at the same configuration
    assert best_mix["max_mix_err"] <= best_mix["max_abs_err"]


def test_evaluate_config_fields():
    cfg = dict(func="ln", dom=list(LN_DOM), f=F, family="pwp", method="pwp", s=4, d=3, mode="lazy")
    e = evaluate_config(cfg)
    for k in ("max_mix_err", "mix_err_bits", "max_abs_err", "r1cs", "n_trunc", "n_mul", "n_hints"):
        assert k in e


# ---------------------------------------------------------------- division cores

def _div_circuit(N_hi, D_lo, D_hi, f):
    c = Circuit("div")
    N = c.input("N", 0, N_hi)
    D = c.input("D", D_lo, D_hi)
    c.output("q", div_core(c, N, D, f))
    return c


def test_div_core_single_hint_matches_floor():
    c = _div_circuit(2 ** 40, 1, 2 ** 40, 20)  # N * 2^20 < 2^126: single hint
    rng = random.Random(3)
    for _ in range(300):
        n = rng.randrange(0, 2 ** 40)
        d = rng.randrange(1, 2 ** 40)
        assert c.evaluate({"N": n, "D": d})["q"] == (n << 20) // d


def test_div_core_chunked_matches_floor_and_checks_remainder():
    c = _div_circuit(2 ** 90, 10 ** 18, 2 ** 91, 64)  # N * 2^64 > 2^126: long division
    rng = random.Random(4)
    for _ in range(200):
        n = rng.randrange(0, 2 ** 90)
        d = rng.randrange(10 ** 18, 2 ** 91)
        q = c.evaluate({"N": n, "D": d})["q"]
        assert q == (n << 64) // d
        r = (n << 64) - q * d
        assert 0 <= r < d


def test_div_core_rejects_nonpositive_divisor_range():
    c = Circuit("bad")
    N = c.input("N", 0, 100)
    D = c.input("D", 0, 100)  # divisor may be zero: the builder must refuse it
    with pytest.raises(ValueError):
        div_core(c, N, D, 0)


def test_div_pow2_core():
    c = Circuit("p2")
    D = c.input("D", 2 ** 31, 2 ** 96)
    c.output("q", div_pow2_core(c, D, 192))
    rng = random.Random(5)
    for _ in range(100):
        d = rng.randrange(2 ** 31, 2 ** 96)
        assert c.evaluate({"D": d})["q"] == 2 ** 192 // d


# ---------------------------------------------------------------- composable cores at mixed scales

def test_exp_rr_core_different_scales_and_ceil_rounding():
    fin, fout = 40, 24
    c = Circuit("exp_mixed")
    x = c.input("x", round(-4 * 2 ** fin), round(4 * 2 ** fin) - 1)
    c.output("y", exp_rr_core(c, x, fin, fout, inner="pwp", s=4, d=6, round_up=True))
    rng = random.Random(6)
    ins = [rng.randrange(round(-4 * 2 ** fin), round(4 * 2 ** fin)) for _ in range(200)]
    outs = c.evaluate_many([{"x": X} for X in ins])
    with mpmath.workdps(60):
        for X, o in zip(ins, outs):
            exact = mpmath.exp(mpmath.mpf(X) / 2 ** fin) * 2 ** fout
            # round-up output: within one integer of the (approximate) value, relative error bounded
            assert abs(o["y"] - exact) <= 1 + exact * 2 ** -12


def test_exp_rr_core_return_guard_is_finer_than_output():
    c = Circuit("guard")
    x = c.input("x", -50 * 2 ** 40, 50 * 2 ** 40)
    y, g = exp_rr_core(c, x, 40, 24, inner="pwp", s=4, d=8, return_guard=True, guard_bits=40)
    c.output("y", y)
    c.output("g", g)
    o = c.evaluate({"x": round(0.7 * 2 ** 40)})
    with mpmath.workdps(60):
        exact = mpmath.exp(mpmath.mpf(round(0.7 * 2 ** 40)) / 2 ** 40) * 2 ** 64
        # guard at scale 64 (=24 + 40); the inner polynomial is at scale 32, so ~2^32 units of error
        assert abs(mpmath.mpf(o["g"]) - exact) < 2 ** 36


def test_ln_rr_core_f_out_differs_from_f_in():
    c = Circuit("ln_mixed")
    x = c.input("x", round(0.5 * 2 ** 40), 2 ** 41 - 1)
    c.output("y", ln_rr_core(c, x, 40, 28, inner="pwp", s=4, d=6))
    rng = random.Random(7)
    ins = [rng.randrange(round(0.5 * 2 ** 40), 2 ** 41) for _ in range(200)]
    outs = c.evaluate_many([{"x": X} for X in ins])
    with mpmath.workdps(60):
        worst = max(abs(mpmath.mpf(o["y"]) / 2 ** 28 - mpmath.log(mpmath.mpf(X) / 2 ** 40))
                    for X, o in zip(ins, outs))
    assert worst < 2 ** -17


def test_sqrt_core_hint_mixed_scales_is_exact_floor():
    c = Circuit("sqrt_mixed")
    x = c.input("x", 0, 2 ** 48 - 1)
    c.output("y", sqrt_core(c, x, 32, 40, method="hint"))
    rng = random.Random(8)
    ins = [rng.randrange(0, 2 ** 48) for _ in range(300)]
    outs = c.evaluate_many([{"x": X} for X in ins])
    for X, o in zip(ins, outs):
        assert o["y"] == math.isqrt(X * 2 ** (2 * 40 - 32))  # floor(sqrt(x) 2^40) with x = X / 2^32


def test_cores_compose_in_one_circuit():
    """Two cores share one circuit: exp and lut on the same input node, outputs checked separately."""
    c = Circuit("compose")
    x = c.input("x", round(-16 * 2 ** F), round(16 * 2 ** F) - 1)
    e = exp_rr_core(c, x, F, F, inner="pwp", s=4, d=4)
    lo = lut_core(c, x, "exp", EXP_DOM, F, F, 8)
    p = pwp_core(c, x, "exp", EXP_DOM, F, F, 6, 4)
    c.output("e", e)
    c.output("lut", lo)
    c.output("p", p)
    o = c.evaluate({"x": round(0.5 * 2 ** F)})
    assert abs(o["p"] - o["e"]) < 2 ** 22
    assert c.stats()["n_hints"] >= 1  # exp_rr uses one floordiv hint for k


def test_sqrt_pwp_core_f_out():
    c = Circuit("sqrtpwp")
    x = c.input("x", round(2 ** 10 * 2 ** 24), round(2 ** 10 * 2 ** 24) + 2 ** 20)
    c.output("y", sqrt_core(c, x, 24, 24, method="pwp", dom=(0.0, 2.0 ** 16), s=8, d=8))
    o = c.evaluate({"x": round(2 ** 10 * 2 ** 24)})
    assert abs(o["y"] / 2 ** 24 - 2 ** 5) < 2 ** -8


# ---------------------------------------------------------------- workloads

def test_balancer_inputs_and_constraint_enforced():
    c = wl.balancer_out_given_in("lut", 1, 1, lut_s=12)
    assert set(c.inputs) == {"Bi", "Bo", "Ai"}
    assert "Ai" in c.meta["inputs"] and c.meta["inputs"]["Ai"]
    ok = c.evaluate({"Bi": 10 ** 20, "Bo": 5 * 10 ** 19, "Ai": 3 * 10 ** 19})  # Ai = 0.3 Bi exactly
    assert ok["Ao"] > 0
    with pytest.raises(ConstraintViolation):  # Ai > 0.3 Bi violates MAX_IN_RATIO
        c.evaluate({"Bi": 10 ** 20, "Bo": 5 * 10 ** 19, "Ai": 3 * 10 ** 19 + 1})


def test_balancer_adaptive_matches_port_within_tolerance():
    c = wl.balancer_out_given_in("adaptive", 1, 1, ln_s=5, ln_d=8, exp_s=5, exp_d=8)
    rng = random.Random(9)
    trades = []
    for _ in range(40):
        Bi = rng.randint(10 ** 18, 10 ** 27)
        Bo = rng.randint(10 ** 18, 10 ** 27)
        Ai = rng.randint(1, dr.mul_down(Bi, dr._WM_MAX_IN_RATIO))
        trades.append((Bi, Bo, Ai))
    outs = c.evaluate_many([{"Bi": b, "Bo": o, "Ai": a} for b, o, a in trades])
    for (Bi, Bo, Ai), out in zip(trades, outs):
        exact = dr.calc_out_given_in_exact(Bi, 5 * 10 ** 17, Bo, 5 * 10 ** 17, Ai)
        assert abs(mpmath.mpf(out["Ao"]) - exact) <= 2 ** -30 * Bo + 2  # ~2^-30 of Bo absolute


def test_uniswap_port_matches_tickmath_for_small_ticks():
    c = wl.uniswap_port()
    ticks = list(range(-40, 41)) + [-999, 999, 1000]
    outs = c.evaluate_many([{"tick": t} for t in ticks])
    for t, o in zip(ticks, outs):
        ref = dr.get_sqrt_ratio_at_tick(t)
        assert abs(o["y"] - ref) <= max(2, ref >> 60)  # Q96 products: error ~2^-60 relative here


def test_uniswap_ours_guard_relative_error_is_small():
    c = wl.uniswap_ours(8, 8)  # the cheapest configuration that meets 2^-90 (results/workload_w2_search.csv)
    ticks = [-887272, -500000, -1, 0, 1, 500000, 887272]
    outs = c.evaluate_many([{"tick": t} for t in ticks])
    with mpmath.workdps(80):
        for t, o in zip(ticks, outs):
            ex = dr.sqrt_price_x96_exact(t)
            rel = abs(mpmath.mpf(o["guard"]) / 2 ** wl.UNI_GUARD_BITS - ex) / ex
            assert rel < 2 ** -85
            # integer output (ceil): within one unit of the exact value plus the 2^-85 relative budget
            assert abs(o["y"] - ex) <= 1 + ex * 2 ** -85
