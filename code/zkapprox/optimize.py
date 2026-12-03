"""Adaptive-degree optimizer (design spec Section 7).

optimize(func, dom, f, eps, backend, families, metric='mix') enumerates s in 0..8, d in 1..12,
mode in {naive, lazy} and the method families of the function. For each candidate:
  1. a fast float-only estimate of the metric (fit error of the segment polynomials, sampled in mpmath,
     plus a quantization allowance) prunes candidates whose estimate exceeds 2*eps;
  2. survivors are built as IR and checked exactly on the Section 6 grid (with early abort);
  3. a candidate is kept if its metric is <= eps; its cost is the backend cost model on IR stats.
metric = 'mix' (default, paper metric): eps bounds max_mix_err = max |yhat - y| / max(1, |y|).
metric = 'abs': eps bounds max_abs_err.
Returns (best_config, frontier); frontier is the Pareto set (cost vs metric) of kept candidates.
Configurations are plain JSON-serialisable dicts; build_from_config rebuilds them.

evaluate_config(cfg) measures one configuration without an error target (used by the sweeps), and
enumerate_configs(...) lists the configurations of a family over an (s, d, mode) grid.

Cost models
    r1cs        predicted R1CS constraints (Circuit.stats()['r1cs_predicted']).
    ultrahonk   linear model sum_j c_j * feature_j over IR features; the default coefficients in
                ULTRAHONK_PLACEHOLDER are UNCALIBRATED placeholders and must be replaced by the
                least-squares fit to measured `bb gates` (the fit and R^2 are recorded by the
                calibration step, not here).
"""
from __future__ import annotations

import functools
import inspect
import math

import mpmath
from mpmath import mpf

from . import errors
from .fit import centered_interp_coeffs
from .ir import bitlen
from .methods import METHODS
from .refs import get_ref

ULTRAHONK_PLACEHOLDER = {
    "const": 0.0,
    "n_mul": 1.0,
    "range_check_bits": 0.25,
    "lut_entries": 0.5,
    "n_hints": 10.0,
}

FAMILIES_BY_FUNC = {
    "exp": ["pwp", "rr+pwp"],
    "ln": ["pwp", "rr+pwp"],
    "sqrt": ["pwp", "hint"],
    "sigmoid": ["pwp", "sym+pwp"],
}

METRIC_KEY = {"mix": "max_mix_err", "abs": "max_abs_err"}


# ---------------------------------------------------------------------------------------------
# Cost models
# ---------------------------------------------------------------------------------------------

def cost_of(circuit, backend: str = "r1cs", uh_coeffs: dict | None = None) -> float:
    st = circuit.stats()
    if backend == "r1cs":
        return float(st["r1cs_predicted"])
    if backend == "ultrahonk":
        coef = uh_coeffs or ULTRAHONK_PLACEHOLDER
        feats = {
            "const": 1.0,
            "n_mul": st["n_mul"],
            "range_check_bits": st["range_check_bits"],
            "lut_entries": st["lut_entries"],
            "n_hints": st["n_hints"],
        }
        return float(sum(coef.get(k, 0.0) * v for k, v in feats.items()))
    raise ValueError(f"unknown backend {backend}")


# ---------------------------------------------------------------------------------------------
# Fast float-only estimate
# ---------------------------------------------------------------------------------------------

@functools.lru_cache(maxsize=None)
def _seg_fit_err(func: str, Xlo: int, Xhi: int, f: int, s: int, d: int, mix: bool = False) -> float:
    """Max sampled |p_i(t) - func| over the 2^s integer segments of [Xlo, Xhi) (or the single
    symmetric global interval for s = 0). Absolute (mix=False) or divided by max(1, |func|) (mix=True).
    Real units."""
    fn = get_ref(func)
    with mpmath.workdps(60):
        ff = mpf(2) ** f
        worst = mpf(0)
        if s == 0:
            C = (Xlo + Xhi) // 2
            H = max(C - Xlo, Xhi - C)
            segs = [(C - H, C + H, C)]
        else:
            n = bitlen(Xhi - Xlo - 1)
            w = n - s
            segs = []
            for i in range(1 << s):
                L = Xlo + (i << w)
                segs.append((L, L + (1 << w), L + (1 << (w - 1))))
        for L, H, cc in segs:
            co = centered_interp_coeffs(fn, mpf(L) / ff, mpf(H) / ff, d)
            h = mpf(H - L) / (2 * ff)
            for j in range(9):
                t = -h + 2 * h * mpf(j) / 8
                p = mpf(0)
                for ck in reversed(co):
                    p = p * t + ck
                x = mpf(cc) / ff + t
                fx = fn(x)
                e = abs(p - fx)
                if mix:
                    e = e / max(mpf(1), abs(fx))
                if e > worst:
                    worst = e
        return float(worst)


def _estimate(func: str, dom, f: int, family: str, s: int, d: int, metric: str = "mix") -> float:
    """Float estimate of the metric (fit part plus quantization allowance)."""
    from .methods import _xrange

    mix = metric == "mix"
    Xlo, Xhi = _xrange(dom, f)
    quant = (d + 2) * 2.0 ** (-f)
    if family == "hint":
        return 2.0 ** (-f)  # exact floor sqrt: only the output rounding of the scale
    if family in ("pwp", "gpoly"):
        return _seg_fit_err(func, Xlo, Xhi, f, s, d, mix) + quant
    if family == "sym+pwp":
        return _seg_fit_err("sigmoid", 0, Xhi, f, s, d, mix) + quant
    if family == "expdiv":
        F = f + 8
        inner = _seg_fit_err("exp", -(1 << (F - 1)), 1 << (F - 1), F, s, d, False)
        return inner / 0.6 + quant  # expdiv error is the reduced-range error relative to e^r (mix) or absolute
    if family == "rr+pwp":
        if func == "exp":
            F = f + 8
            inner = _seg_fit_err("exp", -(1 << (F - 1)), 1 << (F - 1), F, s, d, mix)
            if mix:
                # y = 2^k e^r: relative error of the reduced-range value, worst at e^r = 0.6
                return inner / 0.6 + quant
            M = max(abs(float(dom[0])), abs(float(dom[1])))
            return inner / 0.6 * math.exp(M) + quant
        if func == "ln":
            F = f + 8
            inner = _seg_fit_err("ln_shift", -(1 << (F - 1)), 1 << (F - 1), F, s, d, False)
            return inner + quant  # mixed error <= absolute error, and near-equal at the worst point
    raise ValueError(f"no estimate for family {family} / {func}")


# ---------------------------------------------------------------------------------------------
# Configs
# ---------------------------------------------------------------------------------------------

def _config(func: str, dom, f: int, family: str, s: int, d: int, mode: str) -> dict:
    base = dict(func=func, dom=[float(dom[0]), float(dom[1])], f=f, family=family)
    if family == "pwp":
        if s == 0:
            return dict(base, method="gpoly", s=0, d=d, mode=mode)
        return dict(base, method="pwp", s=s, d=d, mode=mode)
    if family == "gpoly":
        return dict(base, method="gpoly", s=0, d=d, mode=mode)
    if family == "rr+pwp":
        if func == "exp":
            return dict(base, method="exp_rr", inner="pwp", s=s, d=d, mode=mode)
        return dict(base, method="ln_rr", inner="pwp", s=s, d=d, mode=mode)
    if family == "sym+pwp":
        return dict(base, method="sigmoid_sym", s=s, d=d, mode=mode)
    if family == "expdiv":
        return dict(base, method="sigmoid_expdiv", s=s, d=d, exp_s=s, exp_d=d, mode=mode)
    if family == "hint":
        return dict(base, method="sqrt_hint")
    raise ValueError(f"unknown family {family}")


def enumerate_configs(func: str, dom, f: int, family: str, s_range=range(0, 9), d_range=range(1, 11),
                      modes=("naive", "lazy")) -> list[dict]:
    """All (s, d, mode) configurations of one family (families 'hint' has a single configuration)."""
    if family == "hint":
        return [_config(func, dom, f, family, 0, 0, "lazy")]
    if family == "gpoly":
        return [_config(func, dom, f, family, 0, d, m) for d in d_range for m in modes]
    return [_config(func, dom, f, family, s, d, m) for s in s_range for d in d_range for m in modes]


def build_from_config(cfg: dict):
    """Rebuild the Circuit from a serialisable config dict (keys not accepted by the builder are
    ignored, so a frontier entry can be passed directly)."""
    method = cfg["method"]
    builder = METHODS[method]
    params = inspect.signature(builder).parameters
    kwargs = {}
    for k, v in cfg.items():
        if k in params:
            kwargs[k] = v
    kwargs["dom"] = tuple(cfg["dom"])
    kwargs["f"] = cfg["f"]
    if "func" in params:
        kwargs["func"] = cfg["func"]
    else:
        kwargs.pop("func", None)
    return builder(**{k: v for k, v in kwargs.items() if k in params})


def evaluate_config(cfg: dict, backend: str = "r1cs", uh_coeffs: dict | None = None,
                    abort_above: float | None = None, metric: str = "mix") -> dict | None:
    """Build and measure one configuration on the Section 6 grid. Returns None when the
    configuration cannot be built (scale/overflow limits) or aborted above `abort_above`."""
    try:
        circ = build_from_config(cfg)
    except (ValueError, OverflowError):
        return None
    res = errors.measure(circ, abort_above=abort_above, metric=metric)
    if res["aborted"]:
        return None
    st = circ.stats()
    entry = dict(cfg)
    entry.update(
        cost=cost_of(circ, backend, uh_coeffs),
        max_mix_err=res["max_mix_err"],
        mix_err_bits=res["mix_err_bits"],
        max_abs_err=res["max_abs_err"],
        err_bits=res["err_bits"],
        max_rel_err=res["max_rel_err"],
        rel_err_bits=res["rel_err_bits"],
        r1cs=st["r1cs_predicted"],
        depth=st["depth_out"],
        n_mul=st["n_mul"],
        range_check_bits=st["range_check_bits"],
        lut_entries=st["lut_entries"],
        n_hints=st["n_hints"],
        n_trunc=st["op_counts"].get("trunc", 0),
        metric=metric,
    )
    return entry


# ---------------------------------------------------------------------------------------------
# Optimizer
# ---------------------------------------------------------------------------------------------

def optimize(func: str, dom, f: int, eps: float, backend: str = "r1cs", families=None,
             uh_coeffs: dict | None = None, s_range=range(0, 9), d_range=range(1, 13),
             modes=("naive", "lazy"), metric: str = "mix", verbose: bool = False):
    if metric not in METRIC_KEY:
        raise ValueError("metric must be 'mix' or 'abs'")
    key = METRIC_KEY[metric]
    if families is None:
        families = FAMILIES_BY_FUNC[func]
    evaluated: list[dict] = []
    for family in families:
        if family == "hint":
            combos = [(0, 0, "lazy")]
        else:
            combos = [(s, d, m) for s in s_range for d in d_range for m in modes]
        for s, d, mode in combos:
            try:
                est = _estimate(func, dom, f, family, s, d, metric)
            except ValueError:
                continue
            if est > 2 * eps:
                continue
            cfg = _config(func, dom, f, family, s, d, mode)
            entry = evaluate_config(cfg, backend, uh_coeffs, abort_above=eps, metric=metric)
            if entry is None or entry[key] > eps:
                continue
            entry["est_fit_err"] = est
            evaluated.append(entry)
            if verbose:
                print(entry["family"], s, d, mode, entry["cost"], entry[key])
    if not evaluated:
        raise RuntimeError(f"no configuration meets eps={eps} ({metric}) for {func}")
    best = min(evaluated, key=lambda e: (e["cost"], e[key]))
    frontier = []
    for e in sorted(evaluated, key=lambda e: (e["cost"], e[key])):
        if not frontier or e[key] < frontier[-1][key]:
            frontier.append(e)
    return best, frontier
