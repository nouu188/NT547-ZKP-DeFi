"""Optimizer sweeps for the r1cs backend (Task 3 / design spec E1, E4).

Every configuration of every family is built and measured once (no eps pruning); the CSVs are derived
from that single table, so the eps targets only select rows.

    code/results/sweep_r1cs.csv   all evaluated configs
    code/results/best_r1cs.csv    cheapest config per (func, family, eps) with max_mix_err <= eps
    code/results/ablation_rescale.csv   lazy vs naive rescaling at the same (func, family, s, d)
    code/results/ablation_rr.csv  RR on/off (pwp only vs rr+pwp) at matched eps (exp and ln)

Run from code/:  .venv/bin/python bench/sweeps.py  [--workers N] [--quick]
--quick restricts s, d for a smoke test (writes to the same files; do not use for the paper).
"""
from __future__ import annotations

import argparse
import csv
import math
import sys
import time
from multiprocessing import Pool
from pathlib import Path

CODE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CODE))

from zkapprox.methods import DOMAINS  # noqa: E402
from zkapprox.optimize import enumerate_configs, evaluate_config  # noqa: E402

F = 32
EPS = {"2^-12": 2.0 ** -12, "2^-20": 2.0 ** -20}
RESULTS = CODE / "results"

# (func, family) pairs and their config enumerations
PLAN = [
    ("exp", "pwp"), ("exp", "rr+pwp"),
    ("ln", "pwp"), ("ln", "rr+pwp"),
    ("sqrt", "pwp"), ("sqrt", "hint"),
    ("sigmoid", "gpoly"), ("sigmoid", "sym+pwp"), ("sigmoid", "expdiv"),
]

SWEEP_COLS = ["func", "family", "s", "d", "mode", "mix_err_bits", "max_mix_err", "max_abs_err",
              "err_bits", "r1cs_pred", "depth", "n_mul", "range_check_bits", "lut_entries", "n_hints"]


def _run(cfg):
    e = evaluate_config(cfg, backend="r1cs", metric="mix")
    return cfg, e


def build_plan(s_range, d_range, modes, quick=False):
    cfgs = []
    for func, family in PLAN:
        dom = DOMAINS[func]
        if family == "hint":
            cfgs += enumerate_configs(func, dom, F, "hint")
        elif family == "gpoly":
            cfgs += enumerate_configs(func, dom, F, "gpoly", d_range=d_range, modes=modes)
        else:
            cfgs += enumerate_configs(func, dom, F, family, s_range=s_range, d_range=d_range, modes=modes)
    return cfgs


def write_sweep(rows, path):
    with open(path, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(SWEEP_COLS)
        for e in rows:
            is_hint = e["family"] == "hint"
            w.writerow([
                e["func"], e["family"],
                "" if is_hint else e["s"], "" if is_hint else e["d"],
                "" if is_hint else e["mode"],
                f"{e['mix_err_bits']:.4f}", f"{e['max_mix_err']:.6e}", f"{e['max_abs_err']:.6e}",
                f"{e['err_bits']:.4f}", e["r1cs"], e["depth"], e["n_mul"], e["range_check_bits"],
                e["lut_entries"], e["n_hints"],
            ])


def best_rows(rows):
    out = []
    for func, family in PLAN:
        for label, eps in EPS.items():
            cand = [e for e in rows if e["func"] == func and e["family"] == family
                    and e["max_mix_err"] <= eps]
            n_feas = len(cand)
            if not cand:
                out.append(dict(func=func, family=family, eps=label, status="infeasible", n_feasible=0))
                continue
            b = min(cand, key=lambda e: (e["r1cs"], e["max_mix_err"]))
            out.append(dict(b, eps=label, status="ok", n_feasible=n_feas))
    return out


def write_best(best, path):
    cols = ["func", "family", "eps", "status", "n_feasible", "s", "d", "mode", "r1cs_pred", "max_mix_err",
            "mix_err_bits", "max_abs_err", "depth", "n_mul", "range_check_bits", "lut_entries", "n_hints"]
    with open(path, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(cols)
        for b in best:
            if b["status"] != "ok":
                w.writerow([b["func"], b["family"], b["eps"], b["status"], 0] + [""] * (len(cols) - 5))
                continue
            hint = b["family"] == "hint"
            w.writerow([
                b["func"], b["family"], b["eps"], "ok", b["n_feasible"],
                "" if hint else b["s"], "" if hint else b["d"], "" if hint else b["mode"],
                b["r1cs"], f"{b['max_mix_err']:.6e}", f"{b['mix_err_bits']:.4f}", f"{b['max_abs_err']:.6e}",
                b["depth"], b["n_mul"], b["range_check_bits"], b["lut_entries"], b["n_hints"],
            ])


def write_ablation_rescale(rows, path):
    key = {}
    for e in rows:
        if e["family"] == "hint":
            continue
        key.setdefault((e["func"], e["family"], e["s"], e["d"]), {})[e["mode"]] = e
    cols = ["func", "family", "s", "d", "r1cs_naive", "r1cs_lazy", "saving_pct", "n_trunc_naive",
            "n_trunc_lazy", "mix_bits_naive", "mix_bits_lazy", "depth_naive", "depth_lazy"]
    n = 0
    with open(path, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(cols)
        for (func, family, s, d), m in sorted(key.items()):
            if "naive" not in m or "lazy" not in m:
                continue
            a, b = m["naive"], m["lazy"]
            saving = 100.0 * (a["r1cs"] - b["r1cs"]) / a["r1cs"] if a["r1cs"] else float("nan")
            w.writerow([func, family, s, d, a["r1cs"], b["r1cs"], f"{saving:.2f}", a["n_trunc"], b["n_trunc"],
                        f"{a['mix_err_bits']:.4f}", f"{b['mix_err_bits']:.4f}", a["depth"], b["depth"]])
            n += 1
    return n


def write_ablation_rr(best, path):
    """RR on/off at matched eps: best pwp-only (direct, no range reduction) vs best rr+pwp."""
    cols = ["func", "eps", "direct_status", "direct_s", "direct_d", "direct_mode", "direct_r1cs",
            "direct_mix_bits", "rr_status", "rr_s", "rr_d", "rr_mode", "rr_r1cs", "rr_mix_bits",
            "rr_over_direct_r1cs"]
    with open(path, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(cols)
        for func in ("exp", "ln"):
            for label in EPS:
                dr = next(b for b in best if b["func"] == func and b["family"] == "pwp" and b["eps"] == label)
                rr = next(b for b in best if b["func"] == func and b["family"] == "rr+pwp" and b["eps"] == label)
                both = dr["status"] == "ok" and rr["status"] == "ok"
                ratio = f"{rr['r1cs'] / dr['r1cs']:.3f}" if both else ""
                w.writerow([
                    func, label, dr["status"],
                    dr.get("s", "") if dr["status"] == "ok" else "", dr.get("d", "") if dr["status"] == "ok" else "",
                    dr.get("mode", "") if dr["status"] == "ok" else "",
                    dr["r1cs"] if dr["status"] == "ok" else "",
                    f"{dr['mix_err_bits']:.4f}" if dr["status"] == "ok" else "",
                    rr["status"],
                    rr.get("s", "") if rr["status"] == "ok" else "", rr.get("d", "") if rr["status"] == "ok" else "",
                    rr.get("mode", "") if rr["status"] == "ok" else "",
                    rr["r1cs"] if rr["status"] == "ok" else "",
                    f"{rr['mix_err_bits']:.4f}" if rr["status"] == "ok" else "",
                    ratio,
                ])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=12)
    ap.add_argument("--quick", action="store_true")
    args = ap.parse_args()
    if args.quick:
        s_range, d_range, modes = range(0, 3), range(1, 3), ("naive", "lazy")
    else:
        s_range, d_range, modes = range(0, 9), range(1, 11), ("naive", "lazy")
    cfgs = build_plan(s_range, d_range, modes, args.quick)
    print(f"{len(cfgs)} configurations", flush=True)
    t0 = time.time()
    rows = []
    fails = 0
    with Pool(args.workers) as pool:
        for i, (cfg, e) in enumerate(pool.imap_unordered(_run, cfgs, chunksize=2)):
            if e is None:
                fails += 1
            else:
                rows.append(e)
            if (i + 1) % 50 == 0:
                print(f"  {i + 1}/{len(cfgs)} done, {time.time() - t0:.0f}s", flush=True)
    unbuildable = [cfg for cfg in cfgs if cfg.get("family") not in {"hint"}
                   and not any(e is not None and e["method"] == cfg["method"] and e.get("s") == cfg.get("s")
                               and e.get("d") == cfg.get("d") and e.get("mode") == cfg.get("mode")
                               and e["func"] == cfg["func"] and e["family"] == cfg["family"] for e in rows)]
    for cfg in unbuildable:
        print("unbuildable:", cfg["func"], cfg["family"], cfg.get("s"), cfg.get("d"), cfg.get("mode"), flush=True)
    rows.sort(key=lambda e: (PLAN.index((e["func"], e["family"])), e.get("s", 0), e.get("d", 0),
                             e.get("mode", "")))
    print(f"evaluated {len(rows)}, not buildable {fails}, {time.time() - t0:.0f}s", flush=True)
    RESULTS.mkdir(exist_ok=True)
    write_sweep(rows, RESULTS / "sweep_r1cs.csv")
    best = best_rows(rows)
    write_best(best, RESULTS / "best_r1cs.csv")
    n = write_ablation_rescale(rows, RESULTS / "ablation_rescale.csv")
    write_ablation_rr(best, RESULTS / "ablation_rr.csv")
    print(f"wrote sweep ({len(rows)} rows), best ({len(best)} rows), ablation_rescale ({n} pairs), ablation_rr",
          flush=True)


if __name__ == "__main__":
    main()
