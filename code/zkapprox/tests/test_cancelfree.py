"""Tests for the W1 cancel-free variants ('cancelfree' and 'cancelfree_safe', workloads.py).

Every edge trade is run through Circuit.evaluate, which checks every constraint and raises
ConstraintViolation on failure, so a pass means the circuit's constraints hold on that input."""
import sys
from pathlib import Path

import mpmath
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from zkapprox import defi_refs as dr  # noqa: E402
from zkapprox import workloads as wl  # noqa: E402

POOLS = {  # label: (wi, wo, Balancer weight_in, weight_out)
    "50/50": (1, 1, 5 * 10**17, 5 * 10**17),
    "80/20": (4, 1, 8 * 10**17, 2 * 10**17),
    "20/80 (w=0.25)": (1, 4, 2 * 10**17, 8 * 10**17),
}


def edge_trades():
    """Bi at both ends and the middle, Bo at both ends, Ai = 1, Ai = 0.3 Bi exactly, Ai = 0.3 Bi - 1."""
    out = []
    for Bi in (10**18, 5 * 10**26, 10**27):
        amax = dr.mul_down(Bi, dr._WM_MAX_IN_RATIO)
        for Ai in (1, 2, 10**6, Bi // 10**9, Bi // 1000, amax - 1, amax):
            for Bo in (10**18, 10**27):
                out.append((Bi, Bo, Ai))
    return out


EDGE = edge_trades()


@pytest.fixture(scope="module")
def circuits():
    cf, safe = {}, {}
    for label, (wi, wo, _rwi, _rwo) in POOLS.items():
        cfg = dict(L_cfg=wl.CF_L_CFG, H_cfg=wl.CF_H_CFG[label])
        cf[label] = wl.balancer_cancelfree(wi, wo, **cfg)
        safe[label] = wl.balancer_cancelfree(wi, wo, delta_num=wl.CF_DELTA_NUM, **cfg)
    return cf, safe


def _inputs(trades):
    return [{"Bi": Bi, "Bo": Bo, "Ai": Ai} for Bi, Bo, Ai in trades]


@pytest.mark.parametrize("label", list(POOLS))
def test_cancelfree_passes_constraint_checks_on_edges(circuits, label):
    cf, _ = circuits
    outs = cf[label].evaluate_many(_inputs(EDGE))  # raises ConstraintViolation on any violated constraint
    assert len(outs) == len(EDGE)
    assert all(o["Ao"] >= 0 for o in outs)


@pytest.mark.parametrize("label", list(POOLS))
def test_safe_passes_constraint_checks_and_never_overpays_on_edges(circuits, label):
    _, safe = circuits
    _wi, _wo, rwi, rwo = POOLS[label]
    outs = safe[label].evaluate_many(_inputs(EDGE))
    for (Bi, Bo, Ai), o in zip(EDGE, outs):
        exact = dr.calc_out_given_in_exact(Bi, rwi, Bo, rwo, Ai)
        assert o["Ao"] >= 0
        assert mpmath.mpf(o["Ao"]) <= exact, (Bi, Bo, Ai, o["Ao"])


@pytest.mark.parametrize("label", list(POOLS))
def test_cancelfree_big_outputs_are_accurate(circuits, label):
    cf, _ = circuits
    _wi, _wo, rwi, rwo = POOLS[label]
    with mpmath.workdps(80):
        big = [t for t in EDGE if dr.calc_out_given_in_exact(t[0], rwi, t[1], rwo, t[2]) >= 10**15]
        assert big, "edge set must contain outputs of at least 1e15 wei"
        outs = cf[label].evaluate_many(_inputs(big))
        for (Bi, Bo, Ai), o in zip(big, outs):
            exact = dr.calc_out_given_in_exact(Bi, rwi, Bo, rwo, Ai)
            rel = abs(mpmath.mpf(o["Ao"]) - exact) / exact
            # 1-wei integer floor is at most 1/Ao; the approximation error itself is about 2^-56
            assert rel <= 1e-15 + 1 / exact, (Bi, Bo, Ai)


def test_reference_functions_at_zero_and_small_arguments():
    with mpmath.workdps(60):
        assert wl.L_ref(0) == 1 and wl.H_ref(0) == 1
        assert abs(wl.L_ref(mpmath.mpf("1e-10")) - (1 + mpmath.mpf("1e-10") / 2)) < mpmath.mpf("1e-19")
        assert abs(wl.H_ref(mpmath.mpf("1e-10")) - (1 - mpmath.mpf("1e-10") / 2)) < mpmath.mpf("1e-19")


def test_delta_is_dyadic_and_below_one():
    assert wl.CF_DELTA_NUM is not None
    delta = wl.CF_DELTA_NUM / 2 ** wl.CF_DELTA_BITS
    assert 0 < delta < 1e-14
    assert delta >= 4 * 2.5e-16 * (1 - 1e-6)  # 4 x the measured maximum on the validation set


def test_power_of_two_denominator_is_required():
    with pytest.raises(ValueError):
        wl.balancer_cancelfree(1, 3, L_cfg=wl.CF_L_CFG, H_cfg=(3, 5))
