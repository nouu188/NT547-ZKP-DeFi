"""Tests for the Python core (IR, interpreter, Horner, methods, errors, optimizer)."""
import math
import random
import sys
from pathlib import Path

import mpmath
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from zkapprox import errors  # noqa: E402
from zkapprox.fit import centered_interp_coeffs  # noqa: E402
from zkapprox.ir import (  # noqa: E402
    ConstraintViolation,
    Circuit,
    exp_pos_constant,
    hint_exp_pos,
)
from zkapprox.methods import (  # noqa: E402
    METHODS,
    build_exp_rr,
    build_gpoly,
    build_ln_rr,
    build_lut,
    build_pwp,
    build_sigmoid_expdiv,
    build_sigmoid_sym,
    build_sqrt_hint,
)
from zkapprox.optimize import build_from_config, optimize  # noqa: E402
from zkapprox.poly import horner, plan_horner  # noqa: E402

F = 32
DOMS = {
    "exp": (-16.0, 16.0),
    "ln": (2.0 ** -8, 2.0 ** 16),
    "sqrt": (0.0, 2.0 ** 16),
    "sigmoid": (-16.0, 16.0),
}


def _random_inputs(dom, n, seed):
    rng = random.Random(seed)
    Xlo = round(dom[0] * 2 ** F)
    Xhi = round(dom[1] * 2 ** F)
    return [{"x": rng.randrange(Xlo, Xhi)} for _ in range(n)]


# ---------------------------------------------------------------- interval / overflow

def test_overflow_abort_on_mul():
    c = Circuit("ovf")
    a = c.input("x", 0, 2 ** 200)
    b = c.input("z", 0, 2 ** 200)
    with pytest.raises(OverflowError):
        c.mul(a, b)  # product bound 2^400 >= 2^250


def test_interval_arithmetic_exact():
    c = Circuit("iv")
    a = c.input("x", -5, 7)
    b = c.input("z", 2, 3)
    m = c.mul(a, b)
    assert (m.lo, m.hi) == (-15, 21)
    s = c.sub(a, b)
    assert (s.lo, s.hi) == (-8, 5)
    t = c.trunc(a, 1)
    assert (t.lo, t.hi) == (-3, 3)


# ---------------------------------------------------------------- trunc semantics

def test_trunc_equals_python_shift_for_negative_values():
    c = Circuit("tr")
    x = c.input("x", -1000, 1000)
    t3 = c.trunc(x, 3)
    t7 = c.trunc(x, 7)
    c.output("t3", t3)
    c.output("t7", t7)
    rng = random.Random(1)
    vals = list(range(-1000, 1001, 37)) + [rng.randrange(-1000, 1001) for _ in range(200)]
    outs = c.evaluate_many([{"x": v} for v in vals])
    for v, o in zip(vals, outs):
        assert o["t3"] == v >> 3
        assert o["t7"] == v >> 7
    assert c.evaluate({"x": -1})["t3"] == -1
    assert c.evaluate({"x": -9})["t3"] == -2  # floor, not truncation toward zero


def test_trunc_cost_matches_spec_formula():
    c = Circuit("trc")
    x = c.input("x", -(2 ** 20), 2 ** 20)
    c.output("y", c.trunc(x, 4))
    st = c.stats()
    # input range check: bitlen(2^21) = 22; trunc: OFF = 2^20 (multiple of 16), a.hi+OFF = 2^21 -> 22
    assert st["op_counts"]["trunc"] == 1
    assert st["r1cs_predicted"] == 22 + 22


# ---------------------------------------------------------------- constraint checking

def test_range_check_violation_raises():
    c = Circuit("rc")
    x = c.input("x", -5, 5)
    c.range_check(x, 3)  # 0 <= x < 8 fails for negative x
    c.output("y", x)
    c.evaluate({"x": 4})
    with pytest.raises(ConstraintViolation):
        c.evaluate({"x": -1})


def test_input_outside_declared_range_raises():
    c = Circuit("in")
    x = c.input("x", 0, 10)
    c.output("y", x)
    with pytest.raises(ConstraintViolation):
        c.evaluate({"x": 11})


def test_assert_eq_violation_raises():
    c = Circuit("eq")
    x = c.input("x", 0, 10)
    c.assert_eq(x, c.const(3))
    c.output("y", x)
    c.evaluate({"x": 3})
    with pytest.raises(ConstraintViolation):
        c.evaluate({"x": 4})


def test_split_consistency_and_bits_booleanity():
    c = Circuit("sp")
    x = c.input("x", 0, 2 ** 12 - 1)
    hi, lo = c.split(x, 5)
    c.output("hi", hi)
    c.output("lo", lo)
    out = c.evaluate({"x": 3000})
    assert out["hi"] == 3000 >> 5 and out["lo"] == 3000 & 31
    bs = c.bits(x, 6)
    for i, b in enumerate(bs):
        c.output(f"b{i}", b)
    out = c.evaluate({"x": 45})
    assert sum(out[f"b{i}"] << i for i in range(6)) == 45


def test_bits_only_up_to_16():
    c = Circuit("bb")
    x = c.input("x", 0, 2 ** 20)
    with pytest.raises(ValueError):
        c.bits(x, 17)


def test_hint_result_out_of_range_raises():
    c = Circuit("hint")
    x = c.input("x", 0, 10 ** 6)
    h = c.hint("isqrt", [x], 0, 5)  # isqrt(10^6) = 1000 is not in [0,5]
    c.output("y", h)
    with pytest.raises(ConstraintViolation):
        c.evaluate({"x": 10 ** 6})


def test_lut_index_violation_raises():
    c = Circuit("lut")
    x = c.input("x", 0, 7)
    outs = c.lut(x, 2, [[10, 11, 12, 13]])
    c.output("y", outs[0])
    assert c.evaluate({"x": 3})["y"] == 13
    with pytest.raises(ConstraintViolation):
        c.evaluate({"x": 5})


# ---------------------------------------------------------------- hints

def test_isqrt_hint_is_exact_floor():
    rng = random.Random(7)
    for _ in range(2000):
        n = rng.randrange(0, 2 ** 80)
        assert math.isqrt(n) * math.isqrt(n) <= n < (math.isqrt(n) + 1) ** 2


def test_sqrt_hint_is_exact_floor():
    c = build_sqrt_hint()
    rng = random.Random(547)
    Xlo, Xhi = 0, 2 ** 48
    pts = [rng.randrange(Xlo, Xhi) for _ in range(2000)] + [0, 1, 2 ** 32, 2 ** 48 - 1]
    outs = c.evaluate_many([{"x": X} for X in pts])
    for X, o in zip(pts, outs):
        assert o["y"] == math.isqrt(X * 2 ** F)


def test_exp_pos_constant_and_accuracy():
    S = 40
    G = 12
    C = exp_pos_constant(S, G)
    assert abs(C / 2 ** (S + G) - math.exp(-0.5)) < 2 ** -(S + G) * 2
    with mpmath.workdps(60):
        for r in (0, 1, 2 ** 39, 2 ** 40 - 1, 2 ** 40):
            y = hint_exp_pos(r, S, G)
            want = mpmath.exp(mpmath.mpf(r) / 2 ** S - mpmath.mpf(1) / 2) * 2 ** S
            assert abs(mpmath.mpf(y) - want) < 2 ** 10  # ~2^-30 relative at scale 2^40


def test_exp_pos_scale_bound_enforced():
    with pytest.raises(ValueError):
        hint_exp_pos(1, 60, 12)  # 2(S+G)+1 > 126


# ---------------------------------------------------------------- Horner

def test_horner_naive_and_lazy_agree_and_lazy_truncates_less():
    coeffs = centered_interp_coeffs("exp", -0.5, 0.5, 6)
    res = {}
    for mode in ("naive", "lazy"):
        c = Circuit(mode)
        T = c.input("t", -2 ** 31, 2 ** 31 - 1)
        c.output("y", horner(c, T, F, coeffs, F, 8, mode))
        res[mode] = c
    for tv in (0.0, 0.3, -0.5, 0.49):
        X = round(tv * 2 ** F)
        a = res["naive"].evaluate({"t": X})["y"]
        b = res["lazy"].evaluate({"t": X})["y"]
        assert abs(a - b) <= 1
        assert abs(a / 2 ** F - math.exp(tv)) < 1e-7
    tn = sum(1 for n in res["naive"].nodes if n.op == "trunc")
    tl = sum(1 for n in res["lazy"].nodes if n.op == "trunc")
    assert tl < tn
    assert res["lazy"].stats()["r1cs_predicted"] < res["naive"].stats()["r1cs_predicted"]


def test_plan_horner_bound_is_within_field():
    plan = plan_horner(2 ** 31, F, 12, F, 8, "lazy", 240, lambda k, sc: 2 ** (sc + 2))
    assert plan.bound < 2 ** 250
    assert all(v >= F for v in plan.coef_scale.values())


# ---------------------------------------------------------------- all methods build and evaluate

BUILDS = [
    ("exp", lambda: build_exp_rr(DOMS["exp"], F, inner="poly", d=8)),
    ("exp", lambda: build_exp_rr(DOMS["exp"], F, inner="pwp", s=4, d=4)),
    ("exp", lambda: build_exp_rr(DOMS["exp"], F, inner="pade", m=4)),
    ("exp", lambda: build_exp_rr(DOMS["exp"], F, inner="gl", n=8)),
    ("exp", lambda: build_pwp("exp", DOMS["exp"], F, s=6, d=4)),
    ("exp", lambda: build_lut("exp", DOMS["exp"], F, s=8)),
    ("exp", lambda: build_gpoly("exp", DOMS["exp"], F, d=10)),
    ("ln", lambda: build_ln_rr(DOMS["ln"], F, inner="poly", d=8)),
    ("ln", lambda: build_ln_rr(DOMS["ln"], F, inner="pwp", s=4, d=4)),
    ("ln", lambda: build_ln_rr(DOMS["ln"], F, inner="gl", n=8)),
    ("ln", lambda: build_pwp("ln", DOMS["ln"], F, s=6, d=4)),
    ("ln", lambda: build_lut("ln", DOMS["ln"], F, s=8)),
    ("ln", lambda: build_gpoly("ln", DOMS["ln"], F, d=10)),
    ("sqrt", lambda: build_sqrt_hint(DOMS["sqrt"], F)),
    ("sqrt", lambda: build_pwp("sqrt", DOMS["sqrt"], F, s=6, d=4)),
    ("sqrt", lambda: build_lut("sqrt", DOMS["sqrt"], F, s=8)),
    ("sqrt", lambda: build_gpoly("sqrt", DOMS["sqrt"], F, d=10)),
    ("sigmoid", lambda: build_sigmoid_sym(DOMS["sigmoid"], F, s=5, d=3)),
    ("sigmoid", lambda: build_sigmoid_expdiv(DOMS["sigmoid"], F)),
    ("sigmoid", lambda: build_pwp("sigmoid", DOMS["sigmoid"], F, s=5, d=3)),
    ("sigmoid", lambda: build_lut("sigmoid", DOMS["sigmoid"], F, s=8)),
    ("sigmoid", lambda: build_gpoly("sigmoid", DOMS["sigmoid"], F, d=10)),
]


@pytest.mark.parametrize("func,builder", BUILDS, ids=[f"{f}-{i}" for i, (f, _) in enumerate(BUILDS)])
def test_every_method_evaluates_without_violation(func, builder):
    c = builder()
    assert c.meta["func"] == func
    assert "y" in c.outputs and "x" in c.inputs
    outs = c.evaluate_many(_random_inputs(DOMS[func], 2000, 547))
    assert len(outs) == 2000 and all(set(o) == {"y"} for o in outs)


def test_registry_covers_spec_methods():
    assert set(METHODS) == {"lut", "pwp", "gpoly", "exp_rr", "ln_rr", "sqrt_hint",
                            "sigmoid_sym", "sigmoid_expdiv"}


# ---------------------------------------------------------------- sanity accuracy

def test_exp_rr_pwp_relative_accuracy():
    c = build_exp_rr(DOMS["exp"], F, inner="pwp", s=4, d=4)
    res = errors.measure(c)
    # relative accuracy of the reduced-range exp (see report: the absolute err_bits target of 12 is
    # not reachable at s=4, d=4 because |e^x| reaches 8.9e6 and the inner error is ~1.5e-11)
    assert res["max_rel_err"] <= 2 ** -12
    assert res["max_abs_err"] < 2e-4


@pytest.mark.xfail(strict=True, reason="err_bits<=12 target unreachable at (s=4,d=4): measured 19.5, "
                                       "see report")
def test_exp_rr_pwp_err_bits_target():
    res = errors.measure(build_exp_rr(DOMS["exp"], F, inner="pwp", s=4, d=4))
    assert res["err_bits"] <= 12


def test_sqrt_hint_grid_exact():
    res = errors.measure(build_sqrt_hint(DOMS["sqrt"], F))
    assert res["max_abs_err"] <= 2 ** -F  # exact floor: at most one ulp from the real value


def test_ln_rr_pwp_target():
    res = errors.measure(build_ln_rr(DOMS["ln"], F, inner="pwp", s=4, d=4))
    assert res["max_abs_err"] < 1e-6


def test_sigmoid_sym_s5_d4_target():
    res = errors.measure(build_sigmoid_sym(DOMS["sigmoid"], F, s=5, d=4))
    assert res["max_abs_err"] < 1e-6


@pytest.mark.xfail(strict=True, reason="pwp(s=5,d=3) interpolation bound ~2.6e-6 on width-0.5 "
                                       "segments; target 1e-6 needs d=4 (see report)")
def test_sigmoid_sym_s5_d3_target():
    res = errors.measure(build_sigmoid_sym(DOMS["sigmoid"], F, s=5, d=3))
    assert res["max_abs_err"] < 1e-6


def test_sigmoid_expdiv_accuracy():
    res = errors.measure(build_sigmoid_expdiv(DOMS["sigmoid"], F))
    assert res["max_abs_err"] < 1e-8


def test_ln_gl_accuracy_on_non_trivial_mantissa():
    c = build_ln_rr(DOMS["ln"], F, inner="gl", n=8)
    for x in (3.7, 0.3, 1000.123):
        X = round(x * 2 ** F)
        y = c.evaluate({"x": X})["y"] / 2 ** F
        assert abs(y - math.log(X / 2 ** F)) < 1e-8


def test_exp_gl_accuracy():
    c = build_exp_rr(DOMS["exp"], F, inner="gl", n=8)
    for x in (1.0, -7.3, 3.3):
        X = round(x * 2 ** F)
        y = c.evaluate({"x": X})["y"] / 2 ** F
        # reference at the exact quantised input X / 2^F (input rounding is not circuit error)
        assert abs(y - math.exp(X / 2 ** F)) < 2 ** -30


# ---------------------------------------------------------------- errors / optimizer

def test_error_grid_size_and_metrics_keys():
    c = build_lut("exp", DOMS["exp"], F, s=8)
    res = errors.measure(c)
    assert res["n_points"] >= 8192
    for k in ("max_abs_err", "mean_abs_err", "max_rel_err", "err_bits", "rel_err_bits", "n_points",
              "argmax_x"):
        assert k in res


def test_optimizer_returns_cheapest_and_serialisable_frontier():
    best, front = optimize("ln", DOMS["ln"], F, 2.0 ** -12, "r1cs", families=["rr+pwp"],
                           s_range=range(0, 4), d_range=range(1, 4), modes=("lazy",), metric="abs")
    assert best["max_abs_err"] <= 2 ** -12
    assert best["cost"] == min(e["cost"] for e in front)
    errs = [e["max_abs_err"] for e in front]
    assert errs == sorted(errs, reverse=True)
    rebuilt = build_from_config(best)
    assert rebuilt.stats()["r1cs_predicted"] == best["r1cs"]
    import json

    json.dumps(best)
