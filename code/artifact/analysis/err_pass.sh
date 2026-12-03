#!/usr/bin/env bash
# Post-pass (no timing): regenerate each config's witness (generators are unseeded, so this is a fresh
# sample of the same config) and compute honest approximation error in LSBs.
ART=/home/devmate/Documents/NT547/code/artifact
SRC=$ART/src
OUT=$ART/results/err_summary.csv
export PATH=$ART/.venv/bin:$PATH
echo "function,method,log_scale,honest_err_summary" > "$OUT"
cd "$SRC"
for F in sigmoid inv_exp; do
  for spec in "pade pade_gen.py pade_wits 16 3" "pade pade_gen.py pade_wits 32 5" \
              "gl_quad gl_gen.py gl_wits 16 4" "gl_quad gl_gen.py gl_wits 32 8" \
              "poly poly_gen.py poly_wits 16 5" "poly poly_gen.py poly_wits 32 13" \
              "lookup lookup_gen.py lookup_wits 16 8" "lookup lookup_gen.py lookup_wits 32 8"; do
    set -- $spec
    M=$1; G=$2; K=$3; SC=$4; P=$5
    python3 -I scripts/$G $F 100 $P $SC >/dev/null 2>&1 || { echo "$F,$M,$SC,GEN_FAILED" >> "$OUT"; continue; }
    E=$(python3 -I $ART/analysis/err_bits.py "$SRC" "$F" "$SC" "$K" 2>&1 | tail -1)
    echo "$F,$M,$SC,\"$E\"" >> "$OUT"
  done
done
echo ERR_DONE
