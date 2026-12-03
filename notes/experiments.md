# Experiments Log

For each run: date, goal, configuration (versions, parameters, hardware), command, raw result file location, outcome, notes.
Numbers in the paper must be traceable to an entry here.

## 2026-12-03 — Run C1: mixed error metric and composable cores (Tasks 1 and 2)

- Goal: add the mixed metric e_mix = |yhat - y| / max(1, |y|) (max_mix_err, mix_err_bits) to errors.py; make the optimizer target eps apply to max_mix_err (abs kept as an option); refactor methods.py into composable cores (lut_core, pwp_core, exp_rr_core with f_in != f_out, ln_rr_core, sqrt_core, div_core, div_pow2_core, sigmoid_sym_core, sigmoid_expdiv_core); builders call the cores.
- Changed files: code/zkapprox/errors.py, methods.py, optimize.py, workloads.py (new), tests/test_core.py (one call now passes metric="abs"), tests/test_cores_mix.py (new).
- Regression check: `code/.venv/bin/python -m zkapprox.demo` run before the refactor (snapshot) and after; the first eight whitespace-separated fields of all 23 rows (through err_bits, including R1CS, depth and max_abs_err) are identical. results/demo_core.txt was not regenerated.
- Command: `code/.venv/bin/python -m pytest code/zkapprox/tests -q` -> 98 passed, 2 xfailed.
- Design notes: the mixed-metric pruning estimate in optimize.py is sampled (9 points per segment, divided by max(1, |f|)) and prunes at 2 eps, as the abs estimate did. exp_rr with the pwp inner uses the guard g for the Horner scale; pade and gl inners require f_in == f_out.
- Engineering findings: (i) for exp_rr with a 2^k multiplier of 8 bits the bit-product 2^koff has a static bound 2^255 > 2^250, so _two_pow uses one lookup table for >= 8 bits (static bound 2^khi); (ii) with a 118-bit reduced input, lazy rescaling lets the Horner scale grow past 2^250, so the Uniswap circuit uses naive mode; (iii) reporting a guard value at the output scale truncates it to ~2^-48 relative at tick -887272, so the Uniswap guard uses 64 extra bits.

## 2026-12-03 — Run C3: optimizer sweeps, r1cs backend (Task 3)

- Goal: frontier and best configs per (func, family, eps in {2^-12, 2^-20}) on max_mix_err; lazy vs naive ablation; RR on/off at matched error. f = 32. exp [-16,16) and ln [2^-8,2^16) with pwp and rr+pwp; sqrt [0,2^16) with pwp and the isqrt hint; sigmoid [-16,16) with gpoly, sym+pwp and expdiv. s in 0..8, d in 1..10, modes naive and lazy (gpoly rows have s = 0).
- Command: `code/.venv/bin/python bench/sweeps.py --workers 14` (final run; first run identical except for the unbuildable log). Log: scratchpad only. Hardware: 16 cores, 30 GB RAM.
- Output: code/results/sweep_r1cs.csv (1275 buildable configs; 6 unbuildable: lazy, exp rr+pwp s in {7,8} d in {9,10} and sigmoid expdiv s in {7,8} d in {9,10}, all rejected by the 2^250 bound), code/results/best_r1cs.csv, code/results/ablation_rescale.csv (634 naive/lazy pairs), code/results/ablation_rr.csv.
- Best per (func, family, eps), r1cs (mixed error):
  - exp pwp: 2^-12 -> s=6 d=3 lazy, 305 (2.49e-5); 2^-20 -> s=6 d=4 lazy, 338 (6.28e-7).
  - exp rr+pwp: 2^-12 -> s=5 d=1 lazy, 364 (6.17e-5); 2^-20 -> s=5 d=2 lazy, 405 (1.61e-7).
  - ln pwp: infeasible at both eps (best mixed error over the grid 0.84 at s=8 d=6): uniform segments over 24 octaves.
  - ln rr+pwp: 2^-12 -> s=4 d=1 lazy, 349 (2.34e-4); 2^-20 -> s=5 d=2 lazy, 407 (3.07e-7).
  - sqrt pwp: infeasible (best 0.98). sqrt hint: 173 R1CS, exact floor, max_mix 4.3e-11 at both eps.
  - sigmoid gpoly: infeasible (best 0.082 at d=9). sigmoid sym+pwp: 2^-12 -> s=5 d=2 lazy, 290; 2^-20 -> s=5 d=4 lazy, 356. sigmoid expdiv: 2^-12 -> s=4 d=1 lazy, 522; 2^-20 -> s=4 d=2 lazy, 563.
- Ablation rescale (lazy vs naive at the same s,d): median saving 3.4% of R1CS over all pairs (exp 8.3%, sigmoid 6.2%, ln -0.6%, sqrt -6.8%); lazy is cheaper in 342 of 634 pairs and dearer in the rest (up to 272%, where the wider coefficient columns cost more range-check bits). Lazy is more accurate in 69 pairs and naive in 76 (accuracy differs by up to 4.7 bits). Median truncations per circuit: naive 7, lazy 3.
- RR on/off at matched eps (ablation_rr.csv): exp: direct pwp is cheaper than rr+pwp at both eps (305 vs 364, 338 vs 405, ratio 1.19-1.20). ln: direct pwp infeasible at both eps; RR is the only feasible option.
- Note: all numbers come from the sweep CSV; the 2^-20 exp pwp entry (338) matches the demo table row s=6 d=4 (338).

## 2026-12-03 — Run C5: DeFi workloads W1 (Balancer) and W2 (Uniswap v3) (Task 4)

- Goal: predicted R1CS and accuracy of the W1 out-given-in circuit (three variants) and the W2 sqrtPriceX96 circuits ('ours' via exp_rr_core with output scale 96, and the Q96 TickMath port), on the same trades and ticks as defi_refs.py.
- Command: `code/.venv/bin/python bench/workload_eval.py --workers 14`. Output: code/results/workloads_accuracy.csv (22 rows), code/results/workload_subfunc_search.csv (648 standalone configs, W1 sub-functions), code/results/workload_w2_search.csv (36 configs, W2 'ours' (s,d) on a sample of about 1,500 random ticks plus the extremes).
- W1 setup: f = 64; inputs Bi, Bo in [1e18, 1e27], Ai in [1, 3e26] with Ai <= 0.3 Bi enforced by range_check(3 Bi - 10 Ai, 92 bits); trades replicate defi_refs.balancer_error_report (one random.Random(20261203) stream: 2000 trades for 50/50, then 2000 for 80/20). The port-vs-exact row reproduces the defi_refs values (7.34e-15 and 7.16e-15). Sub-function (s,d) chosen as the cheapest config with max_mix_err <= 2^-50 (all six met it): adaptive ln s=5 d=5 (1103 R1CS standalone), exp s=6 d=4 (50/50) and s=8 d=4 (80/20); generic_rr ln_rr s=8 d=4, exp_rr s=7 d=4 for both pools; lut s = 12. Lazy mode only.
- W1 results (max relative error vs exact; median; fraction where the circuit pays more than exact; predicted R1CS; depth):
  - 50/50: adaptive 2.16e-12 / 2.09e-15 / 0.489 / 3215 / 21; generic_rr 8.24e-13 / 2.08e-15 / 0.477 / 3623 / 26; lut 0.282 / 2.27e-4 / 0.489 / 9681 / 25.
  - 80/20: adaptive 3.44e-13 / 4.27e-16 / 0.504 / 3416 / 23; generic_rr 7.85e-13 / 3.87e-16 / 0.514 / 3634 / 26; lut 0.397 / 1.75e-4 / 0.485 / 9687 / 25.
  - Balancer port vs exact: 7.34e-15 / 4.07e-18 / 0.000 (50/50); 7.16e-15 / 6.07e-18 / 0.000 (80/20). Circuit outputs are never negative in these runs. The adaptive circuit vs the port: max 2.17e-12 (50/50), 3.37e-13 (80/20).
- W2 setup: input tick integer; 'ours' = exp_rr_core(f_in = 110, f_out = 96, pwp inner s = 8, d = 8, naive, g = 8, g_out = 16, ceil at the output, 64 guard bits). The cheapest config with guard relative error <= 2^-90 on the sample is s=8 d=8 (3390 R1CS; the cheaper (4,8), (2,12) etc. miss the target). 'port' = TickMath bit product at Q96 (20 bits, one mul and trunc(96) each, reciprocal by long division). Tick sets as in defi_refs: 20001 evenly spaced incl. MIN/MAX (set A) and -999..999 (set B).
- W2 results (exact = mpmath 80 digits; tickmath = defi_refs Python port; output is the integer y):
  - ours, set A: max relative error of y vs exact 2.28e-10 (one-unit integer rounding at the tiny end, ceil), median 7.2e-29; guard (2^-64 units, unrounded) max relative error 7.6e-29 (2^-93.4); bit-exact equality with TickMath 51.1% (TickMath's own error at large positive ticks is ~2^-64 relative, max 4.7e-20 vs ours); 3390 R1CS, depth 17.
  - ours, set B: max relative error 1.32e-29, median 6.2e-30, guard max 8.9e-32; bit-exact with TickMath 99.6%.
  - port, set A: max relative error 2.23e-10, median 2.05e-20, bit-exact with TickMath 0.01% (Q96 resolution), 5992 R1CS, depth 22.
  - port, set B: max relative error 1.18e-28; bit-exact with TickMath 1.8%.
- Deviations from the brief (recorded in workloads.py docstring): (a) the reciprocal of the port uses div_pow2_core (long division of 2^192) because the numerator 2^192 exceeds the 2^126 hint cap; div_core handles any numerator up to the cap and in chunks above it. (b) The port cannot reproduce TickMath's round-up at Q96 (no fractional bits); its output is floored per step. (c) 'ours' is naive-mode: lazy overflows the field at scale 118. (d) The 2^-90 target is met on the guard value; the integer output is bounded by its own quantization (2^-32 at the smallest sqrt-price).

## 2026-12-03 — Run C6: W1 cancellation-free variants ('cancelfree', 'cancelfree_safe')

- Goal: remove the catastrophic cancellation of W1 ('adaptive' max relative error 2.16e-12 at 50/50, 49% overpay). Ao = Bo v H(v), with u = Ai/(Bi+Ai), v = w u L(u), L(u) = -ln(1-u)/u (smooth, L(0) = 1) and H(v) = (1 - e^-v)/v (smooth, H(0) = 1). No subtraction of nearly equal values remains. The safe variant subtracts ceil(delta Ao) for a stated delta.
- Changed files: code/zkapprox/workloads.py (cancelfree_core, balancer_cancelfree, L_ref, H_ref, constants CF_*), code/bench/workload_eval.py (cf_sub_search, validation set, cf_rows; new flag --only-cancelfree, which replaces only the cancelfree rows and keeps the other rows), code/zkapprox/tests/test_cancelfree.py (new, 12 tests). workloads_accuracy.csv gained a `delta` column (blank for old rows) and 13 rows. New file results/workload_cancelfree_search.csv (432 standalone L/H configs).
- Command: `code/.venv/bin/python bench/workload_eval.py --only-cancelfree --workers 14` (about 1 min on 16 cores). Tests: `code/.venv/bin/python -m pytest code/zkapprox/tests -q` -> 110 passed, 2 xfailed.
- Scales (deviation from the brief, recorded): u and v at scale 100 (not 64: u as small as 2^-90 rounds to zero at 64; not 110: 100 bits give Ao an error below 0.01 wei at Bo = 1e27, w = 4, and save one long-division chunk). L and H at scale 64 (outputs in [1, 1.14] and [0.6, 1]).
- Sub-function search (mixed = absolute here, since |L| >= 1 and |H| <= 1, on the Section 6-style grid; target 2^-56, cheapest meeting it; pwp lazy):
  L(u) on [0, 3/13 + 2^-40]: s=6, d=5, 1434 R1CS, max abs 1.11e-18.
  H(v) on [0, w ln 1.3 + 2^-40]: w=1 -> s=5, d=5 (1391, 1.45e-18); w=4 -> s=7, d=5 (1496, 1.45e-18); w=1/4 -> s=3, d=5 (1357, 1.45e-18). Output quantization 2^-64 bounds these.
- Validation set (seed 1234, 5000 random trades per pool, plus 42 edge trades per pool: Bi in {1e18, 5e26, 1e27}, Ai in {1, 2, 1e6, Bi/1e9, Bi/1000, 0.3Bi - 1, 0.3Bi}, Bo in {1e18, 1e27}; 5042 trades per pool). Max relative error over trades with exact Ao >= 1e15 wei: cancelfree 2.77e-18 (50/50), 2.50e-16 (80/20), 4.47e-18 (20/80). The 2.50e-16 is a single trade whose exact value is 3999999999990000.00000002 wei and whose output is one wei below it (1-wei floor at 4e15 wei). The approximation error at that trade is not measured separately; the other pools' maxima (2-4e-18) indicate the scale.
- delta: delta = 4 x 2.50e-16 = 1.0000000e-15, stored as ceil(delta 2^64)/2^64 = 18447/2^64 = 1.000014e-15 (workloads.CF_DELTA_NUM). Safe variant: Ao_safe = Ao - ceil(delta_num Ao / 2^64) (non-negative for every Ao >= 0 since delta < 1). Validation: overpay (Ao_safe > exact) on 0 of 5042 trades for each of the three pools.
- Test set (2000 trades per pool, the existing draws; the 20/80 pool is the new third draw, appended after the two existing pools so their draws are unchanged):

| variant | pool | max rel err (exact) | median rel err | overpay fraction (exact) | R1CS | delta |
|---|---|---|---|---|---|---|
| cancelfree | 50/50 (w=1) | 2.161e-18 | 8.578e-19 | 0.5270 | 4753 | - |
| cancelfree_safe | 50/50 (w=1) | 1.002e-15 | 9.999e-16 | 0.0000 | 4888 | 1.000014e-15 |
| cancelfree | 80/20 (w=4) | 1.721e-18 | 7.435e-19 | 0.5130 | 4864 | - |
| cancelfree_safe | 80/20 (w=4) | 1.002e-15 | 1.000e-15 | 0.0000 | 5001 | 1.000014e-15 |
| cancelfree | 20/80 (w=0.25) | 2.309e-18 | 8.842e-19 | 0.5080 | 4715 | - |
| cancelfree_safe | 20/80 (w=0.25) | 1.002e-15 | 1.000e-15 | 0.0000 | 4848 | 1.000014e-15 |
| balancer_port (defi_refs) | 50/50 | 7.345e-15 | 4.066e-18 | 0.0000 | - | - |
| balancer_port (defi_refs) | 80/20 (w=4) | 7.162e-15 | 6.073e-18 | 0.0000 | - | - |
| balancer_port (defi_refs) | 20/80 (w=0.25) | 4.305e-10 | 2.857e-13 | 0.0000 | - | - |

  For comparison, the previous W1 'adaptive' variant (3215 R1CS at 50/50) had max 2.158e-12 and overpay 0.4885. The safe variant against the port: overpay 0.0020 (50/50), 0.0010 (80/20), 1.0000 (20/80), because the port itself is off by up to 4.3e-10 there.
- Findings: (i) The cancellation is removed: the approximation error is now about 2^-58 to 2^-59 at large outputs, about 3000x below the port on the 50/50 and 80/20 pools (7.3e-15 vs 2.2e-18). (ii) The max relative error on the validation set is set by the integer floor, not by the approximation; delta is therefore about 250-500 times the approximation maxima of 2-4e-18 (a conservative choice). (iii) The Balancer port (Python port in defi_refs) at w = 0.25 has max relative error 4.3e-10 and median 2.9e-13 on the 2000-trade set: its pow has an absolute error of about 1e-14 on a value near 1, and the complement 1 - pow amplifies it on small trades (worst trade: Ai/Bi = 9.3e-5, absolute error 6.2e12 wei on Bo = 6.2e26). This is the same cancellation as cause 1, inside the port. (iv) Cost: the two sub-circuits L and H dominate (about 2,900 of about 4,800 R1CS); the division for u (three long-division chunks) and the wide truncations of the final products account for the rest. The variant is about 1.5x the adaptive cost (3215 R1CS at 50/50).
- Caveats: (a) delta is validated, not proven, for the safe variant: the proof sketch (floor-level and approximation errors are both below delta times the output) assumes the approximation error of the integer value is below delta, which the validation supports with a margin of at least 250x over the approximation maxima. (b) The relative error of outputs below 1e15 wei is dominated by the integer floor and is not claimed. (c) The Balancer port figures are from the Python port in defi_refs, not from the on-chain contract.

## 2026-12-03 — Run W3: Black-Scholes call (third DeFi workload), accuracy and R1CS

- Goal: circuit for C = S Phi(d1) - K e^{-rT} Phi(d2) at scale f = 48 with four variants (adaptive, generic_rr, lut_phi, logistic_phi); accuracy on 2000 random inputs (seed 547) and 84 edge cases against mpmath (dps 50).
- Design (code/zkapprox/workloads.py, bs_circuit): S, K integers in [1, 10^6] (price units); sigma, T, r at scale 48. In-circuit 0 <= 2S-K < 2^21 and 0 <= 2K-S < 2^21 (0.5 <= S/K <= 2). m = S/K by div_core; ln m by pwp (or ln_rr_core); sigma sqrt(T) from sqrt_core (exact floor) and trunc; num = ln m + (r + sigma^2/2) T; d1 = (floor((num + 32 sT) 2^f / sT) - 32 2^f) with num + 32 sT range-asserted >= 0 and q in [0, 2^(f+6)) (|d1| < 32 by range check); d2 by the same range check on q - sT. Phi by sym_fold_core (new generic helper in methods.py; sigmoid_sym_core unchanged). C = S Phi(d1) - trunc(K disc Phi(d2), 48), signed, not clamped.
- Bound: |ln m| <= ln 2, sigma sqrt T >= 0.2 sqrt(7/365) = 0.02770, r/sigma <= 0.5, sqrt T <= 1, so d1 in [-25.0, 26.5] and |d2| <= |d1| + sigma sqrt T < 29; hence |d| < 32 (the range checks are then satisfied on every valid input).
- Sub-function search (workload_eval.py, 2^-40 mixed-error target on the Section 6-style grid; output results/workload_bs_subfunc_search.csv): ln pwp s=8 d=4 (812 standalone R1CS, max 3.54e-13); ln_rr pwp s=8 d=3 (715, 4.51e-13); exp pwp on [-0.1,0] s=5 d=3 (329, 7.90e-14); exp_rr pwp s=8 d=3 (764, 7.91e-14); Phi sym-fold pwp s=8 d=6 (1415, 7.22e-14); logistic(1.702 x) sym-fold pwp s=8 d=6 (1415, 4.94e-13). All six met the target.
- Command: `code/.venv/bin/python bench/workload_eval.py --only-bs --workers 14`. Log: code/results/logs/w3_bs_eval.log. Output rows: code/results/workloads_accuracy.csv (W3_blackscholes, 10 rows; the other rows are unchanged).
- Tests: `code/.venv/bin/python -m pytest code/zkapprox/tests -q` -> 119 passed, 2 xfailed (new file code/zkapprox/tests/test_bs.py, 9 tests).
- Accuracy (normalised error = |C_hat - C|/S; max_abs in price units; overpay = fraction with C_hat > C; R1CS = predicted):

| variant | set | max |C_hat-C|/S | median | max abs (price) | overpay | R1CS pred | depth |
|---|---|---|---|---|---|---|---|
| adaptive | random 2000 | 1.593e-13 | 3.117e-14 | 1.30e-7 | 0.4555 | 5137 | 18 |
| adaptive | edge 84 | 1.528e-13 | 2.665e-14 | 1.52e-7 | 0.5595 | 5137 | 18 |
| generic_rr | random 2000 | 1.577e-13 | 3.111e-14 | 1.38e-7 | 0.4490 | 5477 | 18 |
| generic_rr | edge 84 | 1.671e-13 | 3.146e-14 | 1.64e-7 | 0.6786 | 5477 | 18 |
| lut_phi (s=10) | random 2000 | 1.183e-2 | 2.226e-3 | 9.55e3 | 0.4885 | 4803 | 14 |
| lut_phi (s=10) | edge 84 | 7.439e-3 | 1.049e-4 | 7.44e3 | 0.6071 | 4803 | 14 |
| logistic_phi | random 2000 | 1.944e-2 | 7.512e-3 | 1.84e4 | 0.6525 | 5137 | 18 |
| logistic_phi | edge 84 | 1.863e-2 | 3.654e-3 | 1.86e4 | 0.7381 | 5137 | 18 |
| A&S 26.2.17 float64 (non-ZK) | random 2000 | 1.927e-7 | 5.512e-8 | 0.130 | 0.5225 | - | - |
| A&S 26.2.17 float64 (non-ZK) | edge 84 | 1.413e-7 | 4.813e-8 | 0.141 | 0.4524 | - | - |

- Findings: the two fold-based variants reach about 1.6e-13 (the 2^-40 sub-function targets are met; the composed error is about 1.6e-13, roughly six orders of magnitude below the A&S float64 reference). The LUT (s=10 midpoints) and logistic shortcut errors are set by the approximation itself (about 1e-2 for the logistic shortcut, as expected). Overpay fractions near 0.5 are expected for a near-unbiased error. The A&S reference uses the constants b0..b5 quoted by the Wikipedia 'Normal distribution' article (citing A&S 26.2.17, error bound 7.5e-8); the A&S page itself is an image and could not be read. The A&S row is a float64 reference, not ZK.
- Caveat: max_mix_err is left blank for W3 (the mixed metric is not defined for the price); the normalised error is stored in max_rel_err.

## 2026-12-03 — Run E5: W3 proving (Groth16 and UltraHonk)

- Goal: prove the four W3 variants exactly as E4 (3-input correctness against the interpreter, 1 warm-up + 5 repetitions, ACIR, UltraHonk gates, bb prove and verify).
- Command: `code/.venv/bin/python bench/run.py --exp E5` (log code/results/logs/E5.log, 63 s total). Output: code/results/bench_e5.csv (4 rows); bench_all.csv rebuilt (282 rows).
- Configuration: the (s, d) of each piece are read from workload_bs_subfunc_search.csv by the 2^-40 rule (see Run W3). Ptau: pot14_final.ptau for all four (circom constraints below 16384).
- Hardware and environment: as in code/results/bench_env.txt.
- Correctness: PASS for all four (3 inputs; circom witness and nargo execute equal the interpreter). Groth16 and UltraHonk verification ok for all four.

| variant | circom constraints (measured) | R1CS pred | ACIR opcodes | UH gates | Groth16 prove med (s) | Groth16 verify med (s) | proof (B) | bb prove med (s) | bb verify med (s) | bb proof (B) |
|---|---|---|---|---|---|---|---|---|---|---|
| adaptive | 6289 | 5137 | 2424 | 13143 | 0.4506 | 0.2791 | 806 | 0.1495 | 0.0109 | 14656 |
| generic_rr | 6883 | 5477 | 3602 | 15142 | 0.4667 | 0.2783 | 807 | 0.1554 | 0.0092 | 14656 |
| lut_phi | 7442 | 4803 | 1787 | 11683 | 0.4763 | 0.2850 | 803 | 0.1438 | 0.0109 | 14656 |
| logistic_phi | 6289 | 5137 | 3301 | 14020 | 0.4587 | 0.2805 | 802 | 0.1503 | 0.0070 | 14656 |

- Note: the predicted R1CS underestimates the measured circom count by 22 to 55 percent for these circuits (lut_phi most: 4803 vs 7442). The cost model is not calibrated on these structures; see F3.

## 2026-12-03 — Run F1: E4 proving rerun (stray compile overlapped the first run)

- Goal: re-measure E4 with no overlapping compile. Previous file kept as code/results/bench_e4_run1.csv; fresh file code/results/bench_e4.csv.
- Command: `code/.venv/bin/python bench/run.py --exp E4` (log code/results/logs/E4_rerun.log, 124 s).
- Circuit sizes are identical in both runs (circom constraints, ACIR and UH gates unchanged).
- Proving medians, run 1 -> rerun (change):

| row | Groth16 prove (s) | bb prove (s) |
|---|---|---|
| W1 50/50 adaptive | 0.417 -> 0.371 (-11.0%) | 0.110 -> 0.088 (-20.1%) |
| W1 50/50 generic_rr | 0.460 -> 0.426 (-7.3%) | 0.150 -> 0.109 (-27.1%) |
| W1 50/50 cancelfree | 0.526 -> 0.433 (-17.6%) | 0.122 -> 0.085 (-30.3%) |
| W1 50/50 cancelfree_safe | 0.532 -> 0.446 (-16.2%) | 0.116 -> 0.090 (-22.3%) |
| W1 80/20 adaptive | 0.486 -> 0.409 (-15.8%) | 0.138 -> 0.107 (-22.1%) |
| W1 80/20 generic_rr | 0.531 -> 0.436 (-17.8%) | 0.157 -> 0.127 (-19.1%) |
| W1 80/20 cancelfree | 0.524 -> 0.422 (-19.6%) | 0.124 -> 0.092 (-25.9%) |
| W1 80/20 cancelfree_safe | 0.597 -> 0.433 (-27.4%) | 0.136 -> 0.103 (-24.2%) |
| W2 ours | 0.523 -> 0.376 (-28.2%) | 0.158 -> 0.116 (-26.5%) |
| W2 port | 0.598 -> 0.437 (-27.0%) | 0.116 -> 0.089 (-23.6%) |

- Outcome: 9 of 10 Groth16 and bb prove medians changed by more than 10%, all downward (7 to 28 percent), consistent with the earlier stray compile having slowed run 1. Verify times changed by similar amounts (bb verify -5 to -48 percent).
- Not measured: the two W1 'lut' rows (s=12 lookup, 50/50 and 80/20) have status ERROR in both runs: circom stack overflow (exit -6), the same failure as F2; their timings are absent from both files.

## 2026-12-03 — Run F2: circom LUT s=12 retry with unlimited stack

- Goal: retry E3-sigmoid_lut_s12 (B1, B4) after the stack overflow (exit -6) that affected all s=12 cases with the default 8 MiB stack.
- Command: `(ulimit -s unlimited; timeout 900 python ...)` (hard limit was already unlimited). Log: code/results/logs/F2_s12.log. Previous E3 file kept as code/results/bench_e3_before_f2.csv.
- Outcome: compiles. B1: circom 8283 constraints (predicted 4180), correct PASS, Groth16 prove 0.536 s, bb prove 0.159 s, compile 28.6 s total. B4: circom 33132 constraints (predicted 16720), correct PASS, Groth16 prove 1.124 s, bb prove 0.212 s, elapsed 94 s. Both rows replaced in code/results/bench_e3.csv (phase 'F2 retry (ulimit -s unlimited)').
- Not done: B16 (predicted 66880) and B64 (skipped by the 2^17 limit) were not retried. The W1 'lut' s=12 rows of E4 (same failure) were not retried either.
- Finding: the measured circom count is about twice the predicted R1CS for this LUT circuit (8283 vs 4180; 33132 vs 16720). This is the largest prediction gap recorded so far and is due to the lookup selector encoding.

## 2026-12-03 — Run F3: cost-model fit on all bench CSVs

- Goal: refit the cost model on E1 to E5 measured costs (code/bench/calibrate.py extended to read bench_e3.csv, bench_e4.csv, bench_e5.csv; the features are the same).
- Command: `code/.venv/bin/python bench/calibrate.py`. Output: code/results/cost_model_fit.txt.
- Data: 255 distinct circuits (E1 18, E2 210, E3 14, E4 9, E5 4).
- Results (in-sample):
  - UltraHonk gates: R^2 = 0.8207; median relative residual 0.189, max 0.677. Coefficients: intercept 4014.1, n_mul 288.3, range_check_bits -1.23, rc_trunc 351.0, lut_entries 1.73, n_hints -240.4, n_lin -120.1. The negative coefficients indicate collinearity; use with care.
  - Circom R1CS: R^2 = 0.999979; median relative residual 0.011, max 0.122.
  - The uncalibrated ULTRAHONK_PLACEHOLDER in optimize.py gives R^2 = -1.94 on this data.

## 2026-12-04 — Run E6: reproduction of the Sridhar et al. microbenchmark setting

- Goal: re-implement the Table 2 setting (e^{-x} and sigmoid on [-1,1), f in {16,32}) in our framework; Noir/UltraHonk main, Circom constraints (B=1) extra; compare reported and measured.
- New code: code/zkapprox/repro.py (builders, GL inverse checks, quadrature bounds), code/bench/repro_e6.py (driver). ir.py, emit_*.py, backend.py untouched. Existing tests: 119 passed, 2 xfailed.
- Command: `ulimit -s unlimited; code/.venv/bin/python bench/repro_e6.py` (log code/results/logs/E6.log, 1298 s). Timing: bb prove 1 warm-up + 5, verify 5, all under the fcntl lock on the shared bench lock.
- Outputs: code/results/bench_e6.csv (80 rows = 40 configs x B in {1,100}), code/results/e6_summary.txt, code/results/e6_ours_candidates.csv, code/results/e6_sweeps.json.
- Correctness: all 80 rows PASS (3 inputs; interpreter == Circom witness == nargo execute for B=1; interpreter == nargo execute for B=100). No exclusions. All bb proofs verify.
- Error convention: err_bits = log2(max(1, max_abs*2^f)) on the Section 6 grid (errors.measure).
- Settings: Taylor n = 9 / 13 (e^-x, f16/f32), 11 / 19 (sigmoid); PWL s = 5 / 13 (e^-x), 3 / 11 (sigmoid) (s chosen so err_bits is closest to 5); lookup s = 10, 12 at f = 16 only; Pade m = 2,3,4; GL n = 4,6,8; ours (UH-cheapest at matched target) e^-x f16 PWP s0 d6, f32 s2 d6; sigmoid f16 sym+pwp s0 d4, f32 s1 d6.
- Matched target eps = max(min(best Pade honest, best GL guaranteed), 2^(1-f)). The 2-ulp floor was required at f=16 (a floor-rounded PWP output cannot certify 1 ulp; the first run found no candidate). Also the optimize._estimate pre-filter was dropped at f=32 (its quantization allowance exceeds the target); candidates were measured exactly instead.
- GL: honest err_bits = 0 for all n (the hint is the correctly rounded value). The guaranteed bound (tau + sup quadrature error, transferred to the output) is 1.4-3.7 bits at f=16 (the 2^-f slack dominates for n >= 6) and 3.5 / 11.2 / 19.3 bits (e^-x, n=8/6/4) or 0.0 / 0.4 / 10.5 bits (sigmoid, n=8/6/4) at f=32.
- Caveat: the GL check quadrature error does not depend on f, so the guaranteed bits grow with f for fixed n. It does not stay constant as Sridhar et al. report for their merged column.
