#!/usr/bin/env python3
"""Correctness gate: Python interpreter vs Circom witness vs Noir execute, plus proofs.

For every method in zkapprox.methods.METHODS (several configs each, small parameters) and a tiny
synthetic circuit per IR op:
  * build Circom (circom --r1cs --wasm) and Noir (nargo compile, bb gates) projects;
  * evaluate on 8 random inputs (numpy-free, random.Random(547)) plus the domain endpoints;
  * Circom witness outputs (checked with `snarkjs wtns check`) and Noir `nargo execute` outputs
    must equal circuit.evaluate exactly (integer equality);
  * record IR-predicted R1CS vs actual Circom constraints;
  * one Groth16 setup + prove + verify, one bb write_vk + prove + verify.
Soundness spot checks (3 circuits): a witness whose first hint is off by +1 must be rejected.

Outputs: code/results/crosscheck.csv and code/results/crosscheck_summary.txt.
Usage: code/.venv/bin/python code/bench/crosscheck.py [--only SUBSTR] [--no-proofs]
"""
from __future__ import annotations

import argparse
import csv
import json
import random
import sys
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]           # code/
sys.path.insert(0, str(ROOT))

from zkapprox import backend as B  # noqa: E402
from zkapprox.emit_circom import P  # noqa: E402
from zkapprox.ir import Circuit, EXP_POS_G  # noqa: E402
from zkapprox.methods import (  # noqa: E402
    METHODS, build_exp_rr, build_gpoly, build_ln_rr, build_lut, build_pwp,
    build_sigmoid_expdiv, build_sigmoid_sym, build_sqrt_hint,
)

SEED = 547
N_RANDOM = 8
WORK = ROOT / "build" / "crosscheck"
RESULTS = ROOT / "results"
F = 32

# ---------------------------------------------------------------------------------------------
# Circuit set
# ---------------------------------------------------------------------------------------------

METHOD_CONFIGS = [
    ("lut", "lut_exp_s6", build_lut, dict(func="exp", s=6)),
    ("lut", "lut_sqrt_s6", build_lut, dict(func="sqrt", s=6)),
    ("pwp", "pwp_exp_s5_d4", build_pwp, dict(func="exp", s=5, d=4)),
    ("pwp", "pwp_sigmoid_s5_d3", build_pwp, dict(func="sigmoid", s=5, d=3)),
    ("gpoly", "gpoly_exp_d6", build_gpoly, dict(func="exp", d=6)),
    ("exp_rr", "exp_rr_poly_d6", build_exp_rr, dict(inner="poly", d=6)),
    ("exp_rr", "exp_rr_pwp_s4_d4", build_exp_rr, dict(inner="pwp", s=4, d=4)),
    ("exp_rr", "exp_rr_pade_m3", build_exp_rr, dict(inner="pade", m=3)),
    ("exp_rr", "exp_rr_gl_n4", build_exp_rr, dict(inner="gl", n=4)),
    ("ln_rr", "ln_rr_poly_d4", build_ln_rr, dict(inner="poly", d=4)),
    ("ln_rr", "ln_rr_pwp_s4_d3", build_ln_rr, dict(inner="pwp", s=4, d=3)),
    ("ln_rr", "ln_rr_gl_n4", build_ln_rr, dict(inner="gl", n=4)),
    ("sqrt_hint", "sqrt_hint", build_sqrt_hint, {}),
    ("sigmoid_sym", "sigmoid_sym_s5_d3", build_sigmoid_sym, dict(s=5, d=3)),
    ("sigmoid_expdiv", "sigmoid_expdiv_e4_d4", build_sigmoid_expdiv, dict(exp_s=4, exp_d=4)),
]


def synthetic_circuits() -> list[tuple[str, str, Circuit]]:
    """One tiny circuit per IR op family (inputs chosen so every constraint is satisfiable)."""
    out = []

    def mk(label, build):
        c = Circuit(label)
        build(c)
        out.append(("synthetic", label, c))

    def s_input(c):
        x = c.input("x", -1000, 1000)
        c.output("y", x)

    def s_const_linear(c):
        x = c.input("x", -1000, 1000)
        c.output("y", c.sub(c.addc(x, -7), c.const(5)))
        c.output("z", c.mulc(c.addc(x, 11), -13))

    def s_lin(c):
        x = c.input("x", -500, 500)
        z = c.input("z", 0, 1000)
        c.output("y", c.lin([(3, x), (-5, z), (2, c.const(4))], -9))

    def s_add(c):
        x = c.input("x", -500, 500)
        z = c.input("z", -500, 500)
        c.output("y", c.add(x, z))

    def s_mul(c):
        x = c.input("x", -2 ** 20, 2 ** 20)
        z = c.input("z", -2 ** 20, 2 ** 20)
        c.output("y", c.mul(x, z))

    def s_trunc_pos(c):
        x = c.input("x", 0, 2 ** 20 - 1)
        c.output("y", c.trunc(x, 5))

    def s_trunc_neg(c):
        x = c.input("x", -2 ** 20, 2 ** 20 - 1)
        c.output("y", c.trunc(x, 7))

    def s_split(c):
        x = c.input("x", 0, 2 ** 20 - 1)
        hi, lo = c.split(x, 6)
        c.output("hi", hi)
        c.output("lo", lo)

    def s_split_edges(c):
        x = c.input("x", 0, 2 ** 10 - 1)
        hi, lo = c.split(x, 10)
        hi0, lo0 = c.split(x, 0)
        c.output("hi", hi)
        c.output("lo", lo)
        c.output("hi0", hi0)
        c.output("lo0", lo0)

    def s_range_check(c):
        x = c.input("x", 0, 2 ** 12 - 1)
        c.range_check(x, 12)
        c.output("y", c.addc(x, 0))

    def s_bits(c):
        x = c.input("x", 0, 2 ** 9 - 1)
        bs = c.bits(x, 9)
        c.output("b0", bs[0])
        c.output("b8", bs[8])

    def s_lut(c):
        x = c.input("x", 0, 2 ** 6 - 1)
        cols = c.lut(x, 6, [[i * i - 5 for i in range(64)], [-7 * i for i in range(64)]])
        c.output("c0", cols[0])
        c.output("c1", cols[1])

    def s_lut_from_split(c):
        x = c.input("x", 0, 2 ** 10 - 1)
        idx, low = c.split(x, 4)
        cols = c.lut(idx, 6, [[i - 40 for i in range(64)]])
        c.output("y", c.add(cols[0], low))

    def s_hint_floordiv(c):
        x = c.input("x", 0, 2 ** 249 - 1)
        d = c.input("d", 0, 2 ** 60)
        h = c.hint("floordiv", [x, c.addc(d, 1)], 0, 2 ** 249 - 1)
        c.output("y", h)
        c.output("h12345", c.hint("floordiv", [x, c.const(12345)], 0, (2 ** 249 - 1) // 12345))

    def s_hint_isqrt(c):
        x = c.input("x", 0, 2 ** 249 - 1)
        c.output("y", c.hint("isqrt", [x], 0, 2 ** 125))

    def s_hint_ilog2(c):
        x = c.input("x", 1, 2 ** 249 - 1)
        c.output("y", c.hint("ilog2", [x], 0, 249))

    def s_hint_exp_pos(c):
        x = c.input("x", 0, 2 ** F)
        c.output("y", c.hint("exp_pos", [x], 0, 2 ** (F + 1), S=F, G=EXP_POS_G))

    def s_assert_eq(c):
        x = c.input("x", -100, 100)
        c.assert_eq(c.mulc(x, 3), c.add(x, c.add(x, x)))
        c.output("y", x)

    def s_cast(c):
        x = c.input("x", 3, 40)
        c.output("y", c.range_assert(x, 3, 40))

    for label, fn in [
        ("input", s_input), ("const_linear", s_const_linear), ("lin", s_lin), ("add", s_add),
        ("mul", s_mul), ("trunc_pos", s_trunc_pos), ("trunc_neg", s_trunc_neg), ("split", s_split),
        ("split_edges", s_split_edges), ("range_check", s_range_check), ("bits", s_bits),
        ("lut", s_lut), ("lut_from_split", s_lut_from_split), ("hint_floordiv", s_hint_floordiv),
        ("hint_isqrt", s_hint_isqrt), ("hint_ilog2", s_hint_ilog2), ("hint_exp_pos", s_hint_exp_pos),
        ("assert_eq", s_assert_eq), ("cast", s_cast),
    ]:
        mk(f"syn_{label}", fn)
    return out


def method_circuits() -> list[tuple[str, str, Circuit]]:
    out = []
    for method, label, builder, kw in METHOD_CONFIGS:
        assert method in METHODS
        out.append((method, label, builder(**kw)))
    return out


# ---------------------------------------------------------------------------------------------
# Inputs: domain endpoints + 8 random points (seed 547)
# ---------------------------------------------------------------------------------------------

def sample_inputs(c: Circuit, rng: random.Random) -> list[dict[str, int]]:
    names = {k: (n.params["lo"], n.params["hi"]) for k, n in c.inputs.items()}
    ends = [
        {k: lo for k, (lo, hi) in names.items()},
        {k: hi for k, (lo, hi) in names.items()},
    ]
    rnd = [{k: rng.randint(lo, hi) for k, (lo, hi) in names.items()} for _ in range(N_RANDOM)]
    return ends + rnd


# ---------------------------------------------------------------------------------------------
# One circuit end to end
# ---------------------------------------------------------------------------------------------

COLUMNS = [
    "family", "circuit", "name", "n_ir_nodes", "r1cs_predicted", "circom_constraints", "ratio_actual_over_predicted",
    "acir_opcodes", "bb_gates", "n_inputs", "circom_match", "noir_match", "mismatch_detail",
    "circom_compile_s", "nargo_compile_s", "g16_setup_s", "g16_prove_s", "g16_verify_ok", "g16_proof_bytes",
    "bb_vk_s", "bb_prove_s", "bb_verify_s", "bb_verify_ok", "bb_proof_bytes", "status", "error",
]


def run_one(family: str, label: str, c: Circuit, rng: random.Random, proofs: bool) -> dict:
    row = {k: "" for k in COLUMNS}
    row.update(family=family, circuit=c.name, name=label, n_ir_nodes=len(c.nodes))
    stats = c.stats()
    row["r1cs_predicted"] = stats["r1cs_predicted"]
    wd = WORK / label
    mism = []
    try:
        cb = B.circom_build(c, wd / "circom")
        row["circom_constraints"] = cb.constraints
        row["circom_compile_s"] = round(cb.compile_s, 3)
        if stats["r1cs_predicted"]:
            row["ratio_actual_over_predicted"] = round(cb.constraints / stats["r1cs_predicted"], 4)
        nb = B.noir_build(c, wd / "noir")
        row["acir_opcodes"] = nb.acir_opcodes
        row["nargo_compile_s"] = round(nb.compile_s, 3)
        row["bb_gates"] = B.noir_bb_gates(nb)

        inputs = sample_inputs(c, rng)
        row["n_inputs"] = len(inputs)
        cm = nm = True
        for i, inp in enumerate(inputs):
            exp = c.evaluate(inp)
            co, _ = B.circom_witness(cb, inp, check=True)
            no, _ = B.noir_execute(nb, inp)
            if co != exp:
                cm = False
                mism.append(f"circom[{i}] {inp}: want {exp} got {co}")
            if no != exp:
                nm = False
                mism.append(f"noir[{i}] {inp}: want {exp} got {no}")
        row["circom_match"] = cm
        row["noir_match"] = nm
        row["mismatch_detail"] = " | ".join(mism[:4])

        if proofs:
            # Groth16 on the last-evaluated witness (witness.wtns of inputs[0] re-created first)
            B.circom_witness(cb, inputs[0], check=False)
            row["g16_setup_s"] = round(B.groth16_setup(cb), 3)
            t, sz = B.groth16_prove(cb, reps=1)
            row["g16_prove_s"] = round(t[0], 4)
            row["g16_proof_bytes"] = sz
            ok, _ = B.groth16_verify(cb, reps=1)
            row["g16_verify_ok"] = ok
            B.noir_execute(nb, inputs[0])
            row["bb_vk_s"] = round(B.noir_bb_setup(nb), 3)
            t, sz = B.noir_bb_prove(nb, reps=1)
            row["bb_prove_s"] = round(t[0], 4)
            row["bb_proof_bytes"] = sz
            ok, t = B.noir_bb_verify(nb, reps=1)
            row["bb_verify_s"] = round(t[0], 4)
            row["bb_verify_ok"] = ok
        row["status"] = "PASS" if (cm and nm and (not proofs or (row["g16_verify_ok"] and row["bb_verify_ok"]))) else "FAIL"
    except Exception as e:  # record and continue with the next circuit
        row["status"] = "ERROR"
        row["error"] = f"{type(e).__name__}: {str(e)[:500]}"
        row["mismatch_detail"] = " | ".join(mism[:4])
    return row


def soundness(label: str, c: Circuit, hint_index: int, rng: random.Random) -> dict:
    """Hint+1 in the Circom witness must be rejected (generate_witness or snarkjs wtns check)."""
    wd = WORK / "soundness" / label
    inp = sample_inputs(c, rng)[2]
    res = {"circuit": label, "hint_index": hint_index, "control_ok": None, "tampered_rejected": None,
           "detail": ""}
    cb = B.circom_build(c, wd / "control")
    try:
        co, _ = B.circom_witness(cb, inp, check=True)
        res["control_ok"] = co == c.evaluate(inp)
    except Exception as e:
        res["control_ok"] = False
        res["detail"] += f"control failed: {str(e)[:200]} ; "
    tb = B.circom_build(c, wd / "tampered", tamper_hint=hint_index)
    try:
        co, _ = B.circom_witness(tb, inp, check=True)
        res["tampered_rejected"] = False
        res["detail"] += f"NOT rejected; outputs {co}"
    except Exception as e:
        res["tampered_rejected"] = True
        msg = str(e).strip().splitlines()
        res["detail"] += "rejected: " + " / ".join(m for m in msg if "Assert" in m or "fail" in m.lower() or "Error" in m or "wtns" in m.lower() or "WITNESS" in m)[:300]
        if not res["detail"].strip().endswith(":"):
            pass
    return res


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="", help="substring filter on circuit label")
    ap.add_argument("--no-proofs", action="store_true")
    ap.add_argument("--no-soundness", action="store_true")
    args = ap.parse_args()

    circuits = method_circuits() + synthetic_circuits()
    if args.only:
        circuits = [t for t in circuits if args.only in t[1]]
    RESULTS.mkdir(parents=True, exist_ok=True)
    WORK.mkdir(parents=True, exist_ok=True)
    rng = random.Random(SEED)
    rows = []
    t0 = time.time()
    for family, label, c in circuits:
        print(f"[{time.time() - t0:7.1f}s] {label} ...", flush=True)
        row = run_one(family, label, c, rng, proofs=not args.no_proofs)
        rows.append(row)
        print(f"    {row['status']} circom={row['circom_constraints']} pred={row['r1cs_predicted']} "
              f"acir={row['acir_opcodes']} gates={row['bb_gates']} {row['error'][:200]}", flush=True)
        with open(RESULTS / "crosscheck.csv", "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=COLUMNS)
            w.writeheader()
            w.writerows(rows)

    sound = []
    if not args.no_soundness:
        by = {label: c for _, label, c in circuits}
        for label in ["exp_rr_pwp_s4_d4", "sqrt_hint", "ln_rr_pwp_s4_d3"]:
            if label not in by:
                continue
            c = by[label]
            if label.startswith("exp_rr"):
                # first hint of exp_rr is the range-reduction quotient k_off
                idx = 0
            else:
                idx = 0
            print(f"soundness {label} hint {idx} ...", flush=True)
            sound.append(soundness(label, c, idx, rng))
    write_summary(rows, sound, time.time() - t0)


def write_summary(rows: list[dict], sound: list[dict], elapsed: float) -> None:
    lines = []
    lines.append("Cross-check summary (Python interpreter vs Circom witness vs Noir execute)")
    lines.append(f"seed={SEED}, inputs per circuit = 2 endpoints + {N_RANDOM} random, total time {elapsed:.0f}s")
    lines.append("")
    n_pass = sum(r["status"] == "PASS" for r in rows)
    lines.append(f"circuits: {len(rows)}   PASS: {n_pass}   FAIL/ERROR: {len(rows) - n_pass}")
    lines.append("")
    hdr = f"{'circuit':34s} {'status':6s} {'circom=':>8s} {'pred':>8s} {'ratio':>6s} {'acir':>7s} {'gates':>8s} circom noir g16 bb"
    lines.append(hdr)
    for r in rows:
        lines.append(
            f"{r['name']:34s} {r['status']:6s} {str(r['circom_constraints']):>8s} {str(r['r1cs_predicted']):>8s} "
            f"{str(r['ratio_actual_over_predicted']):>6s} {str(r['acir_opcodes']):>7s} {str(r['bb_gates']):>8s} "
            f"{'ok' if r['circom_match'] is True else str(r['circom_match']):>6s} "
            f"{'ok' if r['noir_match'] is True else str(r['noir_match']):>4s} "
            f"{str(r['g16_verify_ok']):>5s} {str(r['bb_verify_ok']):>5s}")
    errs = [r for r in rows if r["status"] != "PASS"]
    if errs:
        lines.append("")
        lines.append("Failures:")
        for r in errs:
            lines.append(f"  {r['name']}: {r['error'] or r['mismatch_detail']}")
    ratios = [r["ratio_actual_over_predicted"] for r in rows if r["ratio_actual_over_predicted"] != ""]
    if ratios:
        lines.append("")
        lines.append(f"actual/predicted R1CS ratio: min {min(ratios):.3f}  max {max(ratios):.3f}  "
                     f"median {sorted(ratios)[len(ratios) // 2]:.3f}")
    lines.append("")
    lines.append("Soundness spot checks (first hint of the circuit set to witness+1):")
    for s in sound:
        lines.append(f"  {s['circuit']} hint#{s['hint_index']}: control_ok={s['control_ok']} "
                     f"tampered_rejected={s['tampered_rejected']} :: {s['detail']}")
    (RESULTS / "crosscheck_summary.txt").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
