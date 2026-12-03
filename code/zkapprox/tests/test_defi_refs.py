"""Tests for defi_refs: Uniswap v3 TickMath and Balancer v2 weighted-pool ports vs mpmath oracles."""

import os
import random
import sys

import mpmath
import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import defi_refs as d  # noqa: E402

mpmath.mp.dps = 80
ONE = 10**18


def rel(port, exact):
    return abs(mpmath.mpf(port) - exact) / exact


# ---------------------------------------------------------------------------
# Uniswap v3 TickMath
# ---------------------------------------------------------------------------


def test_tick_zero_is_q96_one():
    assert d.get_sqrt_ratio_at_tick(0) == 79228162514264337593543950336


def test_min_and_max_tick_constants_match_source():
    assert d.MIN_TICK == -887272
    assert d.MAX_TICK == 887272
    assert d.get_sqrt_ratio_at_tick(d.MIN_TICK) == d.MIN_SQRT_RATIO == 4295128739
    assert d.get_sqrt_ratio_at_tick(d.MAX_TICK) == d.MAX_SQRT_RATIO == (
        1461446703485210103287273052203988822378723970342
    )


def test_tick_above_max_reverts():
    with pytest.raises(ValueError):
        d.get_sqrt_ratio_at_tick(d.MAX_TICK + 1)
    with pytest.raises(ValueError):
        d.get_sqrt_ratio_at_tick(-d.MAX_TICK - 1)


def test_tick_at_sqrt_ratio_round_trip():
    rng = random.Random(1)
    for _ in range(2000):
        t = rng.randint(d.MIN_TICK, d.MAX_TICK - 1)
        assert d.get_tick_at_sqrt_ratio(d.get_sqrt_ratio_at_tick(t)) == t


def test_tick_at_sqrt_ratio_bounds_revert():
    with pytest.raises(ValueError):
        d.get_tick_at_sqrt_ratio(d.MIN_SQRT_RATIO - 1)
    with pytest.raises(ValueError):
        d.get_tick_at_sqrt_ratio(d.MAX_SQRT_RATIO)


def test_tick_max_relative_error_evenly_spaced_20001():
    # Measured value is recorded in the results file; the bound is the one-unit rounding limit
    # at the smallest sqrt price, 1 / MIN_SQRT_RATIO ~ 2.33e-10, with a small margin.
    rep = d.tick_error_report()
    assert rep["n_ticks_evenly"] == 20001
    assert rep["max_rel_err_evenly"] < mpmath.mpf("2.4e-10")


def test_tick_max_relative_error_small_ticks():
    rep = d.tick_error_report()
    assert rep["n_ticks_small"] == 1999
    assert rep["max_rel_err_small"] < mpmath.mpf("1e-27")


# ---------------------------------------------------------------------------
# Balancer v2 LogExpMath / FixedPoint / WeightedMath
# ---------------------------------------------------------------------------


def test_pow_half_is_sqrt():
    got = d.pow_(2 * ONE, ONE // 2)
    exact = mpmath.sqrt(2) * ONE
    assert rel(got, exact) < mpmath.mpf("1e-14")


def test_pow_integer_exponent_close_to_exact():
    got = d.pow_(3 * ONE // 2, 2 * ONE)  # 1.5^2 = 2.25
    assert rel(got, mpmath.mpf("2.25") * ONE) < mpmath.mpf("1e-14")


def test_exp_and_ln_close_to_exact():
    assert rel(d.exp(ONE), mpmath.e * ONE) < mpmath.mpf("1e-15")
    assert rel(d.exp(-ONE), mpmath.exp(-1) * ONE) < mpmath.mpf("1e-15")
    assert rel(d.ln(2 * ONE), mpmath.log(2) * ONE) < mpmath.mpf("1e-15")
    # ln below 1 exercises the negative (truncating) signed division path
    assert rel(d.ln(ONE // 2), mpmath.log(mpmath.mpf(1) / 2) * ONE) < mpmath.mpf("1e-15")


def test_ln36_branch_near_one():
    x = ONE + 5 * 10**16  # 1.05, inside (0.9, 1.1)
    assert rel(d.ln(x), mpmath.log(mpmath.mpf(x) / ONE) * ONE) < mpmath.mpf("1e-15")


def test_signed_division_truncates_toward_zero():
    assert d._sdiv(-7, 2) == -3
    assert d._smod(-7, 2) == -1
    assert d._sdiv(7, -2) == -3
    assert d._sdiv(-7, -2) == 3


def test_fixed_point_rounding_directions():
    assert d.mul_down(ONE, ONE) == ONE
    assert d.mul_down(3, ONE // 2) == 1  # floor(1.5 wei)
    assert d.mul_up(3, ONE // 2) == 2  # ceil(1.5 wei)
    assert d.mul_up(0, ONE) == 0
    assert d.div_down(ONE, 3 * ONE) == 333333333333333333
    assert d.div_up(ONE, 3 * ONE) == 333333333333333334
    assert d.complement(ONE // 4) == 3 * ONE // 4
    assert d.complement(2 * ONE) == 0


def test_pow_down_le_exact_le_pow_up():
    x, y = 7 * ONE // 10, 3 * ONE // 10
    exact = mpmath.power(mpmath.mpf(x) / ONE, mpmath.mpf(y) / ONE) * ONE
    assert mpmath.mpf(d.pow_down(x, y)) <= exact <= mpmath.mpf(d.pow_up(x, y))


def test_out_given_in_50_50_several_trades():
    Bi, Bo, wi, wo = 1000 * ONE, 2000 * ONE, ONE // 2, ONE // 2
    for Ai in (ONE, 10 * ONE, 100 * ONE, 300 * ONE):
        port = d.calc_out_given_in(Bi, wi, Bo, wo, Ai)
        exact = d.calc_out_given_in_exact(Bi, wi, Bo, wo, Ai)
        assert rel(port, exact) < mpmath.mpf("1e-13"), Ai


def test_out_given_in_80_20_several_trades():
    Bi, Bo, wi, wo = 1000 * ONE, 500 * ONE, 8 * ONE // 10, 2 * ONE // 10
    for Ai in (ONE, 10 * ONE, 100 * ONE, 300 * ONE):
        port = d.calc_out_given_in(Bi, wi, Bo, wo, Ai)
        exact = d.calc_out_given_in_exact(Bi, wi, Bo, wo, Ai)
        assert rel(port, exact) < mpmath.mpf("1e-13"), Ai


def test_out_given_in_50_50_known_value():
    # Constant-product pool: Bo * Ai / (Bi + Ai) = 2000 * 100 / 1100 = 181.818...
    got = d.calc_out_given_in(1000 * ONE, ONE // 2, 2000 * ONE, ONE // 2, 100 * ONE)
    assert rel(got, mpmath.mpf(2000 * 100) / 1100 * ONE) < mpmath.mpf("1e-13")


def test_max_in_ratio_enforced():
    Bi, Bo = 1000 * ONE, 1000 * ONE
    with pytest.raises(ValueError):
        d.calc_out_given_in(Bi, ONE // 2, Bo, ONE // 2, 301 * ONE)
    # exactly 0.3 * Bi is allowed
    d.calc_out_given_in(Bi, ONE // 2, Bo, ONE // 2, 300 * ONE)


def test_random_trades_max_relative_error():
    report = d.balancer_error_report(n_trades=2000)
    for label in ("50/50", "80/20"):
        r = report[label]
        assert r["n_trades"] == 2000
        # Measured max was ~7.4e-15; powUp pads by 1e-14 relative, so 1e-13 leaves headroom.
        assert r["max_rel_err_all"] < mpmath.mpf("1e-13"), label
