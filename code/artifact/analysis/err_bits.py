# Honest-witness approximation error, in fixed-point LSBs, from the artifact's Prover.toml.
# Usage: python3 -I err_bits.py <src_dir> <function> <log_scale> <exp_key>
import sys, math, toml, mpmath
mpmath.mp.dps = 100
P = 21888242871839275222246405745257275088548364400416034343698204186575808495617
src, func, s, key = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4]
S = mpmath.power(2, s)
f = {"sigmoid": lambda x: 1/(1+mpmath.exp(-x)), "inv_exp": lambda x: mpmath.exp(-x)}[func]
def signed(v):
    v = int(v) % P
    return v - P if v > P // 2 else v
d = toml.load(f"{src}/Prover.toml")
wk = key if key.endswith("_wits") else key + "_wits"
rows = d.get(wk)
if not isinstance(rows, list):
    print("no witness rows under", wk); sys.exit(1)
errs = []
for r in rows:
    io = r["inp_struct"] if "inp_struct" in r else r
    x = mpmath.mpf(signed(io["x"])) / S
    y = signed(io["y"])
    exact = f(x) * S
    errs.append(abs(mpmath.mpf(y) - exact))
mx = max(errs)
print(f"n={len(rows)} max_err_lsb={mpmath.nstr(mx,6)} max_err_bits={mpmath.nstr(mpmath.log(mx,2),4) if mx>0 else '-inf'}")
