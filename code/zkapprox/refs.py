"""mpmath reference functions (60 digits by default). Any callable mp-valued function may be used."""
from __future__ import annotations

from typing import Callable

import mpmath
from mpmath import mpf

DPS = 60


def exp(x):
    return mpmath.exp(x)


def ln(x):
    return mpmath.log(x)


def sqrt(x):
    return mpmath.sqrt(x)


def sigmoid(x):
    return 1 / (1 + mpmath.exp(-x))


def ln_shift(t):
    """ln(3/2 + t): the ln_rr inner function on the centred mantissa t = m - 3/2 in [-1/2, 1/2)."""
    return mpmath.log(mpf(3) / 2 + t)


REFS: dict[str, Callable] = {"exp": exp, "ln": ln, "sqrt": sqrt, "sigmoid": sigmoid,
                             "ln_shift": ln_shift}


def get_ref(func) -> Callable:
    """Return an mpmath reference for a name in REFS, or the callable itself."""
    if callable(func):
        return func
    if func not in REFS:
        raise KeyError(f"unknown function {func!r}")
    return REFS[func]


def ref_value(func, x) -> mpf:
    """Evaluate the reference at real x (given as mpf/int/float/Fraction) at DPS digits."""
    with mpmath.workdps(DPS):
        return mpmath.mpf(get_ref(func)(mpmath.mpf(x)))
