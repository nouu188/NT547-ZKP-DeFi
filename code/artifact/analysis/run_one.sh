#!/usr/bin/env bash
# usage: run_one.sh <function> <method> <log_scale> <witness_key> <gen_script> <gen_param...>
# Generates the witness with the artifact generator, runs run_prover.py 5x (timed), then gate-profiles once.
set -u
FUNC=$1; METHOD=$2; SCALE=$3; WKEY=$4; GEN=$5; shift 5
ART=/home/devmate/Documents/NT547/code/artifact
SRC=$ART/src
RES=$ART/results
LOGD=$RES/${LOGSUB:-logs}
mkdir -p "$LOGD"
TAG="${FUNC}_${METHOD}_${SCALE}"
CSV=${BENCH_CSV:-$RES/bench.csv}
export PATH=$ART/.venv/bin:${NARGO_DIR:-/home/devmate/.nargo/bin}:${BB_DIR:-/home/devmate/.bb}:$PATH
cd "$SRC" || exit 1
PARAM="$*"
python3 -I "scripts/$GEN" "$FUNC" 100 "$@" "$SCALE" > "$LOGD/${TAG}_gen.log" 2>&1 || { echo "GEN FAILED $TAG"; exit 1; }
ERR=$(python3 -I "$ART/analysis/err_bits.py" "$SRC" "$FUNC" "$SCALE" "$WKEY" 2>&1 | tail -1)
for rep in 1 2 3 4 5; do
  L="$LOGD/${TAG}_rep${rep}.log"
  python3 -I scripts/run_prover.py "$METHOD" > "$L" 2>&1
  rc=$?
  pk=$(grep -oP "Proving Key Time: \K[0-9.]+" "$L")
  pr=$(grep -oP "Prover Time:\s+\K[0-9.]+" "$L")
  vf=$(grep -oP "Verifier Time:\s+\K[0-9.]+" "$L")
  pb=$(grep -oP "Proof Size:\s+\K[0-9]+" "$L")
  echo "$FUNC,$METHOD,$SCALE,\"$PARAM\",$rep,$pk,$pr,$vf,$pb,\"$ERR\",rc=$rc" >> "$CSV"
done
# gate count (not timed): execute-only + noir-profiler
python3 -I scripts/run_prover.py "$METHOD" --execute-only --profile-gates > "$LOGD/${TAG}_gates.log" 2>&1
echo "gates for $TAG: see $LOGD/${TAG}_gates.log"
