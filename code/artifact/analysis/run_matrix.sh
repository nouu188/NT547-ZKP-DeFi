#!/usr/bin/env bash
# Matrix of configs from the artifact's own run_all.py defaults (sigmoid and inv_exp = e^{-x}), scales 16 and 32.
R=/home/devmate/Documents/NT547/code/artifact/analysis/run_one.sh
L=/tmp/claude-1002/s/893103802001/scratchpad/bench.lock
for F in sigmoid inv_exp; do
  flock "$L" "$R" $F pade 16 pade_wits pade_gen.py 3
  flock "$L" "$R" $F pade 32 pade_wits pade_gen.py 5
  flock "$L" "$R" $F gl_quad 16 gl_wits gl_gen.py 4
  flock "$L" "$R" $F gl_quad 32 gl_wits gl_gen.py 8
  flock "$L" "$R" $F poly 16 poly_wits poly_gen.py 5
  flock "$L" "$R" $F poly 32 poly_wits poly_gen.py 13
  flock "$L" "$R" $F lookup 16 lookup_wits lookup_gen.py 8
  flock "$L" "$R" $F lookup 32 lookup_wits lookup_gen.py 8
done
echo MATRIX_DONE
