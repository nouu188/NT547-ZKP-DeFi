"""E6 reproduction builders: the Sridhar et al. (USENIX Sec 2026) microbenchmark setting.

Functions (domain [-1, 1) for both):
    exp_neg(x)  = e^{-x}
    sigmoid(x)  = 1 / (1 + e^{-x})

Methods (all builders return a Circuit with input 'x' (or x_0..x_{B-1}) and output 'y' (or y_i), scale f):
    taylor(n)      Taylor polynomial of degree n at 0, constant coefficients (horner, lazy)
    pwl(s)         piecewise linear, 2^s uniform segments, d = 1 (methods.pwp_core)
    lut(s)         2^s-entry segment-midpoint table (methods.lut_core), f = 16 only in E6
    pade(m)        (m,m) Pade approximant on the full domain, quotient by floordiv hint + remainder checks
    gl(n)          Gauss-Legendre inverse check with n nodes (see below)
    pwp / sym+pwp  the optimizer-selected PWP configuration ("ours", built from methods.pwp_core / sigmoid_sym_core)

Gauss-Legendre inverse check (our reading of Sridhar et al. Sec. 4.3 on this domain):
    exp_neg: prover supplies E ~ e^{-x/2} (exp_pos hint, the existing hint kind; argument rpos = 2^{F-1} - 2^{g-1} X)
             and y = E^2 (one multiplication and truncation, scale F = f + g). The circuit checks
             |L_n(y) + x| <= tau with L_n(y) = sum_i (w_i/2)(y-1)/(1 + (y-1) s_i), s_i = (1+xi_i)/2, the n-point
             GL approximation of ln y = int_1^y dt/t.
    sigmoid: prover supplies Y ~ sigma(x) as a floordiv hint on 2^{2F} / (2^F + E^2) (E as above), with the
             hint range [0.25, 0.75] 2^F. The circuit checks |Lambda_n(Y) - x| <= tau with
             Lambda_n(y) = sum_i (w_i/2)(y-1/2) (1/t_i + 1/(1-t_i)), t_i = 1/2 + (y-1/2) s_i, the n-point GL
             approximation of logit(y) = int_{1/2}^y dt/(t(1-t)).
    Each GL term is a division W_i V / D_i with V linear in the prover's value and D_i linear in it too.
    The numerator is shifted by K_i D_i (K_i chosen by interval analysis) so that hint arguments stay
    non-negative; floor((W V 2^R + K D)/D) = floor(W V 2^R / D) + K exactly.
    tau = 2 E_n + 2^-f with E_n the sup over the domain of the exact (mp) quadrature error of the honest
    witness; the guaranteed error bound is tau + E_sup, with E_sup the sup over the accepted window of the
    quadrature error at y, transferred to the output (exp: e (e^Delta - 1); sigmoid: Delta / 4).

Error convention (errors.measure): err_bits = log2(max(1, max_abs_err * 2^f)) on the Section 6 grid.
"""
from __future__ import annotations

import math
from functools import lru_cache

import mpmath
from mpmath import mpf

from . import refs as _refs
from .fit import gauss_legendre, pade, taylor_coeffs
from .ir import EXP_POS_G, Circuit, Node, bitlen
from .methods import (GQ, _check_rem, _xrange, div_core, lut_core, pwp_core, sigmoid_sym_core)
from .poly import horner

# exp_neg is not in refs.REFS by default; register it so errors.measure and the fits can use the name.
_refs.REFS.setdefault("exp_neg", lambda x: mpmath.exp(-x))

DOM = (-1.0, 1.0)
FUNCS = ("exp_neg", "sigmoid")
G_QUAD = GQ          # fixed-point bits of GL nodes and weights (40, as methods.py)
R_OUT = 40           # fixed-point scale of the accumulated quadrature sum
GUARD = 8            # guard bits g (scale F = f + g)


# ---------------------------------------------------------------------------------------------
# Gauss-Legendre quadrature in exact arithmetic (for tau and the sup-error bounds)
# ---------------------------------------------------------------------------------------------

def _quad_terms(n: int):
    xs, ws = gauss_legendre(n)
    return [(((1 + x) / 2), w / 2) for x, w in zip(xs, ws)]  # (s_i, w_i / 2) on [0, 1]


def gl_exact_exp_neg(y, n: int) -> mpf:
    """Exact n-point GL approximation of ln y = int_1^y dt/t."""
    with mpmath.workdps(60):
        y = mpf(y)
        return sum(w * (y - 1) / (1 + (y - 1) * s) for s, w in _quad_terms(n))


def gl_exact_logit(y, n: int) -> mpf:
    """Exact n-point GL approximation of logit y = int_{1/2}^y dt/(t(1-t))."""
    with mpmath.workdps(60):
        y = mpf(y)
        V = y - mpf(1) / 2
        tot = mpf(0)
        for s, w in _quad_terms(n):
            t = mpf(1) / 2 + V * s
            tot += w * V * (1 / t + 1 / (1 - t))
        return tot


@lru_cache(maxsize=None)
def gl_bounds(func: str, n: int, f: int) -> dict:
    """Quadrature error bounds for the GL inverse check at (func, n, f).

    E_n    : sup over x in [-1,1] of |quadrature inverse(honest y) - inverse_true|, i.e. the honest
             residual of the check (exp: |L_n(e^-x) + x|; sigmoid: |Lambda_n(sigma(x)) - x|).
    tau    : 2 E_n + 2^-f (small multiple of the quadrature bound plus one output ulp)
    E_sup  : sup over the accepted window of |L_n(y) - ln y| (exp, y in [e^-1, e]) or |Lambda_n(y) - logit y|
             (sigmoid, y in [1/4, 3/4]).
    G_abs  : guaranteed bound on |output - f(x)| over all accepted outputs.
    Sups are grid maxima (4001 points, endpoints included)."""
    N = 4000
    with mpmath.workdps(60):
        if func == "exp_neg":
            En = mpf(0)
            for k in range(N + 1):
                x = mpf(-1) + 2 * mpf(k) / N
                En = max(En, abs(gl_exact_exp_neg(mpmath.exp(-x), n) + x))
            lo, hi = mpmath.exp(-1), mpmath.exp(1)
            Esup = mpf(0)
            for k in range(N + 1):
                y = lo + (hi - lo) * mpf(k) / N
                Esup = max(Esup, abs(gl_exact_exp_neg(y, n) - mpmath.log(y)))
        elif func == "sigmoid":
            En = mpf(0)
            for k in range(N + 1):
                x = mpf(-1) + 2 * mpf(k) / N
                sx = 1 / (1 + mpmath.exp(-x))
                En = max(En, abs(gl_exact_logit(sx, n) - x))
            lo, hi = mpf(1) / 4, mpf(3) / 4
            Esup = mpf(0)
            for k in range(N + 1):
                y = lo + (hi - lo) * mpf(k) / N
                Esup = max(Esup, abs(gl_exact_logit(y, n) - mpmath.log(y / (1 - y))))
        else:
            raise ValueError(func)
        tau = 2 * En + mpf(2) ** (-f)
        Delta = tau + Esup
        if func == "exp_neg":
            Gabs = mpmath.e * (mpmath.exp(Delta) - 1)
        else:
            Gabs = Delta / 4
        return dict(
            n=n, f=f, E_n=float(En), E_sup=float(Esup), tau=float(tau), Delta=float(Delta),
            G_abs=float(Gabs),
            quad_err_bits=math.log2(max(1.0, float(Esup) * 2.0 ** f)),
            guar_err_bits=math.log2(max(1.0, float(Gabs) * 2.0 ** f)),
        )


# ---------------------------------------------------------------------------------------------
# Core builders (take an existing circuit and an input node; return the output node at scale f)
# ---------------------------------------------------------------------------------------------

def taylor_core(c: Circuit, X: Node, func: str, f: int, n: int, g: int = GUARD) -> Node:
    """Degree-n Taylor polynomial of func at 0 (constant coefficients)."""
    coeffs = taylor_coeffs(func, 0, n + 1)
    return horner(c, X, f, coeffs, f, g, "lazy")


def _poly_range(pc, qc, F: int, margin: float = 0.01) -> tuple[int, int, int, int]:
    """Integer bounds (scale F) of P(x) and Q(x) over [-1,1] with a relative margin."""
    with mpmath.workdps(60):
        Ps, Qs = [], []
        for k in range(401):
            x = mpf(-1) + mpf(k) / 200
            Ps.append(sum(p * x ** i for i, p in enumerate(pc)))
            Qs.append(sum(q * x ** i for i, q in enumerate(qc)))
        def rng(v):
            lo, hi = min(v), max(v)
            return (int(mpmath.floor(lo * mpf(2) ** F * (1 - margin))),
                    int(mpmath.ceil(hi * mpf(2) ** F * (1 + margin))) + 1)
        Plo, Phi = rng(Ps)
        Qlo, Qhi = rng(Qs)
    return Plo, Phi, Qlo, Qhi


def pade_core(c: Circuit, X: Node, func: str, m: int, f: int, g: int = GUARD, mode: str = "lazy") -> Node:
    """(m,m) Pade approximant of func on [-1,1): y = floor(P 2^f / Q) with P, Q by Horner at scale f+g."""
    F = f + g
    pc, qc = pade(func, m)
    Plo, Phi, Qlo, Qhi = _poly_range(pc, qc, F)
    if Plo <= 0 or Qlo <= 0:
        raise ValueError(f"pade({func},{m}): P or Q not positive on the domain")
    Pn = c.range_assert(horner(c, X, f, pc, F, g, mode), Plo, Phi)
    Qn = c.range_assert(horner(c, X, f, qc, F, g, mode), Qlo, Qhi)
    return div_core(c, Pn, Qn, f)


def _gl_quot(c: Circuit, V: Node, a: int, b: int, base: int) -> tuple[Node, int]:
    """Division term: returns (q, K) with q - K = floor(base * V / D), D = a V + b (node), D > 0 on V's interval.

    Nn = base V + K D is non-negative on the interval (K from interval analysis), so the floordiv hint
    argument is valid; the remainder is range checked (methods._check_rem)."""
    K = 0
    for Ve in (V.lo, V.hi):
        den = a * Ve + b
        if den <= 0:
            raise ValueError("gl: denominator not positive on the window")
        K = max(K, -((base * Ve) // den))
    D = c.lin([(a, V)], b)
    Nn = c.lin([(base + K * a, V)], K * b)
    q = c.hint("floordiv", [Nn, D], Nn.lo // D.hi, Nn.hi // D.lo)
    _check_rem(c, Nn, q, D)
    return q, K


def _gl_E(c: Circuit, X: Node, f: int, g: int) -> Node:
    """Prover hint E ~ e^{-x/2} at scale F = f + g (exp_pos; argument rpos = 2^{F-1} - 2^{g-1} X in [0, 2^F])."""
    F = f + g
    rpos = c.lin([(-(1 << (g - 1)), X)], 1 << (F - 1))
    Elo = int(mpmath.nint(mpmath.exp(-mpf(1) / 2) * mpf(2) ** F))
    Ehi = int(mpmath.nint(mpmath.exp(mpf(1) / 2) * mpf(2) ** F))
    return c.hint("exp_pos", [rpos], Elo, Ehi, S=F, G=EXP_POS_G)


def gl_core(c: Circuit, X: Node, func: str, f: int, n: int, g: int = GUARD) -> Node:
    """Gauss-Legendre inverse check (see module docstring). Returns y at scale f."""
    F = f + g
    G = G_QUAD
    R = R_OUT
    if R < f:
        raise ValueError("gl: R_OUT must be >= f")
    bnd = gl_bounds(func, n, f)
    tau_int = int(math.ceil(bnd["tau"] * 2.0 ** R))
    nodes = _quad_terms(n)
    E = _gl_E(c, X, f, g)
    E2 = c.trunc(c.mul(E, E), F)  # scale F: prover's value for e^{-x} (exp) and e^{-x}-hint for sigmoid
    if func == "exp_neg":
        Y = E2
        V = c.addc(Y, -(1 << F))  # y - 1, scale F
        terms, Ksum = [], 0
        for s, w in nodes:
            sig = int(mpmath.nint(s * mpf(2) ** G))
            W = int(mpmath.nint(w * mpf(2) ** G))
            q, K = _gl_quot(c, V, sig, 1 << (F + G), W << R)
            terms.append((1, q))
            Ksum += K
        L = c.lin(terms, -Ksum)  # ln(y) * 2^R (approximately)
        diff = c.lin([(1, L), (1 << (R - f), X)], 0)  # (ln y + x) * 2^R
        c.range_assert(diff, -tau_int, tau_int)
        return c.trunc(c.addc(Y, 1 << (g - 1)), g)
    if func == "sigmoid":
        ylo = int(mpmath.nint(mpf(1) / 4 * mpf(2) ** F))
        yhi = int(mpmath.nint(mpf(3) / 4 * mpf(2) ** F))
        Dn = c.addc(E2, 1 << F)  # (1 + e^{-x}) 2^F
        Y = c.hint("floordiv", [c.const(1 << (2 * F)), Dn], ylo, yhi)  # sigma(x) 2^F
        V = c.addc(Y, -(1 << (F - 1)))  # y - 1/2, scale F
        terms, Ksum = [], 0
        for s, w in nodes:
            sig = int(mpmath.nint(s * mpf(2) ** G))
            W = int(mpmath.nint(w * mpf(2) ** G))
            qT, KT = _gl_quot(c, V, sig, 1 << (F + G - 1), W << R)
            qU, KU = _gl_quot(c, V, -sig, 1 << (F + G - 1), W << R)
            terms += [(1, qT), (1, qU)]
            Ksum += KT + KU
        Lam = c.lin(terms, -Ksum)  # logit(y) * 2^R
        diff = c.lin([(1, Lam), (-(1 << (R - f)), X)], 0)
        c.range_assert(diff, -tau_int, tau_int)
        return c.trunc(c.addc(Y, 1 << (g - 1)), g)
    raise ValueError(f"gl: unknown func {func}")


def core(c: Circuit, X: Node, func: str, f: int, method: str, params: dict) -> Node:
    """Dispatch used by every E6 builder (single or batch)."""
    if method == "taylor":
        return taylor_core(c, X, func, f, params["n"])
    if method == "pwl":
        return pwp_core(c, X, func, DOM, f, f, params["s"], 1, "lazy", GUARD)
    if method == "lut":
        return lut_core(c, X, func, DOM, f, f, params["s"])
    if method == "pade":
        return pade_core(c, X, func, params["m"], f)
    if method == "gl":
        return gl_core(c, X, func, f, params["n"])
    if method == "pwp":
        return pwp_core(c, X, func, DOM, f, f, params["s"], params["d"], "lazy", GUARD)
    if method == "sym+pwp":
        return sigmoid_sym_core(c, X, DOM, f, params["s"], params["d"], "lazy", GUARD)
    raise ValueError(f"unknown method {method}")


# method name used in circuit.meta (errors.segment_boundaries keys on 'pwp', 'lut', 'gpoly', 'sigmoid_sym')
_META_METHOD = {"taylor": "taylor", "pwl": "pwp", "lut": "lut", "pade": "pade", "gl": "gl",
                "pwp": "pwp", "sym+pwp": "sigmoid_sym"}


def build(func: str, f: int, method: str, params: dict, B: int = 1) -> Circuit:
    """Circuit for one E6 configuration; B > 1 gives B independent evaluations (inputs x_0..x_{B-1})."""
    if func not in FUNCS:
        raise ValueError(func)
    Xlo, Xhi = _xrange(DOM, f)
    c = Circuit(f"e6_{method}_{func}_f{f}_B{B}")
    mp_ = {"taylor": {"n": params.get("n")}, "pade": {"m": params.get("m")},
           "gl": {"n": params.get("n")}, "lut": {"s": params.get("s")},
           "pwl": {"s": params.get("s"), "d": 1}}.get(method, {"s": params.get("s"), "d": params.get("d")})
    c.meta = dict(func=func, method=_META_METHOD[method], dom=[DOM[0], DOM[1]], f=f, B=B,
                  mode="lazy", g=GUARD, **{k: v for k, v in mp_.items() if v is not None})
    for i in range(B):
        name = "x" if B == 1 else f"x_{i}"
        X = c.input(name, Xlo, Xhi - 1)
        y = core(c, X, func, f, method, params)
        c.output("y" if B == 1 else f"y_{i}", y)
    return c
