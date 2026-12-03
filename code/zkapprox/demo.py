"""Summary table for the Python core: predicted R1CS, depth, and measured error per method/config.

Run:  code/.venv/bin/python -m zkapprox.demo   (from code/)
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

if __package__ in (None, ""):  # allow `python zkapprox/demo.py`
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from zkapprox import errors  # noqa: E402
from zkapprox.methods import (  # noqa: E402
    DOMAINS,
    build_exp_rr,
    build_gpoly,
    build_ln_rr,
    build_lut,
    build_pwp,
    build_sigmoid_expdiv,
    build_sigmoid_sym,
    build_sqrt_hint,
)

F = 32

ROWS = [
    ("exp", "lut", "s=8", lambda: build_lut("exp", DOMAINS["exp"], F, s=8)),
    ("exp", "gpoly", "d=10", lambda: build_gpoly("exp", DOMAINS["exp"], F, d=10)),
    ("exp", "pwp", "s=6 d=4", lambda: build_pwp("exp", DOMAINS["exp"], F, s=6, d=4)),
    ("exp", "exp_rr/poly", "d=8", lambda: build_exp_rr(DOMAINS["exp"], F, inner="poly", d=8)),
    ("exp", "exp_rr/pwp", "s=4 d=4", lambda: build_exp_rr(DOMAINS["exp"], F, inner="pwp", s=4, d=4)),
    ("exp", "exp_rr/pade", "m=4", lambda: build_exp_rr(DOMAINS["exp"], F, inner="pade", m=4)),
    ("exp", "exp_rr/gl", "n=8", lambda: build_exp_rr(DOMAINS["exp"], F, inner="gl", n=8)),
    ("ln", "lut", "s=8", lambda: build_lut("ln", DOMAINS["ln"], F, s=8)),
    ("ln", "gpoly", "d=10", lambda: build_gpoly("ln", DOMAINS["ln"], F, d=10)),
    ("ln", "pwp", "s=6 d=4", lambda: build_pwp("ln", DOMAINS["ln"], F, s=6, d=4)),
    ("ln", "ln_rr/poly", "d=8", lambda: build_ln_rr(DOMAINS["ln"], F, inner="poly", d=8)),
    ("ln", "ln_rr/pwp", "s=4 d=4", lambda: build_ln_rr(DOMAINS["ln"], F, inner="pwp", s=4, d=4)),
    ("ln", "ln_rr/gl", "n=8", lambda: build_ln_rr(DOMAINS["ln"], F, inner="gl", n=8)),
    ("sqrt", "lut", "s=8", lambda: build_lut("sqrt", DOMAINS["sqrt"], F, s=8)),
    ("sqrt", "gpoly", "d=10", lambda: build_gpoly("sqrt", DOMAINS["sqrt"], F, d=10)),
    ("sqrt", "pwp", "s=6 d=4", lambda: build_pwp("sqrt", DOMAINS["sqrt"], F, s=6, d=4)),
    ("sqrt", "sqrt_hint", "-", lambda: build_sqrt_hint(DOMAINS["sqrt"], F)),
    ("sigmoid", "lut", "s=8", lambda: build_lut("sigmoid", DOMAINS["sigmoid"], F, s=8)),
    ("sigmoid", "gpoly", "d=10", lambda: build_gpoly("sigmoid", DOMAINS["sigmoid"], F, d=10)),
    ("sigmoid", "sym/pwp", "s=5 d=3", lambda: build_sigmoid_sym(DOMAINS["sigmoid"], F, s=5, d=3)),
    ("sigmoid", "sym/pwp", "s=5 d=4", lambda: build_sigmoid_sym(DOMAINS["sigmoid"], F, s=5, d=4)),
    ("sigmoid", "expdiv", "exp_rr/pwp s=4 d=4",
     lambda: build_sigmoid_expdiv(DOMAINS["sigmoid"], F)),
]


def _fmt(v, spec):
    return "-" if v is None else format(v, spec)


def main() -> None:
    header = (f"{'func':8s} {'method':13s} {'config':20s} {'R1CS':>8s} {'depth':>5s} {'depth_all':>9s} "
              f"{'max_abs_err':>12s} {'err_bits':>8s} {'max_rel_err':>12s} {'rel_bits':>8s} "
              f"{'points':>6s} {'sec':>5s}")
    print(f"Python core summary, f = {F} (predicted R1CS = Section 2 cost table; err metrics per Section 6)")
    print("depth = multiplicative depth on the output path; depth_all = max over all nodes incl. checks")
    print(header)
    print("-" * len(header))
    for func, method, cfg, build in ROWS:
        t0 = time.time()
        circ = build()
        st = circ.stats()
        res = errors.measure(circ)
        dt = time.time() - t0
        print(f"{func:8s} {method:13s} {cfg:20s} {st['r1cs_predicted']:8d} {st['depth_out']:5d} "
              f"{st['depth_max']:9d} "
              f"{res['max_abs_err']:12.3e} {res['err_bits']:8.2f} {_fmt(res['max_rel_err'], '12.3e'):>12s} "
              f"{_fmt(res['rel_err_bits'], '8.2f'):>8s} {res['n_points']:6d} {dt:5.1f}",
              flush=True)


if __name__ == "__main__":
    main()
