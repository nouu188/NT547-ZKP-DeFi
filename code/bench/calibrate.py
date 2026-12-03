#!/usr/bin/env python3
"""Least-squares cost model on IR statistics, fitted to measured costs (E1 + E2 circuits).

Targets: UltraHonk gates (bb gates circuit_size) and Circom R1CS constraints (snarkjs r1cs info).
Sources: bench_e1..e5.csv (all status-ok rows with both measured costs; duplicates by (method, params) merged).
Features (IR stats, computed by Circuit.stats() and recorded in bench_e*.csv):
    n_mul               number of multiplication nodes
    range_check_bits    total bits of range checks / truncations / splits / bit decompositions (IR cost)
    rc_trunc            number of range checks + truncations
    lut_entries         total lookup-table entries (sum of 2^s)
    n_hints             number of prover hints
    n_lin               number of linear nodes (lin, add, sub, addc, mulc)
Each circuit appears once (duplicates across experiments with identical method and params are merged).

Output: code/results/cost_model_fit.txt
Usage (from code/): .venv/bin/python bench/calibrate.py
"""
from __future__ import annotations

import csv
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "results"
sys.path.insert(0, str(ROOT))

from zkapprox.optimize import ULTRAHONK_PLACEHOLDER  # noqa: E402

FEATS = ["n_mul", "range_check_bits", "rc_trunc", "lut_entries", "n_hints", "n_lin"]


def load() -> list[dict]:
    rows, seen = [], set()
    for name in ["bench_e1.csv", "bench_e2.csv", "bench_e3.csv", "bench_e4.csv", "bench_e5.csv"]:
        with open(RES / name, newline="") as fh:
            for r in csv.DictReader(fh):
                if r["status"] != "ok" or r["uh_gates"] == "" or r["circom_constraints"] == "":
                    continue
                key = (r["method"], r["params"])
                if key in seen:
                    continue
                seen.add(key)
                r["rc_trunc"] = str(int(r["n_range_check"]) + int(r["n_trunc"]))
                r["src"] = name
                rows.append(r)
    return rows


def fit(X: np.ndarray, y: np.ndarray):
    A = np.hstack([np.ones((X.shape[0], 1)), X])
    coef, *_ = np.linalg.lstsq(A, y, rcond=None)
    pred = A @ coef
    ss_res = float(np.sum((y - pred) ** 2))
    ss_tot = float(np.sum((y - y.mean()) ** 2))
    r2 = 1 - ss_res / ss_tot if ss_tot > 0 else float("nan")
    rel = np.abs(pred - y) / np.maximum(y, 1)
    return coef, r2, float(np.max(rel)), float(np.median(rel)), pred


def main() -> None:
    rows = load()
    X = np.array([[float(r[f]) for f in FEATS] for r in rows])
    yu = np.array([float(r["uh_gates"]) for r in rows])
    yr = np.array([float(r["circom_constraints"]) for r in rows])
    lines = []
    lines.append(f"Cost-model fit on measured costs; n = {len(rows)} distinct circuits "
                 f"(E1: {sum(r['src'] == 'bench_e1.csv' for r in rows)}, "
                 f"E2: {sum(r['src'] == 'bench_e2.csv' for r in rows)}, E3: {sum(r['src'] == 'bench_e3.csv' for r in rows)}, "
                 f"E4: {sum(r['src'] == 'bench_e4.csv' for r in rows)}, E5: {sum(r['src'] == 'bench_e5.csv' for r in rows)})")
    lines.append("Features: " + ", ".join(FEATS))
    lines.append(f"feature matrix condition number: {np.linalg.cond(np.hstack([np.ones((len(rows), 1)), X])):.3e}")
    lines.append("")
    for tname, y in [("UltraHonk gates (bb gates circuit_size)", yu),
                     ("Circom R1CS constraints (snarkjs r1cs info)", yr)]:
        coef, r2, rmax, rmed, _ = fit(X, y)
        lines.append(f"== target: {tname}")
        lines.append(f"   intercept = {coef[0]:.6g}")
        for f, c in zip(FEATS, coef[1:]):
            lines.append(f"   {f:18s} = {c:.6g}")
        lines.append(f"   R^2 = {r2:.6f}   max relative residual = {rmax:.4f}   median relative residual = {rmed:.4f}")
        lines.append("")
    # Comparison with the uncalibrated placeholder used by optimize.py (cost_of, backend 'ultrahonk').
    ph = np.array([ULTRAHONK_PLACEHOLDER["const"]
                   + ULTRAHONK_PLACEHOLDER["n_mul"] * float(r["n_mul"])
                   + ULTRAHONK_PLACEHOLDER["range_check_bits"] * float(r["range_check_bits"])
                   + ULTRAHONK_PLACEHOLDER["lut_entries"] * float(r["lut_entries"])
                   + ULTRAHONK_PLACEHOLDER["n_hints"] * float(r["n_hints"]) for r in rows])
    ss_res = float(np.sum((yu - ph) ** 2))
    ss_tot = float(np.sum((yu - yu.mean()) ** 2))
    lines.append("== reference: uncalibrated ULTRAHONK_PLACEHOLDER (optimize.py), UH gates")
    lines.append(f"   R^2 of placeholder predictions = {1 - ss_res / ss_tot:.6f} "
                 f"(the optimizer should use the fitted coefficients above)")
    lines.append("")
    lines.append("Relative residuals are |pred - y| / max(y, 1) over the circuits used in the fit (in-sample).")
    (RES / "cost_model_fit.txt").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
