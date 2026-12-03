"""Evaluate the DeFi workload circuits (Task 4): W1 Balancer out-given-in, W2 Uniswap v3 sqrtPriceX96.

Writes (all under code/results/):
    workloads_accuracy.csv       one row per (workload, variant, setting, reference)
    workload_subfunc_search.csv  W1 sub-function (s, d) search: max_mix_err and R1CS for every config
    workload_w2_search.csv       W2 'ours' (s, d) search on a sample of ticks

Run from code/:  .venv/bin/python bench/workload_eval.py [--workers 12]

W1 trades replicate code/zkapprox/defi_refs.py exactly: one random.Random(20261203) stream, 2000 trades
for the 50/50 pool followed by 2000 trades for the 80/20 pool (balancer_error_report draws both from the
same generator). W2 ticks: the two sets of defi_refs.tick_error_report (20001 evenly spaced including
MIN/MAX, and -999..999).
"""
from __future__ import annotations

import argparse
import csv
import math
import random
import statistics
import sys
from fractions import Fraction
from multiprocessing import Pool
from pathlib import Path

import mpmath

CODE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CODE))

from zkapprox import defi_refs as dr  # noqa: E402
from zkapprox import errors  # noqa: E402
from zkapprox import workloads as wl  # noqa: E402
from zkapprox.ir import Circuit  # noqa: E402
from zkapprox.methods import build_exp_rr, build_ln_rr, build_pwp  # noqa: E402

RESULTS = CODE / "results"
TARGET_W1 = 2.0 ** -50
TARGET_W2 = 2.0 ** -90
SEARCH_S = range(0, 9)
SEARCH_D = range(1, 13)
W1_SEED = 20261203
W1_POOLS = [("50/50", 1, 1, 5 * 10**17, 5 * 10**17), ("80/20", 4, 1, 8 * 10**17, 2 * 10**17)]
# w = wi/wo = 0.25 (20/80 pool). Appended after the two pools above: the existing draws are unchanged.
W1_POOLS_ALL = W1_POOLS + [("20/80 (w=0.25)", 1, 4, 2 * 10**17, 8 * 10**17)]
CF_VAL_SEED = 1234
CF_VAL_N = 5000


# ---------------------------------------------------------------------------------------------
# W1 sub-function searches (standalone circuits, mixed metric on the narrow domain)
# ---------------------------------------------------------------------------------------------

SUB_KINDS = {
    "ln_pwp": ("ln", None),
    "ln_rr": ("ln", None),
    "exp_pwp_w1": ("exp", Fraction(1, 1)),
    "exp_pwp_w4": ("exp", Fraction(4, 1)),
    "exp_rr_w1": ("exp", Fraction(1, 1)),
    "exp_rr_w4": ("exp", Fraction(4, 1)),
}


def _sub_build(kind, s, d):
    f = wl.W1_F
    func, w = SUB_KINDS[kind]
    if func == "ln":
        dom = wl.W1_LN_DOM
    else:
        dom = wl.exp_domain_for_weight(w)
    if kind.startswith("ln_pwp") or kind.startswith("exp_pwp"):
        return build_pwp(func, dom, f, s=s, d=d, mode="lazy")
    if kind == "ln_rr":
        return build_ln_rr(dom, f, inner="pwp", s=s, d=d, mode="lazy")
    return build_exp_rr(dom, f, inner="pwp", s=s, d=d, mode="lazy")


def _sub_eval(args):
    kind, s, d = args
    try:
        c = _sub_build(kind, s, d)
    except (ValueError, OverflowError) as e:
        return dict(kind=kind, s=s, d=d, status=f"not buildable: {type(e).__name__}")
    try:
        res = errors.measure(c, metric="mix")
    except Exception as e:  # pragma: no cover - reported, not silenced
        return dict(kind=kind, s=s, d=d, status=f"evaluation failed: {type(e).__name__}: {e}")
    st = c.stats()
    return dict(kind=kind, s=s, d=d, status="ok", max_mix_err=res["max_mix_err"],
                mix_err_bits=res["mix_err_bits"], r1cs=st["r1cs_predicted"], depth=st["depth_out"],
                dom=c.meta["dom"])


def choose_sub(rows, kind):
    """Cheapest configuration meeting the 2^-50 mixed-error target, else the most accurate one."""
    ok = [r for r in rows if r["kind"] == kind and r["status"] == "ok"]
    meets = [r for r in ok if r["max_mix_err"] <= TARGET_W1]
    if meets:
        return min(meets, key=lambda r: (r["r1cs"], r["max_mix_err"])), True
    return min(ok, key=lambda r: r["max_mix_err"]), False


# ---------------------------------------------------------------------------------------------
# W1 evaluation
# ---------------------------------------------------------------------------------------------

def w1_trades():
    """Same draws as defi_refs.balancer_error_report: one generator, 50/50 then 80/20."""
    rng = random.Random(W1_SEED)
    out = {}
    for label, _wi, _wo, _rwi, _rwo in W1_POOLS_ALL:
        trades = []
        for _ in range(2000):
            Bi = rng.randint(10**18, 10**27)
            Bo = rng.randint(10**18, 10**27)
            Ai = rng.randint(1, dr.mul_down(Bi, dr._WM_MAX_IN_RATIO))
            trades.append((Bi, Bo, Ai))
        out[label] = trades
    return out


def _stats_vs(hat, ref):
    """Relative errors of integer outputs against a reference list (mp values)."""
    rels, rels_big, mixs, absw = [], [], [], []
    over = eq = neg = 0
    for h, r in zip(hat, ref):
        if h < 0:
            neg += 1
        if h > r:
            over += 1
        if h == r:
            eq += 1
        e = abs(mpmath.mpf(h) - r)
        absw.append(e)
        if r > 0:
            rel = e / r
            rels.append(rel)
            if r >= 10**15:
                rels_big.append(rel)
        mixs.append(e / max(mpmath.mpf(1), abs(r)))
    n = len(hat)
    rels_sorted = sorted(rels)
    return dict(
        n=n,
        max_rel=max(rels) if rels else None,
        median_rel=rels_sorted[len(rels_sorted) // 2] if rels_sorted else None,
        max_rel_big=max(rels_big) if rels_big else None,
        max_mix=max(mixs),
        max_abs=max(absw),
        frac_over=over / n,
        frac_eq=eq / n,
        n_neg=neg,
    )


def eval_w1(variants, subcfg):
    trades = w1_trades()
    rows = []
    for label, wi, wo, rwi, rwo in W1_POOLS:
        tr = trades[label]
        inputs = [{"Bi": Bi, "Bo": Bo, "Ai": Ai} for Bi, Bo, Ai in tr]
        exact = [dr.calc_out_given_in_exact(Bi, rwi, Bo, rwo, Ai) for Bi, Bo, Ai in tr]
        port = [dr.calc_out_given_in(Bi, rwi, Bo, rwo, Ai) for Bi, Bo, Ai in tr]
        # reference row: the Balancer port itself vs exact
        st = _stats_vs(port, exact)
        rows.append(_w1_row("balancer_port", label, "exact", st, None, None, "port of WeightedMath (defi_refs)"))
        for variant in variants:
            cfg = subcfg[label]
            if variant == "adaptive":
                c = wl.balancer_out_given_in("adaptive", wi, wo, ln_s=cfg["ln"]["s"], ln_d=cfg["ln"]["d"],
                                             exp_s=cfg["exp"]["s"], exp_d=cfg["exp"]["d"])
            elif variant == "generic_rr":
                c = wl.balancer_out_given_in("generic_rr", wi, wo, ln_s=cfg["ln_rr"]["s"],
                                             ln_d=cfg["ln_rr"]["d"], exp_s=cfg["exp_rr"]["s"],
                                             exp_d=cfg["exp_rr"]["d"])
            else:
                c = wl.balancer_out_given_in("lut", wi, wo, lut_s=12)
            outs = c.evaluate_many(inputs)  # raises ConstraintViolation on any violated constraint
            ao = [o["Ao"] for o in outs]
            st_ex = _stats_vs(ao, exact)
            st_pt = _stats_vs(ao, port)
            st_stats = c.stats()
            conf = c.meta
            desc = f"ln={conf.get('ln')}; exp={conf.get('exp')}" if variant != "lut" else "lut_s=12 (ln and exp)"
            rows.append(_w1_row(variant, label, "exact", st_ex, st_stats["r1cs_predicted"],
                                st_stats["depth_out"], desc))
            rows.append(_w1_row(variant, label, "balancer_port", st_pt, st_stats["r1cs_predicted"],
                                st_stats["depth_out"], desc))
    return rows


def _w1_row(variant, pool, ref, st, r1cs, depth, config):
    return dict(
        workload="W1_balancer_out_given_in", variant=variant, setting=f"pool {pool}, 2000 trades",
        reference=ref, n=st["n"],
        max_rel_err=_f(st["max_rel"]), median_rel_err=_f(st["median_rel"]),
        max_rel_err_out_ge_1e15=_f(st["max_rel_big"]),
        max_mix_err=_f(st["max_mix"]), max_abs_err=_f(st["max_abs"], "{:.6e}"),
        frac_over=f"{st['frac_over']:.4f}", frac_eq=f"{st['frac_eq']:.4f}", n_negative=st["n_neg"],
        r1cs_pred=r1cs if r1cs is not None else "", depth_out=depth if depth is not None else "",
        guard_max_rel="", config=config,
    )


def _f(v, fmt="{:.6e}"):
    if v is None:
        return ""
    return fmt.format(float(v))


# ---------------------------------------------------------------------------------------------
# W2 Uniswap v3
# ---------------------------------------------------------------------------------------------

def tick_sets():
    span = dr.MAX_TICK - dr.MIN_TICK
    evenly = sorted({dr.MIN_TICK + (i * span) // (20001 - 1) for i in range(20001)}
                    | {dr.MIN_TICK, dr.MAX_TICK})
    small = list(range(-999, 1000))
    return {"evenly_spaced_20001": evenly, "small_abs_lt_1000_1999": small}


def w2_sample():
    rng = random.Random(547)
    ext = [dr.MIN_TICK, dr.MIN_TICK + 1, -500000, -1, 0, 1, 1000, 500000, dr.MAX_TICK - 1, dr.MAX_TICK]
    return sorted(set(ext + [rng.randint(dr.MIN_TICK, dr.MAX_TICK) for _ in range(1500)]))


def w2_guard_rel(circ, ticks):
    outs = circ.evaluate_many([{"tick": t} for t in ticks])
    worst = mpmath.mpf(0)
    for t, o in zip(ticks, outs):
        ex = dr.sqrt_price_x96_exact(t)
        g = mpmath.mpf(o["guard"]) / mpmath.mpf(2) ** wl.UNI_GUARD_BITS
        worst = max(worst, abs(g - ex) / ex)
    return worst


def search_w2(sample):
    grid = [(s, d) for s in (0, 2, 4, 6, 8) for d in (3, 4, 5, 6, 8, 10, 12)]
    rows = []
    with mpmath.workdps(80):
        for s, d in grid:
            try:
                c = wl.uniswap_ours(s, d)
            except (ValueError, OverflowError) as e:
                rows.append(dict(s=s, d=d, status=f"not buildable: {type(e).__name__}"))
                continue
            worst = w2_guard_rel(c, sample)
            rows.append(dict(s=s, d=d, status="ok", r1cs=c.stats()["r1cs_predicted"],
                             depth=c.stats()["depth_out"], guard_max_rel=worst))
    return rows


def choose_w2(rows):
    ok = [r for r in rows if r["status"] == "ok"]
    meets = [r for r in ok if r["guard_max_rel"] <= TARGET_W2]
    if meets:
        return min(meets, key=lambda r: (r["r1cs"], r["guard_max_rel"])), True
    return min(ok, key=lambda r: r["guard_max_rel"]), False


def eval_w2(ours_cfg, sets):
    circ_ours = wl.uniswap_ours(ours_cfg["s"], ours_cfg["d"])
    circ_port = wl.uniswap_port()
    rows = []
    for setname, ticks in sets.items():
        exact = [dr.sqrt_price_x96_exact(t) for t in ticks]
        tm = [dr.get_sqrt_ratio_at_tick(t) for t in ticks]
        for variant, circ in (("ours", circ_ours), ("port", circ_port)):
            outs = circ.evaluate_many([{"tick": t} for t in ticks])
            y = [o["y"] for o in outs]
            st_ex = _stats_vs(y, exact)
            st_tm = _stats_vs(y, tm)
            guard_rel = ""
            if variant == "ours":
                gl = [o["guard"] for o in outs]
                gr = [abs(mpmath.mpf(g) / mpmath.mpf(2) ** wl.UNI_GUARD_BITS - e) / e
                      for g, e in zip(gl, exact)]
                guard_rel = _f(max(gr))
            st = circ.stats()
            cfg = (f"s={ours_cfg['s']} d={ours_cfg['d']} mode=naive g_out=16 guard_bits={wl.UNI_GUARD_BITS}"
                   if variant == "ours" else "TickMath bit-product at Q96, 20 bits, reciprocal by div_pow2")
            for ref, stt in (("exact_mpmath", st_ex), ("tickmath_python_port", st_tm)):
                rows.append(dict(
                    workload="W2_uniswap_sqrtprice", variant=variant, setting=setname,
                    reference=ref, n=stt["n"],
                    max_rel_err=_f(stt["max_rel"]), median_rel_err=_f(stt["median_rel"]),
                    max_rel_err_out_ge_1e15=_f(stt["max_rel_big"]),
                    max_mix_err=_f(stt["max_mix"]), max_abs_err=_f(stt["max_abs"], "{:.6e}"),
                    frac_over=f"{stt['frac_over']:.4f}", frac_eq=f"{stt['frac_eq']:.4f}",
                    n_negative=stt["n_neg"], r1cs_pred=st["r1cs_predicted"], depth_out=st["depth_out"],
                    guard_max_rel=guard_rel if ref == "exact_mpmath" else "", config=cfg,
                ))
    return rows


# ---------------------------------------------------------------------------------------------
# W1 cancellation-free variants (workloads.cancelfree_core; see the block comment there)
# ---------------------------------------------------------------------------------------------

CF_SEARCH_COLS = ["kind", "dom", "s", "d", "status", "max_mix_err", "r1cs_pred", "depth"]


def _cf_grid(Xlo: int, Xhi: int, s: int) -> list[int]:
    """Section 6 grid for a segment fit on [Xlo, Xhi): evenly spaced, random (seed 547), boundaries +/- 1."""
    rng = random.Random(547)
    pts = {Xlo + (i * (Xhi - 1 - Xlo)) // 4095 for i in range(4096)}
    pts |= {rng.randrange(Xlo, Xhi) for _ in range(4096)}
    if s > 0:
        n = (Xhi - Xlo - 1).bit_length()
        w = n - s
        for i in range(1 << s):
            b = Xlo + (i << w)
            pts |= {x for x in (b - 1, b, b + 1) if Xlo <= x < Xhi}
    return sorted(pts)


def _cf_sub_build(kind: str, dom, s: int, d: int):
    """Standalone L(u) ('L') or H(v) ('H') piecewise-polynomial circuit at scale CF_FU -> CF_FL / CF_FH."""
    from zkapprox.methods import _xrange, pwp_core
    c = Circuit(f"cf_{kind}")
    Xlo, Xhi = _xrange(dom, wl.CF_FU)
    if kind == "L":
        X = c.input("u", Xlo, Xhi - 1)
        y = pwp_core(c, X, wl.L_ref, dom, wl.CF_FU, wl.CF_FL, s, d, "lazy", 8)
    else:
        X = c.input("v", Xlo, Xhi - 1)
        y = pwp_core(c, X, wl.H_ref, dom, wl.CF_FU, wl.CF_FH, s, d, "lazy", 8)
    c.output("y", y)
    return c, Xlo, Xhi


def _cf_sub_eval(args):
    kind, dname, dom, s, d = args
    try:
        c, Xlo, Xhi = _cf_sub_build(kind, dom, s, d)
    except (ValueError, OverflowError) as e:
        return dict(kind=kind, dom=dname, s=s, d=d, status=f"not buildable: {type(e).__name__}")
    pts = _cf_grid(Xlo, Xhi, s)
    try:
        outs = c.evaluate_many([{("u" if kind == "L" else "v"): X} for X in pts])
    except Exception as e:  # reported, not silenced
        return dict(kind=kind, dom=dname, s=s, d=d, status=f"evaluation failed: {type(e).__name__}")
    ref = wl.L_ref if kind == "L" else wl.H_ref
    f_out = wl.CF_FL if kind == "L" else wl.CF_FH
    worst = mpmath.mpf(0)
    with mpmath.workdps(80):
        for X, o in zip(pts, outs):
            fx = ref(mpmath.mpf(X) / 2 ** wl.CF_FU)
            e = abs(mpmath.mpf(o["y"]) / 2 ** f_out - fx) / max(mpmath.mpf(1), abs(fx))
            worst = max(worst, e)
    st = c.stats()
    return dict(kind=kind, dom=dname, s=s, d=d, status="ok", max_mix=float(worst),
                r1cs=st["r1cs_predicted"], depth=st["depth_out"])


def cf_sub_search(workers: int):
    """L and H (s, d) search (s in 0..8, d in 1..12) against the 2^-56 mixed-error target.

    Returns the cheapest configuration meeting the target for L and for each H domain (pool)."""
    jobs = [("L", "u[0,3/13]", wl.cf_L_domain(), s, d) for s in SEARCH_S for d in SEARCH_D]
    for label, wi, wo, _rwi, _rwo in W1_POOLS_ALL:
        jobs += [("H", label, wl.cf_H_domain(Fraction(wi, wo)), s, d) for s in SEARCH_S for d in SEARCH_D]
    with Pool(workers) as pool:
        rows = pool.map(_cf_sub_eval, jobs, chunksize=4)
    with open(RESULTS / "workload_cancelfree_search.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(CF_SEARCH_COLS)
        for r in rows:
            ok = r["status"] == "ok"
            w.writerow([r["kind"], r["dom"], r["s"], r["d"], r["status"],
                        f"{r['max_mix']:.6e}" if ok else "", r.get("r1cs", "") if ok else "",
                        r.get("depth", "") if ok else ""])
    choice = {}
    for key in [("L", "u[0,3/13]")] + [("H", lab) for lab, *_ in W1_POOLS_ALL]:
        ok = [r for r in rows if (r["kind"], r["dom"]) == key and r["status"] == "ok"]
        meets = [r for r in ok if r["max_mix"] <= wl.CF_TARGET]
        if not meets:
            raise RuntimeError(f"no {key} configuration meets 2^-56")
        best = min(meets, key=lambda r: (r["r1cs"], r["max_mix"]))
        choice[key] = best
        print(f"cancelfree sub {key}: s={best['s']} d={best['d']} r1cs={best['r1cs']} "
              f"max_abs={best['max_mix']:.3e}", flush=True)
    return choice


def cf_trades_validation():
    """Validation set (seed 1234): CF_VAL_N random trades per pool plus edge cases, per pool."""
    rng = random.Random(CF_VAL_SEED)
    out = {}
    edge = []
    for Bi in (10**18, 5 * 10**26, 10**27):
        amax = dr.mul_down(Bi, dr._WM_MAX_IN_RATIO)
        for Ai in (1, 2, 10**6, Bi // 10**9, Bi // 1000, amax - 1, amax):
            for Bo in (10**18, 10**27):
                edge.append((Bi, Bo, Ai))
    for label, *_ in W1_POOLS_ALL:
        trades = []
        for _ in range(CF_VAL_N):
            Bi = rng.randint(10**18, 10**27)
            Bo = rng.randint(10**18, 10**27)
            Ai = rng.randint(1, dr.mul_down(Bi, dr._WM_MAX_IN_RATIO))
            trades.append((Bi, Bo, Ai))
        out[label] = trades + edge
    return out


def _cf_stats(circuit, trades, rwi, rwo):
    inputs = [{"Bi": Bi, "Bo": Bo, "Ai": Ai} for Bi, Bo, Ai in trades]
    exact = [dr.calc_out_given_in_exact(Bi, rwi, Bo, rwo, Ai) for Bi, Bo, Ai in trades]
    port = [dr.calc_out_given_in(Bi, rwi, Bo, rwo, Ai) for Bi, Bo, Ai in trades]
    ao = [o["Ao"] for o in circuit.evaluate_many(inputs)]  # raises ConstraintViolation on failure
    return ao, _stats_vs(ao, exact), _stats_vs(ao, port), exact, port


def cf_build(choice, delta_num):
    """Circuits for every pool: returns {(variant, label): circuit}."""
    out = {}
    for label, wi, wo, rwi, rwo in W1_POOLS_ALL:
        Lr = choice[("L", "u[0,3/13]")]
        Hr = choice[("H", label)]
        cfg = dict(L_cfg=(Lr["s"], Lr["d"]), H_cfg=(Hr["s"], Hr["d"]))
        out[("cancelfree", label)] = wl.balancer_cancelfree(wi, wo, **cfg)
        if delta_num is not None:
            out[("cancelfree_safe", label)] = wl.balancer_cancelfree(wi, wo, delta_num=delta_num, **cfg)
    return out


def cf_delta(circ_by_pool, val):
    """delta = 4 x max relative error of the cancel-free circuit over the validation set (outputs >= 1e15 wei).

    The relative error of tiny outputs is dominated by the integer floor and is not a relative quantity,
    so it is excluded from delta; the overpay check below covers every validation trade."""
    max_big = 0.0
    for label, wi, wo, rwi, rwo in W1_POOLS_ALL:
        _ao, st_ex, _pt, _ex, _p = _cf_stats(circ_by_pool[label], val[label], rwi, rwo)
        max_big = max(max_big, float(st_ex["max_rel_big"]))
        print(f"validation cancelfree {label}: n={st_ex['n']} max_rel(exact>=1e15)={float(st_ex['max_rel_big']):.6e} "
              f"max_rel(all)={float(st_ex['max_rel']):.6e} frac_over={st_ex['frac_over']:.4f}", flush=True)
    delta = 4.0 * max_big
    delta_num = math.ceil(delta * 2 ** wl.CF_DELTA_BITS)
    return max_big, delta, delta_num, delta_num / 2 ** wl.CF_DELTA_BITS


def cf_check_safe(circ_by_pool, val):
    """Safe variant on the validation set: every trade must satisfy Ao_safe <= exact (overpay count 0)."""
    for label, wi, wo, rwi, rwo in W1_POOLS_ALL:
        ao, st_ex, _pt, _ex, _p = _cf_stats(circ_by_pool[label], val[label], rwi, rwo)
        print(f"validation cancelfree_safe {label}: n={st_ex['n']} overpay={st_ex['frac_over']:.6f} "
              f"max_rel(exact>=1e15)={float(st_ex['max_rel_big']):.6e}", flush=True)
        if st_ex["frac_over"] != 0:
            raise RuntimeError(f"cancelfree_safe overpays on the validation set ({label}); delta is too small")


def cf_rows(circs, choice, delta_eff):
    """Test-set rows (2000 trades per pool, the existing draws) for both cancel-free variants."""
    trades = w1_trades()
    rows = []
    for label, wi, wo, rwi, rwo in W1_POOLS_ALL:
        tr = trades[label]
        Lr = choice[("L", "u[0,3/13]")]
        Hr = choice[("H", label)]
        cfg_txt = (f"L: s={Lr['s']} d={Lr['d']} (fit max abs {Lr['max_mix']:.2e}); "
                   f"H: s={Hr['s']} d={Hr['d']} (max abs {Hr['max_mix']:.2e}); FU={wl.CF_FU} FL={wl.CF_FL} "
                   f"FH={wl.CF_FH}; lazy")
        for variant in CF_VARIANTS:
            c = circs[(variant, label)]
            ao, st_ex, st_pt, exact, port = _cf_stats(c, tr, rwi, rwo)
            st = c.stats()
            d_txt = f"{delta_eff:.6e}" if variant == "cancelfree_safe" else ""
            desc = cfg_txt + ("; safe: Ao - ceil(delta Ao)" if variant == "cancelfree_safe" else "")
            rows.append(_cf_row(variant, label, "exact", st_ex, st["r1cs_predicted"], st["depth_out"], desc, d_txt))
            rows.append(_cf_row(variant, label, "balancer_port", st_pt, st["r1cs_predicted"], st["depth_out"],
                                desc, d_txt))
        # Balancer port itself, for the pool that the existing rows do not cover
        if label not in {p[0] for p in W1_POOLS}:
            rows.append(_w1_row("balancer_port", label, "exact", _stats_vs(port, exact), None, None,
                                "port of WeightedMath (defi_refs)"))
    return rows


def _cf_row(variant, pool, ref, st, r1cs, depth, config, delta):
    row = _w1_row(variant, pool, ref, st, r1cs, depth, config)
    row["delta"] = delta
    return row


# ---------------------------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------------------------

ACC_COLS = ["workload", "variant", "setting", "reference", "n", "max_rel_err", "median_rel_err",
            "max_rel_err_out_ge_1e15", "max_mix_err", "max_abs_err", "frac_over", "frac_eq", "n_negative",
            "r1cs_pred", "depth_out", "guard_max_rel", "config", "delta"]
CF_VARIANTS = ("cancelfree", "cancelfree_safe")


def main_cancelfree(workers: int):
    """Append-only: searches L/H, derives delta on the validation set, and replaces only the
    cancelfree / cancelfree_safe rows of workloads_accuracy.csv (the other rows are kept as they are)."""
    choice = cf_sub_search(workers)
    # the constants in workloads.py record the first run; a rerun must select the same configurations
    for label, wi, wo, _rwi, _rwo in W1_POOLS_ALL:
        Hr = choice[("H", label)]
        if wl.CF_H_CFG.get(label) is not None:
            assert (Hr["s"], Hr["d"]) == wl.CF_H_CFG[label], (label, Hr["s"], Hr["d"])
    Lr = choice[("L", "u[0,3/13]")]
    if wl.CF_L_CFG is not None:
        assert (Lr["s"], Lr["d"]) == wl.CF_L_CFG
    val = cf_trades_validation()
    circ_cf = cf_build(choice, None)
    circ_cf = {label: circ_cf[("cancelfree", label)] for label, *_ in W1_POOLS_ALL}
    max_big, delta, delta_num, delta_eff = cf_delta(circ_cf, val)
    if wl.CF_DELTA_NUM is not None:
        assert delta_num == wl.CF_DELTA_NUM, (delta_num, wl.CF_DELTA_NUM)
    circs = cf_build(choice, delta_num)
    cf_check_safe({label: circs[("cancelfree_safe", label)] for label, *_ in W1_POOLS_ALL}, val)
    new_rows = cf_rows(circs, choice, delta_eff)
    path = RESULTS / "workloads_accuracy.csv"
    with open(path, newline="") as fh:
        # drop the rows this flow writes (cancel-free variants and the 20/80 pool's port row) and keep the rest
        old = [r for r in csv.DictReader(fh)
               if r["variant"] not in CF_VARIANTS and not r["setting"].startswith("pool 20/80 (w=0.25)")]
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=ACC_COLS)
        w.writeheader()
        for r in old:
            w.writerow({k: r.get(k, "") for k in ACC_COLS})
        for r in new_rows:
            w.writerow({k: r.get(k, "") for k in ACC_COLS})
    print(f"cancelfree: wrote {len(new_rows)} rows; kept {len(old)} existing rows", flush=True)


# ---------------------------------------------------------------------------------------------
# W3 Black-Scholes (workloads.bs_circuit): sub-function search and accuracy on random + edge inputs
# ---------------------------------------------------------------------------------------------

BS_KINDS = ("ln_pwp", "ln_rr", "exp_pwp", "exp_rr", "phi_pwp", "phi_logistic")
BS_SEARCH_COLS = ["kind", "s", "d", "status", "max_mix_err", "r1cs_pred", "depth"]


def _phi_grid(s: int) -> list[int]:
    """Section 6 style grid on the signed Phi domain [-2^53, 2^53): evenly spaced, random (seed 547),
    and +/-1 around the segment breakpoints of the symmetric fold."""
    half = 1 << (wl.W3_F + 5)
    rng = random.Random(547)
    pts = {-half + (i * (2 * half - 1)) // 4095 for i in range(4096)}
    pts |= {rng.randrange(-half, half) for _ in range(4096)}
    if s > 0:
        w = (half.bit_length() - 1) - s
        for i in range(1, 1 << s):
            b = i << w
            pts |= {x for x in (b - 1, b, b + 1, -b - 1, -b, -b + 1) if -half <= x < half}
    return sorted(pts)


def _bs_sub_build(kind: str, s: int, d: int):
    from zkapprox.methods import _xrange, pwp_core, exp_rr_core, ln_rr_core, sym_fold_core
    f = wl.W3_F
    c = Circuit(f"bs_{kind}_s{s}_d{d}")
    if kind in ("ln_pwp", "ln_rr"):
        lo, hi = _xrange(wl.W3_LN_DOM, f)
        X = c.input("u", lo, hi - 1)
        if kind == "ln_pwp":
            y = pwp_core(c, X, "ln", wl.W3_LN_DOM, f, f, s, d, "lazy", 8)
        else:
            y = ln_rr_core(c, X, f, f, inner="pwp", s=s, d=d, mode="lazy", g=8)
    elif kind in ("exp_pwp", "exp_rr"):
        lo, hi = _xrange(wl.W3_EXP_DOM, f)
        X = c.input("u", lo, hi - 1)
        if kind == "exp_pwp":
            y = pwp_core(c, X, "exp", wl.W3_EXP_DOM, f, f, s, d, "lazy", 8)
        else:
            y = exp_rr_core(c, X, f, f, inner="pwp", s=s, d=d, mode="lazy", g=8)
    else:
        half = 1 << (f + 5)
        X = c.input("u", -half, half - 1)
        fn = wl.phi_ref if kind == "phi_pwp" else wl.logistic_ref
        y = sym_fold_core(c, X, fn, wl.W3_PHI_A, f, s, d, "lazy", 8)
    c.output("y", y)
    return c


def _bs_sub_ref(kind: str, x):
    if kind in ("ln_pwp", "ln_rr"):
        return mpmath.log(x)
    if kind in ("exp_pwp", "exp_rr"):
        return mpmath.exp(x)
    if kind == "phi_pwp":
        return wl.phi_ref(x)
    return wl.logistic_ref(x)


def _bs_sub_eval(args):
    kind, s, d = args
    f = wl.W3_F
    try:
        c = _bs_sub_build(kind, s, d)
    except (ValueError, OverflowError) as e:
        return dict(kind=kind, s=s, d=d, status=f"not buildable: {type(e).__name__}")
    if kind.startswith("phi"):
        pts = _phi_grid(s)
    else:
        from zkapprox.methods import _xrange
        lo, hi = _xrange(wl.W3_LN_DOM if kind.startswith("ln") else wl.W3_EXP_DOM, f)
        pts = _cf_grid(lo, hi, s)
    outs = c.evaluate_many([{"u": X} for X in pts])
    worst = mpmath.mpf(0)
    with mpmath.workdps(80):
        for X, o in zip(pts, outs):
            x = mpmath.mpf(X) / mpmath.mpf(2) ** f
            fx = _bs_sub_ref(kind, x)
            e = abs(mpmath.mpf(o["y"]) / mpmath.mpf(2) ** f - fx) / max(mpmath.mpf(1), abs(fx))
            worst = max(worst, e)
    st = c.stats()
    return dict(kind=kind, s=s, d=d, status="ok", max_mix=float(worst), r1cs=st["r1cs_predicted"],
                depth=st["depth_out"])


def bs_sub_search(workers: int) -> dict:
    """(s, d) search for each W3 sub-function (s in 0..8, d in 1..12) against the 2^-40 mixed-error target.
    Cheapest configuration meeting the target; otherwise the most accurate one (flagged)."""
    jobs = [(k, s, d) for k in BS_KINDS for s in SEARCH_S for d in SEARCH_D]
    with Pool(workers) as pool:
        rows = pool.map(_bs_sub_eval, jobs, chunksize=4)
    with open(RESULTS / "workload_bs_subfunc_search.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(BS_SEARCH_COLS)
        for r in rows:
            ok = r["status"] == "ok"
            w.writerow([r["kind"], r["s"], r["d"], r["status"],
                        f"{r['max_mix']:.6e}" if ok else "", r.get("r1cs", "") if ok else "",
                        r.get("depth", "") if ok else ""])
    choice = {}
    for k in BS_KINDS:
        ok = [r for r in rows if r["kind"] == k and r["status"] == "ok"]
        meets = [r for r in ok if r["max_mix"] <= wl.W3_ACC_TARGET]
        if meets:
            best, flag = min(meets, key=lambda r: (r["r1cs"], r["max_mix"])), True
        else:
            best, flag = min(ok, key=lambda r: r["max_mix"]), False
        choice[k] = (best, flag)
        print(f"W3 sub {k}: s={best['s']} d={best['d']} r1cs={best['r1cs']} max_mix={best['max_mix']:.3e} "
              f"meets_2^-40={flag}", flush=True)
    return choice


def _bs_stats(hat, exact, S_list):
    """Errors of C_hat (integers, scale W3_F) against exact BS prices (mp), normalised by spot."""
    norms, abss = [], []
    over = neg = 0
    with mpmath.workdps(50):
        for h, ex, S in zip(hat, exact, S_list):
            chat = mpmath.mpf(h) / mpmath.mpf(2) ** wl.W3_F
            e = abs(chat - ex)
            abss.append(e)
            norms.append(e / S)
            if chat > ex:
                over += 1
            if h < 0:
                neg += 1
    norms_sorted = sorted(norms)
    n = len(hat)
    return dict(n=n, max_norm=max(norms), median_norm=norms_sorted[n // 2], max_abs=max(abss),
                frac_over=over / n, n_neg=neg)


def _as26217_phi(x: float) -> float:
    """Zelen & Severo / A&S 26.2.17 normal cdf (float64), error < 7.5e-8. Constants b0..b5 as quoted by
    the Wikipedia 'Normal distribution' article (citing A&S); the A&S page itself is an image."""
    import math
    b0, b1, b2, b3, b4, b5 = 0.2316419, 0.319381530, -0.356563782, 1.781477937, -1.821255978, 1.330274429
    if x < 0:
        return 1.0 - _as26217_phi(-x)
    t = 1.0 / (1.0 + b0 * x)
    pdf = math.exp(-x * x / 2) / math.sqrt(2 * math.pi)
    return 1.0 - pdf * (b1 * t + b2 * t ** 2 + b3 * t ** 3 + b4 * t ** 4 + b5 * t ** 5)


def _as26217_price(S, K, sig, T, r) -> float:
    import math
    f = 2.0 ** wl.W3_F
    sg, Tf, rf = sig / f, T / f, r / f
    sT = sg * math.sqrt(Tf)
    d1 = (math.log(S / K) + (rf + sg * sg / 2) * Tf) / sT
    d2 = d1 - sT
    return S * _as26217_phi(d1) - K * math.exp(-rf * Tf) * _as26217_phi(d2)


def bs_eval_rows(choice: dict) -> list[dict]:
    """Accuracy rows for the four W3 variants on 2000 random inputs (seed 547) and the edge cases."""
    ln_p = choice["ln_pwp"][0]
    exp_p = choice["exp_pwp"][0]
    ln_r = choice["ln_rr"][0]
    exp_r = choice["exp_rr"][0]
    phi_p = choice["phi_pwp"][0]
    phi_l = choice["phi_logistic"][0]
    pk = lambda r: (r["s"], r["d"])  # noqa: E731
    circs = {
        "adaptive": (wl.bs_circuit("adaptive", ln=pk(ln_p), exp=pk(exp_p), phi=pk(phi_p)),
                     f"ln pwp s={ln_p['s']} d={ln_p['d']}; exp pwp s={exp_p['s']} d={exp_p['d']}; "
                     f"Phi sym-fold pwp s={phi_p['s']} d={phi_p['d']}; lazy"),
        "generic_rr": (wl.bs_circuit("generic_rr", ln=pk(ln_r), exp=pk(exp_r), phi=pk(phi_p)),
                       f"ln_rr pwp s={ln_r['s']} d={ln_r['d']}; exp_rr pwp s={exp_r['s']} d={exp_r['d']}; "
                       f"Phi as adaptive; lazy"),
        "lut_phi": (wl.bs_circuit("lut_phi", ln=pk(ln_p), exp=pk(exp_p), phi=pk(phi_p), lut_s=10),
                    f"ln/exp as adaptive; Phi lookup s=10 in the symmetric fold"),
        "logistic_phi": (wl.bs_circuit("logistic_phi", ln=pk(ln_p), exp=pk(exp_p), phi=pk(phi_l)),
                         f"ln/exp as adaptive; Phi ~ logistic(1.702 x) sym-fold pwp s={phi_l['s']} d={phi_l['d']}"),
    }
    rng = random.Random(547)
    rand = [wl.bs_draw(rng) for _ in range(2000)]
    edge = wl.bs_edge_cases()
    sets = {"random_2000_seed547": rand, "edge_cases": edge}
    rows = []
    for setname, inputs in sets.items():
        exact = [wl.bs_reference(x["S"], x["K"], x["sigma"], x["T"], x["r"]) for x in inputs]
        S_list = [x["S"] for x in inputs]
        for variant, (c, desc) in circs.items():
            outs = c.evaluate_many([dict(x) for x in inputs])  # raises ConstraintViolation on failure
            hat = [o["C"] for o in outs]
            st = _bs_stats(hat, exact, S_list)
            st_c = c.stats()
            rows.append(_bs_row(variant, setname, st, st_c["r1cs_predicted"], st_c["depth_out"], desc))
        as_hat = [_as26217_price(x["S"], x["K"], x["sigma"], x["T"], x["r"]) for x in inputs]
        with mpmath.workdps(50):
            as_chat = [mpmath.mpf(v) for v in as_hat]
        st = _bs_stats_float(as_chat, exact, S_list)
        rows.append(_bs_row("as26217_float64", setname, st, "", "",
                            "non-ZK reference: Zelen-Severo 26.2.17 normal cdf in float64 with d1, d2 from exact inputs"))
    return rows


def _bs_stats_float(chat_list, exact, S_list):
    """As _bs_stats for prices already given as mp values (no 2^-f scaling)."""
    norms, abss = [], []
    over = neg = 0
    with mpmath.workdps(50):
        for chat, ex, S in zip(chat_list, exact, S_list):
            e = abs(chat - ex)
            abss.append(e)
            norms.append(e / S)
            if chat > ex:
                over += 1
            if chat < 0:
                neg += 1
    ns = sorted(norms)
    n = len(chat_list)
    return dict(n=n, max_norm=max(norms), median_norm=ns[n // 2], max_abs=max(abss), frac_over=over / n, n_neg=neg)


def _bs_row(variant, setname, st, r1cs, depth, config):
    ref = "exact_mpmath_bs50" if variant != "as26217_float64" else "exact_mpmath_bs50"
    return dict(
        workload="W3_blackscholes", variant=variant, setting=setname, reference=ref, n=st["n"],
        max_rel_err=_f(st["max_norm"]), median_rel_err=_f(st["median_norm"]),
        max_rel_err_out_ge_1e15="", max_mix_err="", max_abs_err=_f(st["max_abs"], "{:.6e}"),
        frac_over=f"{st['frac_over']:.4f}", frac_eq="", n_negative=st["n_neg"],
        r1cs_pred=r1cs, depth_out=depth, guard_max_rel="",
        config=("error columns: max_rel_err = max |C_hat - C|/S (spot-normalised); max_abs_err in price units; "
                + config),
        delta="",
    )


def main_bs(workers: int):
    """Append-only: searches the W3 sub-functions and replaces only the W3 rows of workloads_accuracy.csv."""
    choice = bs_sub_search(workers)
    rows = bs_eval_rows(choice)
    path = RESULTS / "workloads_accuracy.csv"
    with open(path, newline="") as fh:
        old = [r for r in csv.DictReader(fh) if r["workload"] != "W3_blackscholes"]
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=ACC_COLS)
        w.writeheader()
        for r in old:
            w.writerow({k: r.get(k, "") for k in ACC_COLS})
        for r in rows:
            w.writerow({k: r.get(k, "") for k in ACC_COLS})
    print(f"bs: wrote {len(rows)} rows; kept {len(old)} existing rows", flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=12)
    ap.add_argument("--only-bs", action="store_true",
                    help="run only the W3 Black-Scholes sub-function search and accuracy; replaces the W3 rows")
    ap.add_argument("--only-cancelfree", action="store_true",
                    help="run only the W1 cancel-free variants and replace their rows in workloads_accuracy.csv")
    args = ap.parse_args()
    RESULTS.mkdir(exist_ok=True)
    mpmath.mp.dps = 80
    if args.only_cancelfree:
        main_cancelfree(args.workers)
        return
    if args.only_bs:
        main_bs(args.workers)
        return

    # ---- W1 sub-function searches
    jobs = [(k, s, d) for k in SUB_KINDS for s in SEARCH_S for d in SEARCH_D]
    with Pool(args.workers) as pool:
        sub_rows = pool.map(_sub_eval, jobs, chunksize=4)
    with open(RESULTS / "workload_subfunc_search.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["kind", "domain_lo", "domain_hi", "s", "d", "status", "max_mix_err", "mix_err_bits", "r1cs_pred",
                    "depth"])
        for r in sub_rows:
            dom = r.get("dom", ["", ""])
            w.writerow([r["kind"], dom[0], dom[1], r["s"], r["d"], r["status"],
                        f"{r['max_mix_err']:.6e}" if r["status"] == "ok" else "",
                        f"{r['mix_err_bits']:.4f}" if r["status"] == "ok" else "",
                        r.get("r1cs", ""), r.get("depth", "")])
    picks = {}
    for kind in SUB_KINDS:
        picks[kind] = choose_sub(sub_rows, kind)
        r, met = picks[kind]
        print(f"{kind}: s={r['s']} d={r['d']} r1cs={r['r1cs']} max_mix={r['max_mix_err']:.3e} "
              f"meets_2^-50={met}", flush=True)
    subcfg = {
        "50/50": dict(ln=picks["ln_pwp"][0], exp=picks["exp_pwp_w1"][0],
                      ln_rr=picks["ln_rr"][0], exp_rr=picks["exp_rr_w1"][0]),
        "80/20": dict(ln=picks["ln_pwp"][0], exp=picks["exp_pwp_w4"][0],
                      ln_rr=picks["ln_rr"][0], exp_rr=picks["exp_rr_w4"][0]),
    }
    rows = eval_w1(["adaptive", "generic_rr", "lut"], subcfg)  # the W1 rows of the first run
    print("W1 done", flush=True)

    # ---- W2
    sample = w2_sample()
    s_rows = search_w2(sample)
    with open(RESULTS / "workload_w2_search.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["s", "d", "status", "r1cs_pred", "depth", "guard_max_rel_sample", "guard_log2"])
        for r in s_rows:
            if r["status"] == "ok":
                w.writerow([r["s"], r["d"], "ok", r["r1cs"], r["depth"], f"{r['guard_max_rel']:.6e}",
                            f"{float(mpmath.log(r['guard_max_rel'], 2)):.2f}"])
            else:
                w.writerow([r["s"], r["d"], r["status"], "", "", "", ""])
    best, met = choose_w2(s_rows)
    print(f"W2 ours: s={best['s']} d={best['d']} r1cs={best['r1cs']} sample guard rel "
          f"{float(best['guard_max_rel']):.3e} meets_2^-90={met}", flush=True)
    rows += eval_w2({"s": best["s"], "d": best["d"]}, tick_sets())
    print("W2 done", flush=True)

    with open(RESULTS / "workloads_accuracy.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=ACC_COLS)
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in ACC_COLS})
    print(f"wrote {len(rows)} rows", flush=True)


if __name__ == "__main__":
    main()
