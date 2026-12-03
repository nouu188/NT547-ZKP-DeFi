"""Error evaluation (design spec Section 6, extended with the mixed metric of the paper).

Reference: mpmath at 60 digits on the exact real value X / 2^f.
Grid: all segment boundaries (+/- 1 ulp) of the method, 4096 evenly spaced integer inputs over the
domain, and 4096 uniform random inputs (random.Random(547)). The circuit is evaluated bit-exactly.

Metrics
    max_abs_err   max |y/2^f - f(x)|
    mean_abs_err  mean of the same
    max_rel_err   max |err|/|f(x)| over points with |f(x)| >= 2^(-f/2)
    err_bits      log2(max(1, max_abs_err * 2^f))
    rel_err_bits  log2(max(1, max_rel_err * 2^f))
    max_mix_err   max e_mix(x),  e_mix(x) = |yhat - y| / max(1, |y|)   (PRIMARY metric of the paper:
                  absolute error for |y| < 1, relative error for |y| >= 1)
    mix_err_bits  log2(max(1, max_mix_err * 2^f))
    n_points, argmax_x (real), argmax_X (integer input)

Helpers for workloads (which evaluate their own references): e_mix, mix_err_bits_of, summarize_pairs.
"""
from __future__ import annotations

import math
import random

import mpmath
from mpmath import mpf

from .ir import Circuit, bitlen
from .refs import get_ref

N_DENSE = 4096
N_RANDOM = 4096
SEED = 547


def e_mix(yhat, y) -> mpf:
    """Mixed error |yhat - y| / max(1, |y|) at mp precision (y is the exact value)."""
    with mpmath.workdps(60):
        yhat = mpmath.mpf(yhat)
        y = mpmath.mpf(y)
        return abs(yhat - y) / max(mpmath.mpf(1), abs(y))


def mix_err_bits_of(max_mix_err: float, f: int) -> float:
    """log2(max(1, max_mix_err * 2^f)): the mixed error in units of 2^-f, in bits."""
    return math.log2(max(1.0, float(max_mix_err) * 2.0 ** f))


def summarize_pairs(hat, true, f: int) -> dict:
    """Error summary for paired (circuit value, exact value) lists.

    hat, true: sequences of mpf/int/float; hat values are real numbers (already divided by 2^f).
    Returns max/median relative error (over points with |true| >= 2^-f ... see keys), max abs error,
    max mixed error and the fraction of points with hat > true (overpayment direction).
    """
    with mpmath.workdps(60):
        rels, abss, mixs = [], [], []
        over = 0
        for h, t in zip(hat, true):
            h = mpmath.mpf(h)
            t = mpmath.mpf(t)
            e = abs(h - t)
            abss.append(e)
            if t != 0:
                rels.append(e / abs(t))
            mixs.append(e / max(mpmath.mpf(1), abs(t)))
            if h > t:
                over += 1
        rels.sort()
        med = rels[len(rels) // 2] if rels else None
        return dict(
            n=len(abss),
            max_rel=max(rels) if rels else None,
            median_rel=med,
            max_abs=max(abss) if abss else None,
            max_mix=max(mixs) if mixs else None,
            frac_over=over / len(abss) if abss else None,
            mix_bits=mix_err_bits_of(float(max(mixs)), f) if mixs else None,
        )


def _xbounds(meta: dict) -> tuple[int, int]:
    f = meta["f"]
    a, b = meta["dom"]
    with mpmath.workdps(60):
        Xlo = int(mpmath.nint(mpf(a) * mpf(2) ** f))
        Xhi = int(mpmath.nint(mpf(b) * mpf(2) ** f))
    return Xlo, Xhi


def _real_to_X(x: float, f: int) -> int:
    with mpmath.workdps(60):
        return int(mpmath.nint(mpmath.mpf(x) * mpf(2) ** f))


def segment_boundaries(meta: dict) -> list[int]:
    """Integer inputs at (or next to) the breakpoints of the method (Section 6 grid)."""
    f = meta["f"]
    Xlo, Xhi = _xbounds(meta)
    method = meta["method"]
    pts: set[int] = set()
    lo_real, hi_real = meta["dom"]

    if method in ("lut", "pwp", "gpoly") and meta.get("s", 0) > 0:
        n = bitlen(Xhi - Xlo - 1)
        w = n - meta["s"]
        for i in range(1, 1 << meta["s"]):
            pts.add(Xlo + (i << w))
    elif method == "exp_rr":
        ln2 = mpmath.log(2)
        with mpmath.workdps(60):
            kmin = int(mpmath.floor(mpmath.mpf(lo_real) / ln2)) - 1
            kmax = int(mpmath.ceil(mpmath.mpf(hi_real) / ln2)) + 1
            rr_bps = []
            for k in range(kmin, kmax + 1):
                rr_bps.append((mpf(k) + mpf(1) / 2) * ln2)  # reduction boundary (k + 1/2) ln2
                if meta.get("inner") == "pwp":
                    s = meta["s"]
                    for i in range(1, 1 << s):
                        Rb = mpf(-1) / 2 + mpf(i) / (1 << s)  # inner breakpoints in r
                        rr_bps.append(mpf(k) * ln2 + Rb)
            for xb in rr_bps:
                pts.add(int(mpmath.nint(xb * mpf(2) ** f)))
    elif method == "ln_rr":
        with mpmath.workdps(60):
            for j in range(-1, 20):
                pts.add(int(mpmath.nint(mpf(2) ** (j + 0) * mpf(2) ** f)))
            if meta.get("inner") == "pwp":
                s = meta["s"]
                for j in range(-9, 17):
                    for i in range(1, 1 << s):
                        mb = mpf(1) + mpf(1) / 2 + (mpf(-1) / 2 + mpf(i) / (1 << s))
                        pts.add(int(mpmath.nint(mpf(2) ** j * mb * mpf(2) ** f)))
    elif method in ("sigmoid_sym", "sigmoid_expdiv"):
        half = Xhi
        n_a = bitlen(half - 1)
        if method == "sigmoid_sym":
            w = n_a - meta["s"]
            for i in range(1, 1 << meta["s"]):
                b = i << w
                pts.add(b)
                pts.add(-b)
        pts.add(0)
    pts_all = set()
    for p in pts:
        for dlt in (-1, 0, 1):
            q = p + dlt
            if Xlo <= q <= Xhi - 1:
                pts_all.add(q)
    return sorted(pts_all)


def grid_points(meta: dict) -> list[int]:
    Xlo, Xhi = _xbounds(meta)
    last = Xhi - 1
    pts = set(segment_boundaries(meta))
    span = last - Xlo
    for i in range(N_DENSE):
        pts.add(Xlo + (span * i) // (N_DENSE - 1))
    rng = random.Random(SEED)
    for _ in range(N_RANDOM):
        pts.add(rng.randrange(Xlo, Xhi))
    return sorted(pts)


def measure(circuit: Circuit, abort_above: float | None = None, chunk: int = 1024,
            metric: str = "abs") -> dict:
    """Evaluate the circuit on the Section 6 grid and compute the error metrics.

    If abort_above is given and the running max of `metric` ('abs' -> max_abs_err, 'mix' ->
    max_mix_err) exceeds it, evaluation stops and the result has aborted=True (optimizer pruning)."""
    if metric not in ("abs", "mix"):
        raise ValueError("metric must be 'abs' or 'mix'")
    meta = circuit.meta
    func = meta["func"]
    f = meta["f"]
    ref = get_ref(func)
    grid = grid_points(meta)
    scale = mpf(2) ** f
    thr_rel = mpf(2) ** (-f / 2.0)
    max_abs = mpf(0)
    sum_abs = mpf(0)
    max_rel = None
    max_mix = mpf(0)
    arg_x = None
    arg_X = None
    arg_mix_X = None
    n_done = 0
    aborted = False
    with mpmath.workdps(60):
        for start in range(0, len(grid), chunk):
            part = grid[start:start + chunk]
            outs = circuit.evaluate_many([{"x": X} for X in part])
            for X, out in zip(part, outs):
                x = mpf(X) / scale
                fx = mpmath.mpf(ref(x))
                y = mpf(out["y"]) / scale
                e = abs(y - fx)
                sum_abs += e
                n_done += 1
                if e > max_abs:
                    max_abs = e
                    arg_x = float(x)
                    arg_X = X
                mx = e / max(mpf(1), abs(fx))
                if mx > max_mix:
                    max_mix = mx
                    arg_mix_X = X
                if abs(fx) >= thr_rel:
                    r = e / abs(fx)
                    if max_rel is None or r > max_rel:
                        max_rel = r
            cur = float(max_abs) if metric == "abs" else float(max_mix)
            if abort_above is not None and cur > abort_above:
                aborted = True
                break
    max_abs_f = float(max_abs)
    max_mix_f = float(max_mix)
    res = dict(
        max_abs_err=max_abs_f,
        mean_abs_err=float(sum_abs / n_done) if n_done else float("nan"),
        max_rel_err=float(max_rel) if max_rel is not None else None,
        err_bits=math.log2(max(1.0, max_abs_f * 2.0 ** f)),
        rel_err_bits=(math.log2(max(1.0, float(max_rel) * 2.0 ** f)) if max_rel is not None else None),
        max_mix_err=max_mix_f,
        mix_err_bits=mix_err_bits_of(max_mix_f, f),
        n_points=n_done,
        argmax_x=arg_x,
        argmax_X=arg_X,
        argmax_mix_X=arg_mix_X,
        aborted=aborted,
    )
    return res
