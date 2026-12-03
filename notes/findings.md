# Findings memo (lead interpretation; single source of truth for Results/Discussion/slides/guide)

All numbers from code/results/*.csv. f = 32 for primitives. eps on max mixed error e_mix = |yhat-y|/max(1,|y|).
"err bits" = log2(max(1, e·2^f)). Times: median of 5 after 1 warm-up, i7-1360P. E4 times may be refreshed by F1 rerun
(check bench_e4.csv vs bench_e4_run1.csv); constraint/gate counts are deterministic.

## F1 Cross-check and soundness (validation)
- 34/34 circuits (15 method circuits + 19 per-op synthetic) give identical outputs in interpreter, Circom witness and
  Noir execution; all Groth16 and UltraHonk proofs verify. Every benchmarked circuit also passed a 3-input exact check.
- Tampering the first hint (+1) in exp_rr+pwp, sqrt_hint, ln_rr+pwp is rejected (Circom witness assert).
- Predicted vs actual R1CS: ratio 1.03-1.91, median 1.20 (IR omits linear selector/recomposition equalities).

## F2 Main comparison (E1, bench_e1.csv) — eps = 2^-20 (optimizer pick by PREDICTED R1CS cost per family that meets it)
(Measured E2 selection found up to 8% cheaper configs, e.g. exp PWP 2^-12 (5,4)=356 vs 386; exp RR+PWP 2^-20 (3,3)=474 vs 481;
 IR prediction underestimates measured constraints by 1.03-1.91x, median 1.20 — reason the selection step uses measured counts.)
| func | family | config | R1CS | UH gates | depth |
|---|---|---|---|---|---|
| exp | pwp | s6 d4 | 421 | 3753 | 10 |
| exp | rr+pwp | s5 d2 | 481 | 5491 | 8 |
| exp | rr+Padé | m3 | 848 | 5258 | 6 |
| exp | rr+GL | n4 | 1405 | 5288 | 6 |
| ln | rr+pwp | s5 d2 | 484 | 4164 | 12 |
| ln | rr+GL | n4 | 1278 | 4262 | 0* |
| sqrt | hint | exact floor | 221 | 3466 | 0* |
| sigmoid | sym+pwp | s5 d4 | 417 | 3464 | 11 |
| sigmoid | exp+div | e: s4 d2 | 675 | 5408 | 1* |
(*output-path depth of hint-based results is trivially 0/1; their checks carry the depth.)
Baselines that MISS the target at both eps: LUT s=8 (err bits 26-35.5, i.e. errors 1.6e-2 ... ), GPOLY d=8 (29-48 bits).
At eps = 2^-12: exp pwp s6 d3 386 / 3462; exp rr+pwp s5 d1 438 / 5416; ln rr+pwp s4 d1 408 / 4010;
sigmoid sym+pwp s5 d2 347 / 3160; exp+div 632 / 5371; Padé m2 764 / 5261; GL exp n4 1405 / 5288; GL ln n3 1028 / 4252.
Interpretation:
- Paper-direction methods (Padé, GL) cost 1.8-2.9x more R1CS constraints than hybrid PWP at equal target
  (exp: 848 and 1405 vs 481; ln: 1278 vs 484) but are within -4%...+2% on UltraHonk gates (5258/5288 vs 5491; 4262 vs 4164).
  Reason: they rely on division hints whose remainder range checks are bit decompositions in R1CS (1 constraint/bit) but
  lookup-based range checks in UltraHonk. => method ranking is backend-dependent; Sridhar et al. evaluated on Noir only.
- Range reduction is not free: for exp on [-16,16) at f=32, direct PWP beats RR+PWP (421 vs 481 R1CS; 3753 vs 5491 gates).
  RR is required for ln on [2^-8, 2^16) (direct PWP infeasible: best mixed error 0.84) and for wide dynamic range (Uniswap).
- sqrt by hint-and-verify is exact (floor) and cheapest (221 R1CS); polynomial/LUT sqrt never meets either target.
- GL honest vs guaranteed error (REVISED after review, lead-verified with mpmath): the check bounds |L_GL(yhat) - r| <= tau
  (tau = 2^-28 = 3.7e-9), where L_GL is the 4-point quadrature of ln with error 1.6e-9 for |r| <= ln2/2 and 4.2e-8 at |r| = 1/2.
  The honest prover shows 0 err bits; a malicious prover (who may pick any k with |r| < 1/2) can reach about 4.5 err bits
  (|r| <= ln2/2) to 7.6 err bits (full window) — still within the 12-bit (2^-20) target. Comparable in magnitude to the
  4-5 error bits Sridhar et al. report for GL. Measured errors of all RR methods use the honest reduction |r| <= ln2/2;
  PWP inners are fitted on the whole window [-1/2,1/2); Padé (3,3) reaches ~8.4 bits at |r| = 1/2. Hint-and-verify sqrt and floor-division Padé are deterministic (unique witness).
- Single-evaluation prover time is flat: Groth16 0.32-0.38 s, UltraHonk 0.08-0.10 s across ALL methods (circuits are
  < 2^11 constraints / < 2^13 gates; fixed costs dominate). Multiplicative depth does not predict prover time.

## F3 Backend-aware selection (E2, bench_e2.csv, e2_selection.csv; 216 configs compiled on both backends)
- The R1CS and UltraHonk optima differ in 10 of 12 (family, eps) combinations (3 families x eps 2^-12/-16/-20/-24); they coincide
  only for exp pwp at 2^-16 (s5 d5) and 2^-24 (s6 d5). Where they differ, R1CS uses more segments and lower degree, UltraHonk fewer
  segments and higher degree.
  eps 2^-20: sigmoid R1CS s5 d4 (417 c / 3464 g) vs UH s4 d5 (419 c / 3149 g);
             exp pwp R1CS s6 d4 (421 / 3753) vs UH s4 d7 (848 / 3538);
             exp rr+pwp R1CS s3 d3 (474 / 5316) vs UH s0 d5 (694 / 5258).
  Cross-penalty (using the other backend's optimum): R1CS +0.5% (sigmoid), +101% (exp pwp), +46% (exp rr+pwp);
  UltraHonk +10% (sigmoid), +6% (exp pwp), +1% (exp rr+pwp).
- Mechanism: in R1CS a constant table costs a one-hot selector (~2^s constraints) shared by all d+1 coefficient columns
  (columns are free linear combinations); in Noir/UltraHonk each coefficient column is a ROM array whose reads/size cost
  gates, while a multiplication is one gate. UltraHonk also has ~2.8k fixed gates once range checks are used, and the
  prover works on the next power of two, so gate savings change prove time only across 2^k boundaries.
- At eps 2^-24: sigmoid R1CS s5 d5 vs UH s4 d6 (differ); exp pwp s6 d5 on both (same).

## F4 Batch amortization (E3, bench_e3.csv), B in {1,4,16,64}
- R1CS cost per evaluation is constant (no sharing across evaluations in Circom): sigmoid LUT s8 599, sym+pwp 417, exp rr+pwp 481.
- UltraHonk gates per evaluation fall with B as the fixed overhead amortizes: sym+pwp 3464 -> 244 (B=64);
  LUT s8 3623 -> 317; exp rr+pwp 5491 -> 482. At B=64, UH gates < R1CS constraints for sigmoid (15636 vs 26688).
- Prove time per evaluation at B=64: Groth16 sym+pwp 14 ms (0.898 s/64), bb 2.7 ms (0.174/64); LUT s8 g16 1.203 s, bb 0.222 s.
- LUT s8 is still less accurate (e_mix 1.6e-2) than sym+pwp (1.1e-7) at higher per-eval cost on both backends.
- LUT s=12 (4096 entries): circom 2.2.3 aborts with a stack overflow (exit -6) at the default stack size; with `ulimit -s unlimited`
  it compiles: B1 8283 constraints (G16 0.536 s, bb 0.159 s), B4 33132. Measured R1CS is ~2x the IR prediction for large tables.

## F5 Ablations
- Lazy vs naive rescaling (634 pairs, same s,d): median R1CS saving +3.4% overall; +19.4% for d<=3, -48.3% for d>=7
  (wide truncations get expensive); per function median: exp +8.3, sigmoid +6.2, ln -0.6, sqrt -6.8%. The optimizer
  picks the mode per config; lazy is selected in all E1/E2 optima.
- RR on/off at matched eps: exp direct 305/338 vs RR 364/405 PREDICTED R1CS constraints (ratio 1.19-1.20; measured circom counts 386/421 vs 438/481, ratio 1.13-1.14); ln direct infeasible (ablation_rr.csv).

## F6 DeFi workloads (workloads_accuracy.csv, bench_e4.csv)
W1 Balancer (f=64, 2000 trades, seed 20261203):
- direct 'adaptive' formula: max rel err 2.16e-12 (50/50), overpays in 48.9% of trades — cancellation in 1 - b^w.
- cancellation-free: max rel 2.16e-18 (50/50), 1.72e-18 (80/20, w=4), 2.31e-18 (20/80, w=1/4); median ~8e-19.
  Bit-exact port of on-chain WeightedMath: 7.34e-15 (50/50), 7.16e-15 (80/20), 4.31e-10 (20/80; generic powDown path with
  1e-14 padding + cancellation). => ~3,400x lower max error than the port at 50/50.
- safe rounding (delta = 18447/2^64 ≈ 1.0e-15, = 4x max error on a separate validation set of 15126 trades): 0 overpayments
  of 2000 (validated, not proven), max rel err 1.002e-15.
- Cost (actual circom / UH gates): cancelfree 50/50 5170 / 4630; safe 5309 / 4638; adaptive 3552 / 4251;
  generic_rr 4267 / 7704; 80/20 cancelfree 5378 / 6183. LUT variant (s=12) fails to compile in circom (stack overflow).
W2 Uniswap v3 tick -> sqrtPriceX96 (20001 + 1999 ticks):
- TickMath multiplies Q128 values (products up to 2^256 > p ≈ 2^254): not portable as is. Q96 port: R1CS 6699, UH 6001.
- ours (exp_rr, x at scale 110, PWP s8 d8 naive, output Q64.96 rounded up): R1CS 3979 (-41% vs port), UH 9406 (+57% vs port).
  Backend-dependent again: the 256-row x 9-column coefficient table is cheap in R1CS, expensive in UltraHonk.
- Accuracy: guard-precision max rel err 7.6e-29 (≈2^-93.4); after rounding to the Q64.96 integer the max rel err is
  2.28e-10 = one ulp at the smallest price, the same as TickMath itself vs exact (2.28352e-10, defi_refs_check.txt); the Q96 port reaches 2.23e-10 against the exact value (workloads_accuracy.csv exact_mpmath rows; the tickmath_python_port reference rows give 2.33e-10). vs TickMath: max rel diff 4.7e-20, bit-identical on
  51% of the 20001 ticks and 99.6% of |tick|<1000. Q96 port: max rel 2.23e-10, median 2.0e-20, small ticks 1.18e-28 vs ours 1.32e-29.
W3 Black-Scholes call (f=48; S,K in [1,1e6], 0.5<=S/K<=2, sigma 0.2-2, T 7/365-1, r 0-0.1; |d|<32 proven by bound, range-checked;
2000 random options seed 547 + 84 edge cases; error = |C_hat - C|/S vs mpmath dps 50):
| variant | max err/S | median err/S | overpay frac | circom R1CS | UH gates | G16 prove s | bb prove s |
| adaptive (pwp ln/exp, sym-fold PWP Phi, hint sqrt) | 1.59e-13 | 3.1e-14 | 0.456 | 6289 | 13143 | 0.451 | 0.150 |
| generic_rr | 1.58e-13 | 3.1e-14 | 0.449 | 6883 | 15142 | 0.467 | 0.155 |
| lut_phi (s=10) | 1.18e-2 | 2.2e-3 | 0.489 | 7442 | 11683 | 0.476 | 0.144 |
| logistic_phi (Phi ~ sigma(1.702x)) | 1.94e-2 | 7.5e-3 | 0.653 | 6289 | 14020 | 0.459 | 0.150 |
| A&S 26.2.17 in float64 (non-ZK reference; coefficients via Wikipedia quoting A&S) | 1.93e-7 | 5.5e-8 | 0.523 | - | - | - | - |
=> for context, the classic float64 A&S 26.2.17 approximation (designed for ~7.5e-8 absolute error in Phi) gives 1.93e-7; avoid ratio claims; LUT and logistic shortcuts misprice by ~1-2% of spot.
   generic RR costs +9% R1CS / +15% gates for no accuracy gain. Safe rounding was not applied to W3 (overpay ~46%): same fix as W1 applies.
- E4 timings: use bench_e4.csv (F1 rerun; run 1 was 7-30% slower due to a stray compile, kept as bench_e4_run1.csv).
- Proofs: Groth16 ~805 bytes (JSON), UltraHonk 14,656 bytes; verify Groth16 ~0.30-0.37 s (snarkjs CLI incl. startup), bb 8-15 ms.

## Answer to the RQ (Discussion)
No single method wins: the cheapest correct choice depends on function (RR needed for ln/wide range, hint for sqrt),
target, and backend (R1CS rewards many segments + low degree and penalizes division/range-check-heavy methods such as Padé/GL;
UltraHonk rewards few segments + high degree and makes Padé/GL competitive). Backend-aware selection avoids up to 2x cost.
For DeFi, the dominant accuracy risks are formula-level (cancellation, rounding direction, field overflow), not the
function approximation itself.

## F7 Cost model (cost_model_fit.txt, 255 circuits)
- Linear model on IR features: R1CS R^2 = 0.99998 (median rel. residual 1.1%); UltraHonk gates R^2 = 0.82 (median rel. residual 19%,
  collinear features). => R1CS cost is predictable from the IR; UltraHonk cost is not well captured by a linear op model (fixed
  overhead, table/ROM costs, power-of-two sizing) — another reason the selection step compiles candidates and uses measured gates.

## F8 Timing dispersion
- Across the 62 proved circuits: Groth16 prove IQR median 2.8% (max 8.9%) of the median; bb prove IQR median 5.6% (max 15.7%).

## F9 REPRODUCTION of Sridhar et al. (USENIX Security 2026, CORE A*) — rubric part "reproduce"
Sources: notes/research/sridhar-table2.md (their Table 2), notes/reproduction-artifact.md + code/artifact/results/summary.csv
(authors' artifact run), code/results/bench_e6.csv + e6_summary.txt (our re-implementation, E6).
R1 Authors' artifact (Zenodo; latest version 21706296, cited 20246456), run with nargo 1.0.0 / bb 6.0.0 on i7-1360P,
   sigma and e^{-x}, 16/32-bit, 100 calls, 5 reps: per-call prove times are 6-32% lower than reported (14 of 16 cells 6-18%;
   the two 32-bit lookup cells 28% and 32%), i.e. the paper's speed results reproduce on our laptop, e.g.
   sigma Padé 16-bit 0.82 ms [paper 0.98], 32-bit 0.97 [1.03]; GL 0.94 [1.09], 1.06 [1.26]; e^{-x} GL 32-bit 1.26 [1.53].
   Method ranking at 16-bit matches; the paper's slower 32-bit lookup (1.46-1.48 ms) does NOT reproduce (1.00-1.07 ms).
   All 80 timed proofs verify. Error bits cannot be reproduced from the artifact: it ships no script for the paper's error
   metric (accuracy numbers were computed manually per the paper's appendix). Pinned versions from the artifact appendix
   (nargo 1.0.0-beta.21 + bb 5.0.0) fail: bb prove "error converting into field Circuit::opcodes" (40/40 runs).
R2 Our re-implementation (E6), x in [-1,1), f in {16,32}, UltraHonk, B = 1 and 100, all 80 rows pass exact check:
   - GL honest error 0 bits; guaranteed bound (tau + quadrature error) depends on nodes n and f: e^{-x} n=8: 1.44 bits (f16),
     3.5 bits (f32); n=4 at f32: 19.3 bits. => the paper's constant "~4 bits" holds when n grows with f (their artifact uses
     4 nodes at 16-bit and 8 at 32-bit) — consistent with our 3.5 bits at n=8, f=32.
   - Padé (m,m): f16 m3 0.76 / m4 0.004 bits (e^{-x}); f32 m4 8.9 (e^{-x}), 5.1 (sigma) vs paper 4 bits at 32-bit (their
     artifact uses degree 5 at 32-bit; we tested m <= 4) — partially reproduced.
   - Taylor: our deterministic Taylor reaches 0.02-0.11 bits (n = 9-19) vs paper 4-6 bits; their error metric includes the
     slack of non-deterministic multiplication checks, ours is the exact honest error — not directly comparable.
   - Cost at matched accuracy (ours = PWP selected for UltraHonk at eps = best of Padé/GL): per-call gates at B=100:
     e^{-x} f16 ours 44 vs Padé m3 64 vs GL n6 138; sigma f16 47 vs 65 vs 149; e^{-x} f32 89 vs Padé m4 87 vs GL n8 162;
     sigma f32 81 vs 94 vs 258. => 13-31% fewer gates than Padé in 3 of 4 cases, 2.6% MORE in one (e^{-x} f32: 89.2 vs 87.0); GL needs 1.8-3.2x our
     gates (paper node schedule: n=4 at 16-bit, n=8 at 32-bit); per-call bb prove time 0.89-2.27 ms, ours about equal to Padé. Single-call gates: ours 2.8-2.9k vs Padé/GL 3.1-5.7k.
   - Per-call times in E6 (0.89-2.27 ms) are of the same order as the paper's (0.98-1.53 ms at 16/32-bit); hardware and bb
     versions differ, so compare ratios only. (Corrected: an earlier memo version misread batch seconds as per-call ms.)
=> Reproduction verdict: prover-time results reproduced with the authors' artifact; GL accuracy claim reproduced for e^{-x} under the
   paper's node schedule (3.7 bits n=4/f16, 3.5 bits n=8/f32; sigmoid 0.0 bits), with the caveat that its guarantee depends on n and f; Padé/Taylor error bits only partially
   comparable (metric not released). Improvement: backend-selected PWP matches Padé/GL accuracy with fewer gates in 3 of 4 cases
   (13-31% vs Padé; 1.8-3.2x vs GL) on the paper's own backend; on Groth16 our hybrid RR+PWP needs 1.8-2.9x fewer
   constraints than Padé/GL (E1, F2). Balancer: 0 overpayments holds for the SAFE variant (cancel-free alone overpays in 52.7%).

## RUBRIC MAP (for report/slides)
READ: Sridhar et al. USENIX Sec 2026 (CORE A*). REPRODUCE: F9 (artifact + re-implementation). MEASURE: E1-E6 (F1-F9).
IMPROVE/EXTEND: (1) backend-aware selection + hybrid RR/PWP (F2, F3, F9 cost); (2) second backend Groth16 (F2, F3);
(3) sqrt/ln (F2); (4) DeFi fixes: cancellation-free Balancer + safe rounding, Uniswap field overflow, Black-Scholes (F6);
(5) critical analysis: GL guaranteed vs honest error (F2, F9).
