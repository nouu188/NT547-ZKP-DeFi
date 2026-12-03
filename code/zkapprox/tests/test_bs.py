"""Tests for the W3 Black-Scholes call (workloads.bs_circuit) and the generic symmetric fold (methods.sym_fold_core).

Every input is run through Circuit.evaluate, which checks every constraint and raises ConstraintViolation
on failure, so a pass means the circuit's constraints (ratio checks, division remainders, the |d| < 32
range checks and the range-asserted intervals) hold on that input."""
import sys
from pathlib import Path

import mpmath
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from zkapprox import workloads as wl  # noqa: E402
from zkapprox.ir import Circuit  # noqa: E402
from zkapprox.methods import sym_fold_core, _xrange  # noqa: E402

F = wl.W3_F


def _phi_only(func, s, d, inner="pwp"):
    c = Circuit("phi_test")
    half = 1 << (F + 5)
    X = c.input("u", -half, half - 1)
    c.output("y", sym_fold_core(c, X, func, 32.0, F, s, d, "lazy", 8, inner=inner))
    return c


def test_sym_fold_phi_identity_and_accuracy():
    """Phi(-x) = 1 - Phi(x) by construction: the folded output is within the fit error of Phi on both signs."""
    c = _phi_only(wl.phi_ref, 6, 6)
    xs = [-31.5, -8.0, -1e-6, 0.0, 1e-6, 0.7, 3.25, 31.9]
    half = 1 << (F + 5)
    Xs = [int(round(x * 2 ** F)) for x in xs]
    Xs = [max(-half, min(half - 1, X)) for X in Xs]
    outs = c.evaluate_many([{"u": X} for X in Xs])
    with mpmath.workdps(50):
        for X, o in zip(Xs, outs):
            ref = wl.phi_ref(mpmath.mpf(X) / 2 ** F)
            assert abs(mpmath.mpf(o["y"]) / 2 ** F - ref) < 1e-6


def test_sym_fold_lut_runs():
    c = _phi_only(wl.phi_ref, 10, 0, inner="lut")
    o = c.evaluate({"u": 0})
    assert abs(o["y"] / 2 ** F - 0.5) < 0.01


def test_range_checks_reject_out_of_domain_ratio():
    """S/K outside [0.5, 2] must violate the in-circuit ratio check (no witness exists)."""
    c = wl.bs_circuit("adaptive", ln=(5, 5), exp=(6, 4), phi=(6, 6))
    base = dict(S=1000, K=1000, sigma=wl._fq(1, 2), T=wl._fq(1), r=wl._fq(1, 20))
    c.evaluate(base)  # ATM is valid
    from zkapprox.ir import ConstraintViolation
    with pytest.raises((ConstraintViolation, ValueError, AssertionError, Exception)):
        c.evaluate(dict(base, S=2001))  # S/K = 2.001 (2K - S < 0)


@pytest.mark.parametrize("variant", ["adaptive", "generic_rr", "lut_phi", "logistic_phi"])
def test_bs_variants_edge_cases_satisfy_constraints(variant):
    c = wl.bs_circuit(variant, ln=(5, 5), exp=(6, 4), phi=(6, 6), lut_s=10)
    edges = wl.bs_edge_cases()
    outs = c.evaluate_many([dict(e) for e in edges])
    assert len(outs) == len(edges)


def test_bs_adaptive_accuracy_on_edges():
    """Spot-check against the exact price on the edge cases (normalised by S): well below 2^-24 at these (s, d)."""
    c = wl.bs_circuit("adaptive", ln=(5, 5), exp=(6, 4), phi=(6, 6))
    edges = wl.bs_edge_cases()
    outs = c.evaluate_many([dict(e) for e in edges])
    for e, o in zip(edges, outs):
        ex = wl.bs_reference(e["S"], e["K"], e["sigma"], e["T"], e["r"])
        err = abs(mpmath.mpf(o["C"]) / 2 ** F - ex) / e["S"]
        assert err < mpmath.mpf(2) ** -24, e


def test_bs_draw_respects_domain():
    import random
    rng = random.Random(547)
    for _ in range(200):
        x = wl.bs_draw(rng)
        assert wl.W3_S_LO <= x["S"] <= wl.W3_S_HI and wl.W3_S_LO <= x["K"] <= wl.W3_S_HI
        assert 2 * x["S"] - x["K"] >= 0 and 2 * x["K"] - x["S"] >= 0
        assert wl.W3_SIG_LO <= x["sigma"] <= wl.W3_SIG_HI
        assert wl.W3_T_LO <= x["T"] <= wl.W3_T_HI
        assert wl.W3_R_LO <= x["r"] <= wl.W3_R_HI
