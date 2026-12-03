"""Fixed-point Horner evaluation (design spec Sections 3 and 4.2).

The scale schedule is computed *statically* by `plan_horner` from integer magnitude bounds
(over all segments for piecewise coefficients), so that the IR, the Circom emitter and the
Noir emitter all see the same sequence of truncations.

Modes
    naive: after every product, truncate by ft (scale returns to S = fo + g).
    lazy : defer truncation; truncate only when the next product would exceed `budget` bits,
           by the minimum amount that keeps scale >= S; coefficients are quantized at the
           scale current when they are added, so precision rises automatically.
"""
from __future__ import annotations

from dataclasses import dataclass

import mpmath
from mpmath import mpf

from .ir import Circuit, Node, bitlen


@dataclass
class HornerPlan:
    deg: int
    ft: int
    fo: int
    S: int
    mode: str
    coef_scale: dict            # k -> scale at which coefficient k is quantized/added
    steps: list                 # list of (k, pre_trunc, post_trunc), k = deg-1 .. 0
    final_trunc: int            # trunc applied at the end to reach scale fo
    bound: int                  # integer bound on |acc| at the end (static, over all segments)


def real_int(c, sc: int) -> int:
    """round(c * 2^sc) as a Python int (mp rounding)."""
    with mpmath.workdps(60):
        return int(mpmath.nint(mpf(c) * mpf(2) ** sc))


def coef_bound(max_abs_real, sc: int) -> int:
    """Integer bound for |round(c * 2^sc)| given max |c| over all segments."""
    with mpmath.workdps(60):
        return int(mpmath.ceil(mpf(max_abs_real) * mpf(2) ** sc)) + 1


def plan_horner(Tb: int, ft: int, deg: int, fo: int, g: int, mode: str, budget: int,
                cbound) -> HornerPlan:
    """Static scale schedule. Tb = integer bound on |T|; cbound(k, sc) -> bound on |coef_k| at sc."""
    if mode not in ("naive", "lazy"):
        raise ValueError("mode must be 'naive' or 'lazy'")
    S = fo + g
    sc = S
    A = cbound(deg, S)
    coef_scale = {deg: S}
    steps = []
    for k in range(deg - 1, -1, -1):
        pre = 0
        post = 0
        if mode == "lazy":
            # truncate before the product if it would exceed the budget, and again right after
            # it if the accumulator exceeds the budget; this bounds every coefficient column (added
            # at the current scale) by about 2^budget, so it stays inside the field.
            width = bitlen(A) + bitlen(Tb)
            if width > budget and sc > S:
                pre = min(sc - S, max(width - budget, 1))
                A = (A >> pre) + 1
                sc -= pre
            A = A * Tb
            sc += ft
            if bitlen(A) > budget and sc > S:
                post = min(sc - S, bitlen(A) - budget)
                A = (A >> post) + 1
                sc -= post
        else:
            A = A * Tb
            sc += ft
            post = ft
            A = (A >> ft) + 1
            sc -= ft
        coef_scale[k] = sc
        A = A + cbound(k, sc)
        if bitlen(cbound(k, sc)) >= 250:
            raise OverflowError("horner: coefficient column exceeds 2^250")
        steps.append((k, pre, post))
    final = sc - fo
    if final > 0:
        A = (A >> final) + 1
    if bitlen(A) >= 250:
        raise OverflowError("horner: static bound exceeds 2^250")
    return HornerPlan(deg, ft, fo, S, mode, coef_scale, steps, final, A)


def build_horner(c: Circuit, T: Node, plan: HornerPlan, coef) -> Node:
    """Build the Horner chain. coef(k) returns an int (constant) or a Node (witness) that is the
    coefficient k quantized at plan.coef_scale[k]."""

    def add_coef(acc: Node, v) -> Node:
        if isinstance(v, Node):
            return c.add(acc, v)
        return c.addc(acc, v)

    acc_c = coef(plan.deg)
    acc = acc_c if isinstance(acc_c, Node) else c.const(acc_c)
    for k, pre, post in plan.steps:
        if pre:
            acc = c.trunc(acc, pre)
        acc = c.mul(acc, T)
        if post:
            acc = c.trunc(acc, post)
        acc = add_coef(acc, coef(k))
    if plan.final_trunc > 0:
        acc = c.trunc(acc, plan.final_trunc)
    return acc


def horner(c: Circuit, T: Node, ft: int, coeffs, fo: int, g: int = 8, mode: str = "lazy",
           budget: int = 240) -> Node:
    """Polynomial p(t) = sum coeffs[k] t^k with constant (quantized) coefficients.

    T holds t at scale ft; the result is at scale fo. Coefficients are quantized at the scale
    current when they are added (plan.coef_scale), per spec Section 3."""
    deg = len(coeffs) - 1
    mags = [abs(mpf(x)) for x in coeffs]
    Tb = max(abs(T.lo), abs(T.hi))

    def cbound(k, sc):
        return coef_bound(mags[k], sc)

    plan = plan_horner(Tb, ft, deg, fo, g, mode, budget, cbound)

    def coef(k):
        return real_int(coeffs[k], plan.coef_scale[k])

    return build_horner(c, T, plan, coef)
