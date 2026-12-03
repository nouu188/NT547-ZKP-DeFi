#!/usr/bin/env python3
"""E6: reproduction of the Sridhar et al. (USENIX Sec 2026) microbenchmark setting inside our framework.

Functions e^{-x} and sigmoid(x) on [-1, 1); scales f in {16, 32}; Noir/UltraHonk (main) and Circom
constraint counts (B = 1 only). Methods: Taylor (degree chosen by sweep), piecewise linear (s chosen by
sweep to ~5 bits), lookup (f = 16 only, s = 10 and 12), Pade (m = 2,3,4), Gauss-Legendre inverse check
(n = 4,6,8), and ours (PWP, (s,d) chosen by an optimizer at the matched error target).

Each configuration is built with repro.build (B = 1 and B = 100 independent evaluations), then:
  1. error (errors.measure on the Section 6 grid; err_bits = log2(max(1, max_abs * 2^f)));
  2. correctness on N_CHECK random inputs: interpreter == Circom witness (B = 1 only) == nargo execute;
     a failing configuration is excluded from the timings and reported;
  3. UltraHonk gates (bb gates) and Circom constraints (snarkjs, B = 1);
  4. bb prove timing: 1 warm-up + REPS repetitions (medians), bb verify (REPS), all inside an exclusive
     fcntl lock on the shared bench lock file.

Outputs: code/results/bench_e6.csv, code/results/e6_summary.txt, code/results/e6_ours_candidates.csv.
Usage (from code/):  ulimit -s unlimited; .venv/bin/python bench/repro_e6.py [--only SUBSTR] [--skip-batch]
"""
from __future__ import annotations

import argparse
import contextlib
import csv
import fcntl
import json
import math
import random
import sys
import time
import zlib
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]  # code/
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "bench"))

from zkapprox import backend as B  # noqa: E402
from zkapprox import errors  # noqa: E402
from zkapprox import optimize as O  # noqa: E402
from zkapprox import repro as R  # noqa: E402
from run import N_CHECK, REPS, SEED, WARM, iqr, med, safe  # noqa: E402  (reuse run.py harness helpers)

RES = ROOT / "results"
BUILD = ROOT / "build" / "e6"
LOCK = Path("/tmp/claude-1002/s/893103802001/scratchpad/bench.lock")
BATCH = 100
FS = [16, 32]
FUNCS = ["exp_neg", "sigmoid"]
TAYLOR_NMAX = 20
PWL_S = list(range(1, 14))
LUT_S16 = [10, 12]
PADE_M = [2, 3, 4]
GL_N = [4, 6, 8]
OURS_S = list(range(0, 11))
OURS_D = list(range(1, 7))
TARGET_PWL_BITS = 5.0

COLS = [
    "func", "f", "method", "params", "B", "err_bits_honest", "err_bits_guaranteed", "quad_err_bits",
    "max_abs_err", "tau", "guaranteed_abs_err", "circom_constraints", "uh_gates", "per_call_gates",
    "bb_prove_s_med", "bb_prove_s_iqr", "per_call_bb_prove_ms", "bb_verify_s_med", "bb_verify_ok",
    "proof_bytes", "correct", "status", "error", "date",
]


def now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def log(msg: str) -> None:
    print(f"[{now()}] {msg}", flush=True)


@contextlib.contextmanager
def timing_lock():
    """Exclusive lock around every timed proving block (shared with other benchmark agents)."""
    LOCK.parent.mkdir(parents=True, exist_ok=True)
    with open(LOCK, "a+") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(fh, fcntl.LOCK_UN)


def cfg_id(func, f, method, params, Bn) -> str:
    p = "_".join(f"{k}{v}" for k, v in sorted(params.items()))
    return safe(f"{func}_f{f}_{method}_{p}_B{Bn}")


def sampler_for(circ):
    from run import default_sampler
    return default_sampler(circ)


def correctness(circ, nb, cb, n_check: int = N_CHECK):
    """Interpreter == (Circom witness) == nargo execute on n_check random inputs. Returns (ok, detail, inputs)."""
    rng = random.Random(SEED + zlib.crc32(circ.name.encode()))
    sampler = sampler_for(circ)
    inputs = [sampler(rng) for _ in range(n_check)]
    mism = []
    for i, inp in enumerate(inputs):
        want = circ.evaluate(inp)
        if cb is not None:
            co, _ = B.circom_witness(cb, inp, check=True)
            if co != want:
                mism.append(f"circom[{i}] differs")
        no, _ = B.noir_execute(nb, inp)
        if no != want:
            mism.append(f"noir[{i}] differs")
    return (not mism), "; ".join(mism), inputs


def uh_timing(nb, first_inputs):
    """bb prove/verify timing under the lock. Runs one nargo execute first so target/circuit.gz is current."""
    with timing_lock():
        B.noir_execute(nb, first_inputs, reps=1)
        B.noir_bb_setup(nb)
        pt, pbytes = B.noir_bb_prove(nb, reps=WARM + REPS)
        ok, vt = B.noir_bb_verify(nb, reps=REPS)
    pt = pt[WARM:]
    return dict(bb_prove_s_med=med(pt), bb_prove_s_iqr=iqr(pt), bb_verify_s_med=med(vt),
                bb_verify_ok=ok, proof_bytes=pbytes)


def measure_acc(func, f, method, params):
    circ = R.build(func, f, method, params, 1)
    res = errors.measure(circ)
    return res


def run_config(func, f, method, params, extra: dict, with_batch: bool, rows: list, sink) -> None:
    """Run one E6 configuration for B = 1 and (optionally) B = BATCH; appends rows to sink."""
    acc = measure_acc(func, f, method, params)
    guar = dict(err_bits_guaranteed=acc["err_bits"], guaranteed_abs_err=acc["max_abs_err"],
                quad_err_bits="", tau="")
    if method == "gl":
        gb = R.gl_bounds(func, params["n"], f)
        guar = dict(err_bits_guaranteed=round(gb["guar_err_bits"], 4), guaranteed_abs_err=gb["G_abs"],
                    quad_err_bits=round(gb["quad_err_bits"], 4), tau=gb["tau"])
    base = dict(func=func, f=f, method=method, params=json.dumps(params, sort_keys=True),
                err_bits_honest=round(acc["err_bits"], 4), max_abs_err=acc["max_abs_err"], date=now(), **guar)
    base.update(extra)
    wd = BUILD / cfg_id(func, f, method, params, 1)
    row1 = dict(base, B=1, circom_constraints="", uh_gates="", per_call_gates="", bb_prove_s_med="",
                bb_prove_s_iqr="", per_call_bb_prove_ms="", bb_verify_s_med="", bb_verify_ok="",
                proof_bytes="", correct="", status="ok", error="")
    circ1 = None
    try:
        circ1 = R.build(func, f, method, params, 1)
        cb = B.circom_build(circ1, wd / "circom")
        row1["circom_constraints"] = cb.constraints
        nb = B.noir_build(circ1, wd / "noir")
        row1["uh_gates"] = B.noir_bb_gates(nb)
        row1["per_call_gates"] = row1["uh_gates"]
        ok, detail, inputs = correctness(circ1, nb, cb)
        row1["correct"] = "PASS" if ok else "FAIL"
        if not ok:
            row1["status"] = "EXCLUDED_CORRECTNESS"
            row1["error"] = detail
            log(f"  {cfg_id(func, f, method, params, 1)}: correctness FAILED ({detail}); excluded")
        else:
            t = uh_timing(nb, inputs[0])
            row1.update(bb_prove_s_med=t["bb_prove_s_med"], bb_prove_s_iqr=t["bb_prove_s_iqr"],
                        per_call_bb_prove_ms=round(1000 * t["bb_prove_s_med"], 3),
                        bb_verify_s_med=t["bb_verify_s_med"], bb_verify_ok=t["bb_verify_ok"],
                        proof_bytes=t["proof_bytes"])
            if not t["bb_verify_ok"]:
                row1["status"] = "VERIFY_FAILED"
    except Exception as e:  # keep going; the failure is reported in the CSV
        row1["status"] = "ERROR"
        row1["error"] = f"{type(e).__name__}: {str(e)[:300]}".replace("\n", " ")
        log(f"  {cfg_id(func, f, method, params, 1)}: ERROR {row1['error'][:200]}")
    sink.add(row1)
    log(f"  B=1 {func} f{f} {method} {params}: uh={row1['uh_gates']} circom={row1['circom_constraints']} "
        f"bb={row1['bb_prove_s_med']} {row1['correct']} {row1['status']}")
    if not with_batch or row1["status"] != "ok":
        return
    row2 = dict(base, B=BATCH, circom_constraints="", uh_gates="", per_call_gates="", bb_prove_s_med="",
                bb_prove_s_iqr="", per_call_bb_prove_ms="", bb_verify_s_med="", bb_verify_ok="",
                proof_bytes="", correct="", status="ok", error="")
    wdb = BUILD / cfg_id(func, f, method, params, BATCH)
    try:
        circB = R.build(func, f, method, params, BATCH)
        nbB = B.noir_build(circB, wdb / "noir")
        row2["uh_gates"] = B.noir_bb_gates(nbB)
        row2["per_call_gates"] = round(row2["uh_gates"] / BATCH, 2)
        ok, detail, inputsB = correctness(circB, nbB, None)
        row2["correct"] = "PASS" if ok else "FAIL"
        if not ok:
            row2["status"] = "EXCLUDED_CORRECTNESS"
            row2["error"] = detail
        else:
            t = uh_timing(nbB, inputsB[0])
            row2.update(bb_prove_s_med=t["bb_prove_s_med"], bb_prove_s_iqr=t["bb_prove_s_iqr"],
                        per_call_bb_prove_ms=round(1000 * t["bb_prove_s_med"] / BATCH, 4),
                        bb_verify_s_med=t["bb_verify_s_med"], bb_verify_ok=t["bb_verify_ok"],
                        proof_bytes=t["proof_bytes"])
            if not t["bb_verify_ok"]:
                row2["status"] = "VERIFY_FAILED"
    except Exception as e:
        row2["status"] = "ERROR"
        row2["error"] = f"{type(e).__name__}: {str(e)[:300]}".replace("\n", " ")
        log(f"  B={BATCH} {cfg_id(func, f, method, params, BATCH)}: ERROR {row2['error'][:200]}")
    sink.add(row2)
    log(f"  B={BATCH} {func} f{f} {method} {params}: uh={row2['uh_gates']} per_call={row2['per_call_gates']} "
        f"bb_med={row2['bb_prove_s_med']} {row2['correct']} {row2['status']}")


class Sink:
    def __init__(self, path: Path):
        self.fh = open(path, "w", newline="")
        self.w = csv.DictWriter(self.fh, fieldnames=COLS, extrasaction="ignore")
        self.w.writeheader()
        self.fh.flush()
        self.rows: list[dict] = []

    def add(self, row: dict) -> None:
        self.rows.append(row)
        self.w.writerow(row)
        self.fh.flush()

    def close(self):
        self.fh.close()


# ---------------------------------------------------------------------------------------------
# Parameter selection
# ---------------------------------------------------------------------------------------------

def taylor_sweep(func, f):
    out = []
    for n in range(1, TAYLOR_NMAX + 1):
        r = measure_acc(func, f, "taylor", {"n": n})
        out.append(dict(n=n, max_abs=r["max_abs_err"], err_bits=r["err_bits"]))
    best = min(o["max_abs"] for o in out)
    n_star = next(o["n"] for o in out if o["max_abs"] <= 1.05 * best)
    return n_star, out


def pwl_sweep(func, f):
    out = []
    for s in PWL_S:
        r = measure_acc(func, f, "pwl", {"s": s})
        out.append(dict(s=s, max_abs=r["max_abs_err"], err_bits=r["err_bits"]))
    s_star = min(out, key=lambda o: (abs(o["err_bits"] - TARGET_PWL_BITS), o["s"]))["s"]
    return s_star, out


def ours_select(func, f, eps, cand_rows: list):
    """Backend-aware choice for UltraHonk: among (s,d) PWP configurations (family 'pwp', and 'sym+pwp' for
    sigmoid) whose measured max_abs error is <= eps, the one with the fewest UltraHonk gates (bb gates on the
    compiled Noir circuit). The float estimate (optimize._estimate) prunes candidates first."""
    fams = [("pwp", "pwp")] + ([("sym+pwp", "sym+pwp")] if func == "sigmoid" else [])
    feas = []
    for fam, method in fams:
        for s in OURS_S:
            for d in OURS_D:
                # no float pre-filter: optimize._estimate's quantization allowance (d+2)2^-f exceeds the
                # target at f = 32; every candidate is measured exactly on the Section 6 grid instead
                params = {"s": s, "d": d}
                try:
                    circ = R.build(func, f, method, params, 1)
                except (ValueError, OverflowError):
                    continue
                r = errors.measure(circ, abort_above=eps, metric="abs")
                if r["aborted"] or r["max_abs_err"] > eps:
                    continue
                feas.append((fam, method, params, r["max_abs_err"], r["err_bits"]))
    log(f"  ours {func} f{f}: {len(feas)} candidates meet eps={eps:.3e}; compiling for UltraHonk gates")
    best = None
    for fam, method, params, maxabs, eb in feas:
        wd = BUILD / cfg_id(func, f, method, params, 1) / "opt"
        circ = R.build(func, f, method, params, 1)
        nb = B.noir_build(circ, wd / "noir")
        gates = B.noir_bb_gates(nb)
        cand_rows.append(dict(func=func, f=f, family=fam, s=params["s"], d=params["d"], eps=eps,
                              max_abs_err=maxabs, err_bits=round(eb, 4), uh_gates=gates))
        key = (gates, params["s"])
        if best is None or key < best[0]:
            best = (key, fam, method, params, maxabs, eb)
    if best is None:
        raise RuntimeError(f"ours: no candidate for {func} f{f} at eps={eps}")
    return best[1], best[2], best[3], best[4], best[5]


# ---------------------------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------------------------

def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="", help="substring filter on the config id (debug)")
    ap.add_argument("--skip-batch", action="store_true")
    args = ap.parse_args()
    RES.mkdir(parents=True, exist_ok=True)
    BUILD.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    sink = Sink(RES / "bench_e6.csv")
    sweeps = {}
    cands = []

    # ---- sweeps (interpreter only) -------------------------------------------------------------
    sel = {}
    for func in FUNCS:
        for f in FS:
            n_star, tout = taylor_sweep(func, f)
            sweeps[("taylor", func, f)] = tout
            s_star, pout = pwl_sweep(func, f)
            sweeps[("pwl", func, f)] = pout
            sel[("taylor", func, f)] = n_star
            sel[("pwl", func, f)] = s_star
            log(f"sweep {func} f{f}: taylor n*={n_star}, pwl s*={s_star}")

    # ---- the configuration list -----------------------------------------------------------------
    configs = []  # (func, f, method, params, extra)
    for func in FUNCS:
        for f in FS:
            configs.append((func, f, "taylor", {"n": sel[("taylor", func, f)]}, {}))
            configs.append((func, f, "pwl", {"s": sel[("pwl", func, f)]}, {}))
            if f == 16:
                for s in LUT_S16:
                    configs.append((func, f, "lut", {"s": s}, {}))
            for m in PADE_M:
                configs.append((func, f, "pade", {"m": m}, {}))
            for n in GL_N:
                configs.append((func, f, "gl", {"n": n}, {}))

    # run the non-ours configurations first
    for func, f, method, params, extra in configs:
        if args.only and args.only not in cfg_id(func, f, method, params, 1):
            continue
        log(f"config {func} f{f} {method} {params}")
        run_config(func, f, method, params, extra, not args.skip_batch, sink.rows, sink)

    # ---- ours: eps = min(best Pade honest error, best GL guaranteed error) per (func, f) ---------
    for func in FUNCS:
        for f in FS:
            pade_best = min(r["max_abs_err"] for r in sink.rows
                            if r["func"] == func and r["f"] == f and r["method"] == "pade" and r["B"] == 1)
            gl_best = min(float(r["guaranteed_abs_err"]) for r in sink.rows
                          if r["func"] == func and r["f"] == f and r["method"] == "gl" and r["B"] == 1)
            # floor the target at 2 output ulp: a floor-rounded output cannot certify <= 1 ulp for PWP
            eps = max(min(pade_best, gl_best), 2.0 ** (1 - f))
            fam, method, params, maxabs, eb = ours_select(func, f, eps, cands)
            log(f"ours {func} f{f}: eps={eps:.3e} -> {fam} {params} (max_abs {maxabs:.3e})")
            sel[("ours", func, f)] = (fam, params, eps)
            run_config(func, f, method, params, dict(), not args.skip_batch, sink.rows, sink)

    sink.close()
    with open(RES / "e6_ours_candidates.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(cands[0].keys()) if cands else ["func"])
        w.writeheader()
        for r in cands:
            w.writerow(r)
    with open(RES / "e6_sweeps.json", "w") as fh:
        json.dump({"sweeps": {"|".join(map(str, k)): v for k, v in sweeps.items()},
                   "selected": {"|".join(map(str, k)): (list(v) if isinstance(v, tuple) else v)
                                for k, v in sel.items()}}, fh, indent=1, default=str)
    log(f"E6 finished in {time.time() - t0:.1f}s")


if __name__ == "__main__":
    main()
