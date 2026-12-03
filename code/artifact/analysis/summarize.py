# Median over 5 reps per config; per-call prover time = total / 100 (circuit has 100 calls).
import csv, re, statistics as st, glob, os, sys
ART = "/home/devmate/Documents/NT547/code/artifact"
rows = list(csv.DictReader(open(f"{ART}/results/bench.csv")))
groups = {}
for r in rows:
    groups.setdefault((r["function"], r["method"], r["log_scale"]), []).append(r)
def med(xs): return st.median([float(x) for x in xs]) if xs else None
out = []
for (f, m, s), rs in groups.items():
    pk = med([r["pk_ms"] for r in rs if r["pk_ms"]])
    pr = med([r["prover_ms"] for r in rs if r["prover_ms"]])
    vf = med([r["verifier_ms"] for r in rs if r["verifier_ms"]])
    pb = med([r["proof_bytes"] for r in rs if r["proof_bytes"]])
    gl = f"{ART}/results/logs/{f}_{m}_{s}_gates.log"
    gates = None
    if os.path.exists(gl):
        mm = re.search(r"Circuit size: (\d+)", open(gl).read())
        gates = int(mm.group(1)) if mm else None
    out.append((f, m, int(s), len(rs), pk, pr, pr/100 if pr else None, vf, pb, gates))
w = csv.writer(sys.stdout)
w.writerow(["function","method","log_scale","n","median_pk_ms","median_total_prove_ms","median_prove_ms_per_call","median_verify_ms","median_proof_bytes","circuit_size_gates"])
for o in sorted(out, key=lambda t:(t[0],t[1],t[2])): w.writerow(o)
