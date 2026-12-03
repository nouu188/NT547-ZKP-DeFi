#!/usr/bin/env python3
"""Publication figures for the NT547 paper (IEEE single column) and the Beamer deck.

Reads ONLY code/results/*.csv. Writes vector PDFs:
  paper/figures/fig_*.pdf          (3.5 in wide, fonts >= 8 pt at final size)
  slides/figures/slide_fig_*.pdf   (6.0 in wide, fonts >= 16 pt, thicker lines)

Colour convention (Okabe-Ito, colour-blind safe, identical on every figure):
  R1CS / Groth16 = blue, UltraHonk = vermillion. Method/family is encoded by
  marker shape and line style, never by colour alone.

Run: code/.venv/bin/python code/plots/make_figures.py
"""
import csv
import json
import math
import pathlib
import re
from collections import OrderedDict

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import matplotlib.ticker  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent.parent
RESULTS = ROOT / "code" / "results"
PAPER_OUT = ROOT / "paper" / "figures"
SLIDE_OUT = ROOT / "slides" / "figures"
REPORT_OUT = ROOT / "report" / "figures"  # paper-size copies used by the report

# ---------------------------------------------------------------- palette
OI = {
    "black": "#000000", "orange": "#E69F00", "sky": "#56B4E9", "green": "#009E73",
    "yellow": "#F0E442", "blue": "#0072B2", "vermillion": "#D55E00",
    "purple": "#CC79A7", "grey": "#8C8C8C",
}
BACKENDS = ["R1CS", "UltraHonk"]
BACKEND_COLOUR = {"R1CS": OI["blue"], "UltraHonk": OI["vermillion"]}
BACKEND_LABEL = {"R1CS": "R1CS constraints (Groth16)", "UltraHonk": "UltraHonk gates"}
TARGET_BITS = 20  # eps = 2^-20

STYLES = {
    "paper": dict(font=8, lw=1.0, ms=3.2, axes_lw=0.6, scatter_s=9, star_ms=7),
    "slide": dict(font=16, lw=2.6, ms=9, axes_lw=1.4, scatter_s=46, star_ms=20),
}
STYLES["paper_col"] = STYLES["paper"]  # single-column paper figure (3.5 in), same font sizes


def apply_style(kind):
    s = STYLES[kind]
    plt.rcParams.update({
        "font.family": "DejaVu Sans",
        "font.size": s["font"],
        "axes.labelsize": s["font"],
        "axes.titlesize": s["font"],
        "xtick.labelsize": s["font"],
        "ytick.labelsize": s["font"],
        "legend.fontsize": s["font"],
        "axes.linewidth": s["axes_lw"],
        "xtick.major.width": s["axes_lw"],
        "ytick.major.width": s["axes_lw"],
        "lines.linewidth": s["lw"],
        "lines.markersize": s["ms"],
        "axes.spines.top": False,
        "axes.spines.right": False,
        "legend.frameon": False,
        "mathtext.default": "regular",
        "pdf.fonttype": 42,
        "savefig.dpi": 300,
    })


# ---------------------------------------------------------------- helpers
def read(name):
    with open(RESULTS / name, newline="") as fh:
        return list(csv.DictReader(fh))


def num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def pareto_front(points):
    """Non-dominated set when accuracy is maximised and cost minimised.

    points: iterable of (acc, cost). Returns the frontier sorted by accuracy.
    """
    front, best = [], -math.inf
    for acc, cost in sorted(points, key=lambda p: (p[1], -p[0])):
        if acc > best:
            front.append((acc, cost))
            best = acc
    return sorted(front)


def set_common(ax, kind):
    ax.tick_params(length=3 if kind == "paper" else 5, pad=2)
    ax.grid(axis="y", color="0.9", lw=0.5, zorder=0)
    ax.set_axisbelow(True)


# ---------------------------------------------------------------- figure 1
FAMILY_STYLE = OrderedDict([
    ("exp pwp", dict(marker="o", ls="-", label="exp pwp")),
    ("sigmoid sym+pwp", dict(marker="s", ls="--", label="sigmoid sym+pwp")),
    ("exp rr+pwp", dict(marker="^", ls=":", label="exp rr+pwp")),
])


def fig_pareto(kind):
    s = STYLES[kind]
    e2 = read("bench_e2.csv")
    sel = read("e2_selection.csv")

    pts, seen = [], set()
    for r in e2:
        if r["id"] in seen or r["status"] != "ok":
            continue
        seen.add(r["id"])
        err = num(r["max_mix_err"])
        if r["family"] not in FAMILY_STYLE or not err or err <= 0:
            continue
        pts.append(dict(
            id=r["id"], fam=r["family"], acc=-math.log2(err),
            R1CS=num(r["circom_constraints"]), UltraHonk=num(r["uh_gates"]),
            params=json.loads(r["params"]),
        ))
    print(f"[fig_pareto] {len(pts)} unique grid points from bench_e2.csv")

    figsize = (3.5, 4.9) if kind == "paper" else (6.0, 3.9)
    if kind == "paper":
        fig, axes = plt.subplots(2, 1, figsize=figsize, sharex=True)
    else:
        fig, axes = plt.subplots(1, 2, figsize=figsize)

    titles = {"R1CS": "R1CS (Groth16)", "UltraHonk": "UltraHonk"}
    ylabels = {"R1CS": "constraints", "UltraHonk": "gates"}
    for ax, backend in zip(axes, BACKENDS):
        col = BACKEND_COLOUR[backend]
        valid = [p for p in pts if p[backend] is not None]
        for fam, fs in FAMILY_STYLE.items():
            fp = [p for p in valid if p["fam"] == fam]
            ax.scatter([p["acc"] for p in fp], [p[backend] for p in fp],
                       s=s["scatter_s"], marker=fs["marker"], color=col, alpha=0.22,
                       linewidths=0, zorder=2)
            front = pareto_front([(p["acc"], p[backend]) for p in fp])
            ax.plot([a for a, _ in front], [c for _, c in front], ls=fs["ls"], color=col,
                    lw=s["lw"], zorder=3)
            ax.plot([a for a, _ in front], [c for _, c in front], ls="none",
                    marker=fs["marker"], color=col, ms=s["ms"], mec="white", mew=0.5, zorder=4)

        # Optimum at eps = 2^-20 from the selection file (scope 'all').
        row = next(r for r in sel if r["backend"] == backend and r["eps_target"] == "2^-20"
                   and r["scope"] == "all")
        opt = next(p for p in pts if p["id"] == row["id"])
        cost_opt = num(row["measured_cost"])
        assert opt[backend] == cost_opt, (backend, opt[backend], cost_opt)
        # Cross-check: cheapest grid point meeting eps = 2^-20 must be the selected one.
        best = min((p for p in valid if p["acc"] >= TARGET_BITS), key=lambda p: p[backend])
        if best["id"] != opt["id"]:
            print(f"[fig_pareto] WARNING {backend}: recomputed optimum {best['id']} "
                  f"differs from selection {opt['id']}")
        ax.plot([opt["acc"]], [cost_opt], ls="none", marker="*", color="black",
                ms=s["star_ms"], mec="white", mew=0.6, zorder=6)
        p = opt["params"]
        if kind == "paper":
            off, coords, ha, va = (-14, 26), "offset points", "right", "bottom"
        else:  # empty upper-left region of each slide panel
            off = (10.5, 1150 if backend == "R1CS" else 8200)
            coords, ha, va = "data", "left", "center"
        ax.annotate(f"(s,d)=({p['s']},{p['d']})", xy=(opt["acc"], cost_opt),
                    xytext=off, textcoords=coords, ha=ha, va=va,
                    fontsize=s["font"], zorder=7,
                    bbox=dict(boxstyle="square,pad=0.1", fc="white", ec="none", alpha=0.9),
                    arrowprops=dict(arrowstyle="-", lw=0.6, color="black", shrinkA=0, shrinkB=3))

        ax.axvline(TARGET_BITS, color="0.5", ls="--", lw=0.6 if kind == "paper" else 1.2, zorder=1)
        ax.set_title(titles[backend], color=col, pad=3, loc="left")
        ax.set_ylabel(f"cost ({ylabels[backend]})" if kind == "paper" else ylabels[backend])
        ax.set_xlim(7, 33)
        ax.set_xticks([8, 16, 24, 32])
        set_common(ax, kind)
        ax.set_xlabel(r"accuracy $-\log_2(\max\ \mathrm{mix\ err})$ (bits)" if kind == "paper"
                      else "accuracy (bits)")

    handles = [Line2D([], [], ls=fs["ls"], marker=fs["marker"], color="0.25", ms=s["ms"],
                      label=fs["label"]) for fs in FAMILY_STYLE.values()]
    handles += [Line2D([], [], ls="none", marker="*", color="black", ms=s["star_ms"] * 0.8,
                       label=r"optimum at $\varepsilon=2^{-20}$")]
    handles += [Line2D([], [], ls="none", marker="o", color="0.6", alpha=0.5, ms=s["ms"],
                       label="grid points")]
    ncol = 2
    fig.legend(handles=handles, loc="upper center", ncol=ncol,
               handlelength=2.0 if kind == "paper" else 1.4, columnspacing=1.0,
               bbox_to_anchor=(0.5, 1.07 if kind == "paper" else 1.13))
    fig.tight_layout(rect=(0, 0, 1, 0.93 if kind == "paper" else 0.84))
    return fig


# ---------------------------------------------------------------- figure 2
E3_METHODS = OrderedDict([
    ("E3-sigmoid_lut_s8", ("sigmoid LUT s=8", "o")),
    ("E3-sigmoid_sym_s5_d4", ("sigmoid sym+pwp s=5,d=4", "s")),
    ("E3-exp_rr_pwp_s5_d2", ("exp rr+pwp s=5,d=2", "^")),
])
BATCH_SIZES = [1, 4, 16, 64]


def fig_batch(kind):
    s = STYLES[kind]
    e3 = read("bench_e3.csv")
    data = {}  # (method_key, backend) -> {B: value}
    for r in e3:
        if r["status"] != "ok":
            continue
        base, _, b = r["id"].rpartition("-B")
        if base not in E3_METHODS or int(b) not in BATCH_SIZES:
            continue
        B = int(b)
        data.setdefault((base, "R1CS", "cost"), {})[B] = num(r["per_eval_constraints"])
        data.setdefault((base, "UltraHonk", "cost"), {})[B] = num(r["per_eval_gates"])
        data.setdefault((base, "R1CS", "time"), {})[B] = num(r["g16_prove_s_med"]) / B * 1e3
        data.setdefault((base, "UltraHonk", "time"), {})[B] = num(r["bb_prove_s_med"]) / B * 1e3
    print(f"[fig_batch] {len(data)} series from bench_e3.csv (status ok only)")

    figsize = (3.5, 2.9) if kind == "paper" else (6.0, 3.5)
    fig, (axl, axr) = plt.subplots(1, 2, figsize=figsize)
    panels = [(axl, "cost", "count", [300, 1000, 3000, 10000]),
              (axr, "time", "ms", [3, 10, 30, 100, 300])]
    for ax, quantity, ylabel, yticks in panels:
        for base, (label, marker) in E3_METHODS.items():
            for backend in BACKENDS:
                series = data.get((base, backend, quantity), {})
                if not series:
                    continue
                Bs = sorted(series)
                ax.plot(Bs, [series[b] for b in Bs], marker=marker, ls="-",
                        color=BACKEND_COLOUR[backend], ms=s["ms"], mec="white", mew=0.4)
        ax.set_xscale("log", base=2)
        ax.set_yscale("log")
        ax.set_xticks(BATCH_SIZES)
        ax.set_xticklabels([str(b) for b in BATCH_SIZES])
        ax.minorticks_off()
        ax.yaxis.set_major_locator(matplotlib.ticker.FixedLocator(yticks))
        ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v:g}"))
        ax.set_xlabel("batch size $B$")
        ax.set_ylabel(f"per eval. ({ylabel})")
        set_common(ax, kind)
    axl.set_title("cost per evaluation", loc="left", pad=3)
    axr.set_title("prove time per eval.", loc="left", pad=3)

    short = {"R1CS": "R1CS (Groth16)", "UltraHonk": "UltraHonk"}
    handles = [Line2D([], [], ls="-", color=BACKEND_COLOUR[b], lw=s["lw"], label=short[b])
               for b in BACKENDS]
    handles += [Line2D([], [], ls="none", marker=m, color="0.25", ms=s["ms"], label=lbl)
                for lbl, m in E3_METHODS.values()]
    fig.legend(handles=handles, loc="upper center", ncol=2,
               handlelength=2.0 if kind == "paper" else 1.2, columnspacing=0.8,
               bbox_to_anchor=(0.5, 1.13 if kind == "paper" else 1.2))
    fig.tight_layout(rect=(0, 0, 1, 0.78 if kind == "paper" else 0.8))
    return fig


# ---------------------------------------------------------------- figure 3
def e1_method_name(r):
    m = r["method"]
    p = json.loads(r["params"] or "{}")
    if m in ("exp_rr", "ln_rr"):
        inner = {"pwp": "pwp", "pade": "Padé", "gl": "GL"}[p["inner"]]
        return f"rr+{inner}"
    return {"pwp": "pwp", "sqrt_hint": "hint", "sigmoid_sym": "sym+pwp",
            "sigmoid_expdiv": "exp+div"}.get(m, m)


def fig_e1(kind):
    s = STYLES[kind]
    e1 = read("bench_e1.csv")
    rows = [r for r in e1 if r["eps_target"] == "2^-20" and r["meets_target"] == "True"
            and r["status"] == "ok"]
    print(f"[fig_e1] {len(rows)} methods meet eps=2^-20 in bench_e1.csv")
    order = ["exp", "ln", "sqrt", "sigmoid"]
    rows.sort(key=lambda r: (order.index(r["func"]), e1.index(r)))

    labels = [f"{r['func']}: {e1_method_name(r)}" for r in rows]
    figsize = (3.5, 3.0) if kind == "paper" else (6.0, 3.6)
    fig, (axl, axr) = plt.subplots(1, 2, figsize=figsize, sharey=True,
                                   gridspec_kw=dict(wspace=0.12))
    # Two panels, one per backend: UltraHonk gate counts are about 3x the R1CS counts.
    panels = [(axl, "R1CS", "circom_constraints", 1800, [0, 500, 1000, 1500]),
              (axr, "UltraHonk", "uh_gates", 6200, [0, 2000, 4000, 6000])]
    for ax, backend, key, xmax, xticks in panels:
        vals = [num(r[key]) for r in rows]
        ax.barh(range(len(rows)), vals, height=0.62, color=BACKEND_COLOUR[backend], zorder=3)
        if kind == "paper":
            for i, v in enumerate(vals):
                ax.text(v + xmax * 0.02, i, f"{int(v)}", va="center", ha="left",
                        fontsize=s["font"], zorder=4)
        ax.set_xlim(0, xmax)
        ax.set_xticks(xticks)
        ax.set_xticklabels([f"{t:g}" if t < 1000 else f"{t/1000:g}k" for t in xticks])
        ax.set_title(f"{BACKEND_LABEL[backend].split(' (')[0]}", color=BACKEND_COLOUR[backend],
                     loc="left", pad=3)
        ax.set_xlabel("count")
        ax.grid(axis="x", color="0.9", lw=0.5, zorder=0)
        ax.tick_params(axis="y", length=0)
        ax.tick_params(axis="x", length=3 if kind == "paper" else 5, pad=2)
        ax.spines["left"].set_visible(False)
    axl.set_yticks(range(len(rows)))
    axl.set_yticklabels(labels)
    axl.invert_yaxis()
    if kind == "paper":
        fig.subplots_adjust(left=0.44, right=0.98, bottom=0.14, top=0.92, wspace=0.1)
    else:
        fig.subplots_adjust(left=0.40, right=0.98, bottom=0.14, top=0.9, wspace=0.1)
    return fig


# ---------------------------------------------------------------- figure 4 (and BS)
WL_VARIANTS = OrderedDict([
    ("lut", ("LUT (s=12)", OI["black"])),
    ("adaptive", ("adaptive", OI["orange"])),
    ("generic_rr", ("generic RR", OI["sky"])),
    ("cancelfree", ("cancel-free", OI["green"])),
    ("cancelfree_safe", ("cancel-free safe", OI["purple"])),
    ("balancer_port", ("Balancer port", OI["grey"])),
])
FALLBACK_COLOURS = [OI["yellow"], OI["vermillion"]]
POOL_MARKERS = ["o", "s", "^", "D"]


def pool_label(setting):
    m = re.search(r"pool (\d+/\d+)", setting)
    return m.group(1) if m else setting


def plot_workload(rows, stem, title, kind):
    """Dot plot: one row per variant, one marker per pool, log-scale max relative error."""
    s = STYLES[kind]
    rows = [r for r in rows if r["reference"] == "exact" and num(r["max_rel_err"]) is not None
            and num(r["max_rel_err"]) > 0]
    if not rows:
        return None
    variants = [v for v in WL_VARIANTS if any(r["variant"] == v for r in rows)]
    variants += sorted({r["variant"] for r in rows} - set(variants))
    pools = list(OrderedDict.fromkeys(pool_label(r["setting"]) for r in rows))
    print(f"[{stem}] variants={variants} pools={pools} rows={len(rows)}")

    figsize = (3.5, 2.6) if kind == "paper" else (6.0, 3.3)
    fig, ax = plt.subplots(figsize=figsize)
    ypos = {v: len(variants) - 1 - i for i, v in enumerate(variants)}
    for vi, v in enumerate(variants):
        colour = WL_VARIANTS.get(v, (None, FALLBACK_COLOURS[vi % 2]))[1]
        for pi, pool in enumerate(pools):
            r = next((r for r in rows if r["variant"] == v and pool_label(r["setting"]) == pool), None)
            if r is None:
                continue
            ax.plot(float(r["max_rel_err"]), ypos[v], ls="none", marker=POOL_MARKERS[pi % 4],
                    color=colour, ms=s["ms"] + 1, mec="black", mew=0.4, zorder=3)
    ax.set_yticks([ypos[v] for v in variants])
    ax.set_yticklabels([WL_VARIANTS.get(v, (v,))[0] for v in variants])
    ax.set_xscale("log")
    ax.set_xlim(1e-19, 1)
    ax.set_xticks([1e-18, 1e-14, 1e-10, 1e-6, 1e-2])
    ax.minorticks_off()
    ax.set_xlabel("max relative error vs exact (log scale)")
    ax.grid(axis="x", color="0.9", lw=0.5, zorder=0)
    ax.set_ylim(-0.6, len(variants) - 0.4)
    ax.tick_params(axis="y", length=0)
    ax.spines["left"].set_visible(False)
    ax.tick_params(axis="x", length=3 if kind == "paper" else 5, pad=2)
    handles = [Line2D([], [], ls="none", marker=POOL_MARKERS[i % 4], color="0.3", ms=s["ms"],
                      label=f"pool {p}") for i, p in enumerate(pools)]
    fig.legend(handles=handles, loc="upper center", ncol=len(pools), handletextpad=0.2,
               columnspacing=1.0, bbox_to_anchor=(0.5, 1.07 if kind == "paper" else 1.1))
    fig.tight_layout(rect=(0, 0, 1, 0.92 if kind == "paper" else 0.9))
    return fig


def fig_workload(kind):
    rows = [r for r in read("workloads_accuracy.csv") if r["workload"].startswith("W1")]
    return plot_workload(rows, "fig_workload_err", "W1 Balancer", kind)


def fig_bs(kind):
    """W3 Black-Scholes: max |C_hat - C| / S on the 2000 random options, one bar per variant (log scale)."""
    rows = [r for r in read("workloads_accuracy.csv")
            if r["workload"].startswith("W3") and r["setting"].startswith("random")]
    if not rows:
        return None  # no Black-Scholes rows yet: skip silently
    order = [("logistic_phi", "logistic $\\Phi\\approx\\sigma(1.702x)$"),
             ("lut_phi", "lookup $\\Phi$ (1024 entries)"),
             ("as26217_float64", "A&S 26.2.17 (float64, no ZK)"),
             ("generic_rr", "generic range reduction"),
             ("adaptive", "adaptive (ours)")]
    by = {r["variant"]: float(r["max_rel_err"]) for r in rows}
    labels = [lab for v, lab in order if v in by]
    vals = [by[v] for v, _ in order if v in by]
    cols = [OI["grey"] if v == "as26217_float64" else (OI["green"] if v in ("adaptive", "generic_rr") else OI["purple"])
            for v, _ in order if v in by]
    st = STYLES[kind]
    fig, ax = plt.subplots(figsize=(3.5, 1.9) if kind == "paper" else (6.2, 3.4))
    y = range(len(vals))
    ax.barh(list(y), vals, color=cols, height=0.6)
    ax.set_xscale("log")
    ax.set_yticks(list(y)); ax.set_yticklabels(labels)
    ax.set_xlabel("max price error / spot (2000 options)")
    for yi, v in zip(y, vals):
        ax.text(v * 1.4, yi, f"{v:.1e}", va="center", fontsize=st["font"])
    ax.set_xlim(min(vals) / 5, max(vals) * 60)
    return fig


# ---------------------------------------------------------------- fig_select
SELECT_FAMILIES = ["exp pwp", "sigmoid sym+pwp", "exp rr+pwp"]
SELECT_TITLE = {"exp pwp": "exp, pwp", "sigmoid sym+pwp": "sigmoid, sym+pwp",
                "exp rr+pwp": "exp, rr+pwp"}
SELECT_CLIP = 150.0  # percent


def select_table(e2_rows):
    """(family, backend, s) -> (min cost over feasible d, that d), feasible = max_mix_err <= 2^-20."""
    best, seen = {}, set()
    for r in e2_rows:
        if r["id"] in seen or r["status"] != "ok":
            continue
        seen.add(r["id"])
        err = num(r["max_mix_err"])
        if not err or err > 2.0 ** -TARGET_BITS:
            continue
        p = json.loads(r["params"])
        for backend, key in (("R1CS", "circom_constraints"), ("UltraHonk", "uh_gates")):
            cost = num(r[key])
            k = (r["family"], backend, p["s"])
            if k not in best or cost < best[k][0]:
                best[k] = (cost, p["d"])
    return best


def fig_select(kind):
    s = STYLES[kind]
    best = select_table(read("bench_e2.csv"))
    fams = SELECT_FAMILIES if kind in ("paper", "paper_col") else SELECT_FAMILIES[:2]
    svals = list(range(0, 9))
    figsize = {"paper": (7.1, 2.2), "paper_col": (3.5, 1.95)}.get(kind, (6.0, 3.3))
    fig, axes = plt.subplots(1, len(fams), figsize=figsize, sharey=True)
    markers = {"R1CS": "o", "UltraHonk": "s"}
    # d labels sit in the empty upper-left of each panel, with a leader to the minimum
    label_y = {"R1CS": 138, "UltraHonk": 116}
    print("[fig_select] family / backend: min over s of feasible cost; (s, d) of the minimum")
    any_clipped = False
    for ax, fam in zip(axes, fams):
        for backend in BACKENDS:
            feas = {sv: best[(fam, backend, sv)] for sv in svals if (fam, backend, sv) in best}
            if not feas:
                continue
            mn = min(c for c, _ in feas.values())
            ys, clipped = [], []
            for sv in svals:
                if sv not in feas:
                    ys.append(float("nan"))  # no feasible d at this s: gap
                    continue
                pen = (feas[sv][0] / mn - 1.0) * 100.0
                if pen > SELECT_CLIP:
                    clipped.append(sv)
                    pen = SELECT_CLIP
                ys.append(pen)
            col = BACKEND_COLOUR[backend]
            ax.plot(svals, ys, color=col, ls="-", marker=markers[backend], ms=s["ms"],
                    mec="white", mew=0.4, zorder=3)
            for sv in clipped:
                any_clipped = True
                ax.plot([sv], [SELECT_CLIP], ls="none", marker="^", color=col, ms=s["ms"],
                        zorder=4, clip_on=False)
            # minimum of this backend's line (penalty 0)
            smin = min(feas, key=lambda sv: feas[sv][0])
            dmin = feas[smin][1]
            # ring the minimum and label it next to the point (no leader line)
            ax.plot([smin], [0], ls="none", marker="o", ms=s["ms"] * 2.2, mfc="none",
                    mec=col, mew=1.0, zorder=5)
            if kind != "paper_col":  # single-column version: (s, d) optima are given in the text
                dx = -5 if backend == "R1CS" else 5
                ax.annotate(f"$s$={smin}, $d$={dmin}", xy=(smin, 0), xytext=(dx, 14 if backend == "R1CS" else 26),
                            textcoords="offset points", ha="right" if backend == "R1CS" else "left",
                            va="bottom", color=col, fontsize=s["font"], zorder=6)
            print(f"  {fam:17s} {backend:10s} min at s={smin} d={dmin} cost={mn:g}; "
                  f"max penalty over feasible s = {max(feas[k][0] for k in feas) / mn * 100 - 100:.1f}%"
                  f"; clipped s={clipped}")
        ax.set_title(SELECT_TITLE[fam], pad=3, loc="left")
        ax.set_xticks(svals)
        ax.set_xlim(-0.4, 8.4)
        ax.set_ylim(-14, SELECT_CLIP * 1.08)
        ax.set_xlabel("segment bits $s$")
        set_common(ax, kind)
    ylabel = {"paper": "cost above family optimum (%)", "paper_col": "cost above optimum (%)"}.get(kind, "penalty (%)")
    axes[0].set_ylabel(ylabel)
    short = {"R1CS": "R1CS (Groth16)", "UltraHonk": "UltraHonk"}
    names = BACKEND_LABEL if kind == "paper" else short
    handles = [Line2D([], [], ls="-", marker=markers[b], color=BACKEND_COLOUR[b], ms=s["ms"],
                      label=names[b]) for b in BACKENDS]
    if any_clipped:
        handles += [Line2D([], [], ls="none", marker="^", color="0.3", ms=s["ms"],
                           label=f"clipped (>{SELECT_CLIP:g}%)")]
    fig.legend(handles=handles, loc="upper center", ncol=len(handles), handlelength=1.6,
               columnspacing=1.2 if kind != "paper_col" else 0.9,
               bbox_to_anchor=(0.5, 1.12 if kind in ("paper", "paper_col") else 1.14))
    if kind == "paper_col":
        fig.subplots_adjust(left=0.17, right=0.99, bottom=0.25, top=0.74, wspace=0.22)
    else:
        fig.subplots_adjust(left=0.08 if kind == "paper" else 0.12, right=0.99,
                            bottom=0.22 if kind == "paper" else 0.2,
                            top=0.78 if kind == "paper" else 0.8, wspace=0.12)
    return fig


# ---------------------------------------------------------------- main
JOBS = [
    ("fig_pareto", fig_pareto),
    ("fig_select", fig_select),
    ("fig_batch", fig_batch),
    ("fig_e1", fig_e1),
    ("fig_workload_err", fig_workload),
    ("fig_bs_err", fig_bs),
]


def main():
    PAPER_OUT.mkdir(parents=True, exist_ok=True)
    SLIDE_OUT.mkdir(parents=True, exist_ok=True)
    for stem, fn in JOBS:
        for kind, out_dir, name in (("paper", PAPER_OUT, stem),
                                    ("slide", SLIDE_OUT, "slide_" + stem)):
            apply_style(kind)
            fig = fn(kind)
            if fig is None:
                break
            path = out_dir / f"{name}.pdf"
            fig.savefig(path, bbox_inches="tight")
            if kind == "paper":
                REPORT_OUT.mkdir(parents=True, exist_ok=True)
                fig.savefig(REPORT_OUT / f"{name}.pdf", bbox_inches="tight")
            plt.close(fig)
            print(f"wrote {path}")
    # single-column variant of fig_select for the 8-to-5-page condensed paper
    apply_style("paper_col")
    fig = fig_select("paper_col")
    path = PAPER_OUT / "fig_select_col.pdf"
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)
    print(f"wrote {path}")


if __name__ == "__main__":
    main()
