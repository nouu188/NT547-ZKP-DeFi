"""Coefficient fitting in mpmath (design spec Section 5). mp.dps = 60 inside every routine."""
from __future__ import annotations

from typing import Sequence

import mpmath
from mpmath import mpf

from .refs import get_ref

DPS = 60


def chebyshev_nodes(d: int, a, b) -> list[mpf]:
    """The d+1 Chebyshev nodes of the first kind mapped to [a, b]."""
    with mpmath.workdps(DPS):
        a, b = mpf(a), mpf(b)
        n = d + 1
        mid, half = (a + b) / 2, (b - a) / 2
        return [mid + half * mpmath.cos((2 * k + 1) * mpmath.pi / (2 * n)) for k in range(n)]


def centered_interp_coeffs(func, a, b, d: int) -> list[mpf]:
    """Interpolating polynomial of degree d at Chebyshev nodes on [a,b].

    Returned coefficients c_0..c_d describe p(t) = sum c_k t^k with t = x - (a+b)/2.
    Solved as a Vandermonde system in mpmath at DPS digits.
    """
    f = get_ref(func)
    with mpmath.workdps(DPS):
        a, b = mpf(a), mpf(b)
        mid = (a + b) / 2
        xs = chebyshev_nodes(d, a, b)
        ts = [x - mid for x in xs]
        ys = [mpmath.mpf(f(x)) for x in xs]
        n = d + 1
        V = mpmath.matrix(n, n)
        for i, t in enumerate(ts):
            for k in range(n):
                V[i, k] = t ** k
        c = mpmath.lu_solve(V, mpmath.matrix(ys))
        return [c[k] for k in range(n)]


def poly_eval(c: Sequence, t) -> mpf:
    """Horner evaluation of sum c_k t^k at mp precision."""
    with mpmath.workdps(DPS):
        acc = mpf(0)
        for ck in reversed(c):
            acc = acc * t + ck
        return acc


def taylor_coeffs(func, x0, n: int) -> list[mpf]:
    """Taylor coefficients (ascending) of func at x0 up to order n-1, via mpmath.taylor."""
    f = get_ref(func)
    with mpmath.workdps(DPS):
        return [mpf(c) for c in mpmath.taylor(f, mpf(x0), n - 1)]


def pade(func, m: int, x0=0) -> tuple[list[mpf], list[mpf]]:
    """(m, m) Pade approximant of func at x0 (ascending coefficient lists P, Q with Q[0] = 1)."""
    with mpmath.workdps(DPS):
        a = taylor_coeffs(func, x0, 2 * m + 1)
        P, Q = mpmath.pade(a, m, m)
        P = [mpf(p) for p in P]
        Q = [mpf(q) for q in Q]
        q0 = Q[0]
        return [p / q0 for p in P], [q / q0 for q in Q]


def gauss_legendre(n: int) -> tuple[list[mpf], list[mpf]]:
    """n-point Gauss-Legendre nodes and weights on [-1, 1] (Newton refinement at DPS digits)."""
    if n < 1:
        raise ValueError("n >= 1")
    with mpmath.workdps(DPS):
        xs, ws = [], []
        for i in range(1, n + 1):
            x = mpmath.cos(mpmath.pi * (i - mpf(1) / 4) / (n + mpf(1) / 2))
            for _ in range(100):
                p0, p1 = mpf(1), x
                for k in range(2, n + 1):
                    p0, p1 = p1, ((2 * k - 1) * x * p1 - (k - 1) * p0) / k
                # p1 = P_n(x), p0 = P_{n-1}(x)
                dp = n * (x * p1 - p0) / (x * x - 1)
                dx = p1 / dp
                x -= dx
                if abs(dx) < mpmath.mpf(10) ** (-DPS + 5):
                    break
            p0, p1 = mpf(1), x
            for k in range(2, n + 1):
                p0, p1 = p1, ((2 * k - 1) * x * p1 - (k - 1) * p0) / k
            dp = n * (x * p1 - p0) / (x * x - 1)
            xs.append(x)
            ws.append(2 / ((1 - x * x) * dp * dp))
        order = sorted(range(n), key=lambda i: xs[i])
        return [xs[i] for i in order], [ws[i] for i in order]


def gl_nodes_on(a, b, n: int) -> tuple[list[mpf], list[mpf]]:
    """Gauss-Legendre nodes and weights mapped from [-1,1] to [a,b]."""
    with mpmath.workdps(DPS):
        a, b = mpf(a), mpf(b)
        xs, ws = gauss_legendre(n)
        mid, half = (a + b) / 2, (b - a) / 2
        return [mid + half * x for x in xs], [half * w for w in ws]
