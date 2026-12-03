# Number audit: paper/sections/*.tex

Scope: every numeric claim in the abstract, introduction, related work, method, experiments, results, discussion, conclusion and acknowledgment. Source: code/results/*.csv (bench_e1, bench_e2 + e2_selection, bench_e3, bench_e4, bench_e5, workloads_accuracy, ablation_rescale, ablation_rr, crosscheck_summary, cost_model_fit, bench_env), with notes/findings.md checked against the CSVs. Items marked "code" are design constants checked in code/zkapprox or code/bench. Items marked "not in CSV" are reported with their evidence.

Summary: **95 audit rows checked (numbers and number-bearing claims), 11 fixed** in the paper, plus 2 memo corrections in findings.md (F5, F6). Three rows (17, 83, 85) were new CSV-backed numbers added during this pass. One number (0.84 ln error) was not reproducible from any CSV and was replaced with CSV-backed wording. Rows 9 and 12 are placeholders with no number.

| # | Location | Number as written | Source file + row/column | Value in source | OK/FIXED |
|---|---|---|---|---|---|
| 1 | 00-abstract | 7.3e-15 (Balancer port) | workloads_accuracy.csv W1 balancer_port, 50/50, max_rel_err | 7.344809e-15 | OK |
| 2 | 00-abstract | 2.2e-18 (cancel-free) | workloads_accuracy.csv W1 cancelfree, 50/50 | 2.161104e-18 | OK |
| 3 | 00-abstract | 41% fewer constraints (Uniswap) | bench_e4.csv E4-W2_ours/E4-W2_port circom_constraints | 3979 vs 6699 (1-3979/6699 = 40.6%) | OK |
| 4 | 00-abstract | Pade/GL 1.8 to 2.9x R1CS | bench_e1.csv exp rr+pade 848, rr+gl 1405 vs rr+pwp 481 | 1.76x, 2.92x | OK |
| 5 | 00-abstract | within 5% in UH gates | bench_e1.csv uh_gates 5258, 5288 vs 5491 | -4.2%, -3.7% | OK |
| 6 | 00-abstract | 34 test circuits | crosscheck_summary.txt "circuits: 34 PASS: 34" | 34 | OK |
| 7 | 00-abstract | 50 to 80 digits (was "60-digit") | defi_refs dps 80; errors.py workdps(60); workloads Uniswap 80, BS 50 | 50/60/80 | FIXED (was 60 only) |
| 8 | 00-abstract | Black-Scholes 1.6e-13 | bench_e5.csv / workloads_accuracy.csv W3 adaptive max_rel_err | 1.593e-13 | OK |
| 9 | 01-intro | Uniswap 2.2e-12 etc. not in intro; Uniswap 1.0-ulp, 41% | see rows 3 | | OK |
| 10 | 01-intro | Sridhar "depth at most four" | notes/research/sridhar2026.md (no depth bound stated; GL depth constant) | not in source | FIXED (removed) |
| 11 | 01-intro | Groth16 "one constraint per multiplication" (cited to tools) | IR table (03-method) / cross-check; tool papers not read | model claim | FIXED (reworded as IR model claim) |
| 12 | 01-intro | 2^-12 eps etc. (none) | n/a | | OK |
| 13 | 01-intro | RR for Uniswap 7.6e-29 | workloads_accuracy.csv W2 ours guard_max_rel | 7.644751e-29 | OK |
| 14 | 01-intro | 2^-93.4 | log2(7.64e-29) | -93.42 | OK |
| 15 | 01-intro | 3979 vs 6699 R1CS | E4-W2 rows | 3979 / 6699 | OK |
| 16 | 01-intro | Balancer 2.2e-18 vs 7.3e-15, 50/50, 2000 trades | W1 rows | as row 1-2 | OK |
| 17 | 01-intro | BS 1.6e-13 of spot vs 1-2% | W3 adaptive 1.593e-13; lut_phi 1.18e-2; logistic 1.94e-2 | 1.2% and 1.9% | OK (added in this pass) |
| 18 | 02-related | Sridhar "2-256x lower absolute error" | sridhar2026.md p.5842 quote | valid for quantization >= 64 bits only | FIXED (qualifier added) |
| 19 | 02-related | Sridhar "4-64x" (DeFi) | sridhar2026.md Section 5.2/5.3 | 4-64x | OK |
| 20 | 02-related | 141 SNARK vulnerabilities | literature-matrix.md chaliasos2024sok | 141 | OK |
| 21 | 02-related | 40-50% timing differences | literature-matrix.md ernstberger2024zkbench | up to 40-50% | OK |
| 22 | 02-related | PLONK "introduced ... UltraHonk prover" | literature-matrix.md gabizon2019plonk (PLONK paper) | UltraHonk is not from PLONK | FIXED (attribution corrected) |
| 23 | 02-related | Balancer "18-decimal fixed point" | literature-matrix.md balancer2025logexpmath: 20/36-decimal intermediates | conflicts with intermediate precision | FIXED (reworded: "fixed point on 18-decimal values") |
| 24 | 02-related | Garg relative-error model | literature-matrix.md garg2022succinct | matches | OK |
| 25 | 03-method | f=32; |v|<2^250 | code/zkapprox/emit_circom.py line 11; defi f default | 32; 2^250 | OK |
| 26 | 03-method | 240-bit budget | code/zkapprox/methods.py budget=240 | 240 | OK |
| 27 | 03-method | range check 3B_i-10A_i (92 bits) | code/zkapprox/workloads.py line 9 | 92 | OK |
| 28 | 03-method | delta = 18447/2^64 ~ 1.0e-15 | code/zkapprox/workloads.py CF_DELTA_NUM=18447 | 18447 | OK |
| 29 | 03-method | tau = 2^-(f-4) (= 2^-28) | findings F2 GL; discussion 2^-28 | 2^-28 | OK |
| 30 | 03-method | s in {0..8}, d in {1..12} (optimizer) | code/zkapprox/optimize.py s_range range(0,9), d_range range(1,13) | matches | OK |
| 31 | 03-method | R^2=0.99998, median 1.1% (R1CS fit) | code/results/cost_model_fit.txt | R^2 0.999979, median 0.0110 | OK |
| 32 | 03-method | UH R^2=0.82, median 19% | cost_model_fit.txt | R^2 0.8207, median 0.1891 | OK |
| 33 | 04-exp | 2^14 and 2^17 ptau | bench_env.txt (pot14, pot17) | 14 / 17 | OK |
| 34 | 04-exp | 16384 constraint threshold | bench_env.txt | 16384 | OK |
| 35 | 04-exp | i7-1360P, 16 threads, 30 GB, Linux 6.8.0 | bench_env.txt | matches | OK |
| 36 | 04-exp | Python 3.12.3, mpmath 1.4.1, circom 2.2.3, snarkjs 0.7.6, nargo 1.0.0, bb 6.0.0, Node v24.16.0 | bench_env.txt | matches | OK |
| 37 | 04-exp | median of five runs after one warm-up | findings F1/F2; bench CSV methodology | consistent | OK |
| 38 | 04-exp | 4096 evenly spaced, 4096 random (seed 547) | code/zkapprox/errors.py and bench/workload_eval.py rng seed 547 | matches | OK (code) |
| 39 | 04-exp | 60 / 80 / 50 digits | errors.py workdps(60); defi_refs dps 80; BS dps 50 | matches | FIXED (text now states per workload) |
| 40 | 04-exp | Balancer seed 20261203, balances in [1e18, 1e27], Ai in [1, 0.3 Bi] | code/bench/workload_eval.py W1_SEED; run.py MAX_IN_RATIO | matches | OK |
| 41 | 04-exp | Uniswap 20001 ticks, plus |t|<1000 (1999 ticks) | bench_e4 / workloads_accuracy evenly_spaced_20001, small_abs_lt_1000_1999 | 20001, 1999 | OK |
| 42 | 04-exp | 34 circuits pass; 3 tampered hints | crosscheck_summary.txt (34 PASS); findings F1 soundness | 34 | OK |
| 43 | 05-results | exp PWP R1CS 421 | bench_e1 exp pwp 2^-20 circom_constraints | 421 | OK |
| 44 | 05-results | sigmoid sym 417 R1CS, 3464 gates | bench_e1 sigmoid sym 2^-20 | 417 / 3464 | OK |
| 45 | 05-results | sqrt hint 221 | bench_e1 sqrt_hint circom_constraints | 221 | OK |
| 46 | 05-results | LUT / GPOLY error bits 26-36 and 29-48 | bench_e1 mix_err_bits (LUT 28.0, 32.9, 35.5, 26.0; GPOLY 48.0, 34.6, 39.1, 29.2) | ranges match | OK |
| 47 | 05-results | eps 2^-20 allows 12 bits | 2^-20 * 2^32 = 2^12 | 12 | OK |
| 48 | 05-results | exp PWP 386 (3462) and sigmoid 347 (3160) at 2^-12 | bench_e1 2^-12 rows | 386/3462, 347/3160 | OK |
| 49 | 05-results | Pade/GL 1.8-2.9x; GL ln 2.6x | 848/481=1.76, 1405/481=2.92, 1278/484=2.64 | match | OK |
| 50 | 05-results | prover times 0.32-0.38 s G16, 0.08-0.10 s UH | bench_e1 g16_prove_s_med 0.320-0.378; bb 0.081-0.103 | match | OK (E1 only) |
| 51 | 05-results | tab:main rows (err bits, R1CS, UH, depth) | bench_e1 mix_err_bits, circom_constraints, uh_gates, depth | all match (e.g. Pade 4.7/848/5258/6, GL 0.0/1405/5288/6, ln RR 10.4/484/4164/12) | OK |
| 52 | 05-results | 216 configurations compiled on both backends | bench_e2.csv row count | 216 | OK |
| 53 | 05-results | cheapest differs at every target 2^-12 to 2^-24 | e2_selection.csv r1cs_and_uh_optimal_differ True at 2^-12, 2^-16, 2^-20, 2^-24 (sigmoid) | matches | OK |
| 54 | 05-results | penalty up to 101% (exp PWP R1CS) | e2_selection: 848 vs 421 | +101% | OK |
| 55 | 05-results | sigmoid penalties 10% UH, 0.5% R1CS | e2_selection: 3464 vs 3149 (+10%), 419 vs 417 (+0.5%) | match | OK |
| 56 | 05-results | tab:select: 417/3464, 419/3149, 421/3753, 848/3538, 474/5316, 694/5258; +10, +0.5, +6, +101, +1, +46 | e2_selection / bench_e2 | all match | OK |
| 57 | 05-results | R1CS per evaluation 599, 417, 481 | bench_e3 per_eval_constraints | 599, 417, 481 | OK |
| 58 | 05-results | UH per evaluation 3464 to 244; 3623 to 317; 5491 to 482 | bench_e3 per_eval_gates (B=1 vs B=64) | 3464/244.31; 3623/316.95; 5491/482.2 | OK |
| 59 | 05-results | sigmoid B=64: 14 ms G16, 2.7 ms UH; LUT 19 ms, 3.5 ms; errors 1.6e-2 vs 1.1e-7 | bench_e3 per_eval_g16 0.01403, bb 0.00272; LUT 0.0188, 0.00346; max_mix_err 0.0156 / 1.1455e-7 | match | OK |
| 60 | 05-results | LUT s=12: 9.8e-4 at 8283 constraints, B=1 | bench_e3 sigmoid_lut_s12-B1 max_mix_err 9.77e-4, circom 8283 | match | OK |
| 61 | 05-results | B=16 failed | bench_e3 sigmoid_lut_s12-B16 status ERROR | ERROR | OK |
| 62 | 05-results | lazy saves 3.4% median over 634 pairs | ablation_rescale.csv: 634 rows, median saving 3.43 | match | OK |
| 63 | 05-results | +19.4% for d<=3; -48.3% for d>=7 | ablation_rescale.csv medians 19.36, -48.3 | match | OK |
| 64 | 05-results | exp +8.3, sigmoid +6.2, ln -0.6, sqrt -6.8 | ablation_rescale.csv per function medians | 8.33, 6.19, -0.61, -6.76 | OK |
| 65 | 05-results | RR costs 1.19-1.20x direct PWP (364/305, 405/338) | ablation_rr.csv rr_over_direct 1.193, 1.198; values are PREDICTED R1CS | match (values are predicted) | FIXED (labelled predicted; measured 438/386, 481/421) |
| 66 | 05-results | ln direct PWP best mixed error 0.84 | not in any CSV (only notes/experiments.md line 23) | unverifiable | FIXED (replaced by ablation_rr.csv "infeasible") |
| 67 | 05-results | Balancer 50/50 direct 2.2e-12, overpay 48.9% | workloads_accuracy adaptive 2.158e-12, frac_over 0.4885 | match | OK |
| 68 | 05-results | cancel-free overpay 52.7% | workloads cancelfree frac_over 0.527 | match | OK |
| 69 | 05-results | about 3400 times more accurate than port | 7.344809e-15 / 2.161104e-18 = 3398 | match | OK |
| 70 | 05-results | safe rounding max 1.0e-15, 0 overpay | cancelfree_safe max 1.002175e-15, frac_over 0.0 | match | OK |
| 71 | 05-results | 80/20 and 20/80 same ordering; port 4.3e-10 on 20/80 | workloads 20/80 balancer_port 4.304923e-10 | match | OK |
| 72 | 05-results | Uniswap 7.6e-29 before rounding; 2.3e-10 after | workloads ours guard_max_rel 7.644751e-29; max_rel_err 2.283516e-10 | match | OK |
| 73 | 05-results | Uniswap circuit 9406 vs port 6001 gates | bench_e4 E4-W2 uh_gates | 9406 / 6001 | OK |
| 74 | 05-results | tab:workloads Balancer rows (2.2e-12/0.489/3552/4251/0.371/0.088; 8.2e-13/0.477/4267/7704/0.426/0.109; 2.2e-18/0.527/5170/4630/0.433/0.085; 1.0e-15/0.000/5309/4638/0.446/0.090; port 7.3e-15/0.000) | bench_e4.csv current run; workloads_accuracy.csv | all match | OK |
| 75 | 05-results | tab:workloads Uniswap rows (2.2e-10/0.500/6699/6001/0.437/0.089; 2.3e-10/0.512/3979/9406/0.376/0.116) | bench_e4 current; workloads | match | OK |
| 76 | 05-results | Black-Scholes setup f=48, 2000 options, 84 edge cases, 50-digit | workloads_accuracy W3 rows n=2000/84, exact_mpmath_bs50; bench_e5 f=48 | match | OK |
| 77 | 05-results | adaptive 1.59e-13, median 3.1e-14, 6289 / 13143, 0.451 s / 0.150 s | workloads_accuracy W3 adaptive; bench_e5 circom 6289, gates 13143, g16 0.4506, bb 0.1495 | match | OK |
| 78 | 05-results | generic RR same accuracy (1.58e-13), +9% constraints, +15% gates | generic_rr 1.577e-13; 6883/6289 = +9.4%; 15142/13143 = +15.2% | match | OK |
| 79 | 05-results | lookup Phi 1024 entries, 1.18e-2 | lut_phi max_rel_err 1.1834e-2; ln/exp s=10 (1024) | match | OK |
| 80 | 05-results | logistic 1.94e-2 | logistic_phi max 1.9437e-2 | match | OK |
| 81 | 05-results | A&S float64 1.93e-7; circuit ~1e6 smaller | as26217_float64 max 1.9273e-7; 1.93e-7/1.59e-13 = 1.2e6 | match | OK |
| 82 | 05-results | 46% outputs above exact | adaptive frac_over 0.4555 | 46% | OK |
| 83 | 05-results | tab:workloads BS rows (1.6e-13/0.456/6289/13143/0.451/0.150; 1.6e-13/0.449/6883/15142/0.467/0.155; 1.2e-2/0.489/7442/11683/0.476/0.144; 1.9e-2/0.653/6289/14020/0.459/0.150) | workloads_accuracy W3; bench_e5 | match | OK (added in this pass) |
| 84 | 05-results | Overpay 0.653 logistic | logistic frac_over 0.6525 | 0.653 | OK |
| 85 | 05-results | Balancer LUT (s=12) max error 0.28 | workloads_accuracy W1 lut 50/50 max_rel_err 0.2821 | match | OK (added caption note) |
| 86 | 06-disc | 101% penalty | see row 54 | | OK |
| 87 | 06-disc | 421 vs 481 R1CS (exp direct vs RR) | bench_e1 421 / 481 (measured) | match | OK |
| 88 | 06-disc | GL exp depth 6, PWP exp depth 10; prover band 0.32-0.38 / 0.08-0.10 | bench_e1 depth, g16/bb medians | match | OK |
| 89 | 06-disc | tau=2^-28; 4 bits | tau=2^-(f-4)=2^-28; log2(2^-28*2^32)=4 | match | OK |
| 90 | 06-disc | Circuits: at most 7442 constraints and 15142 gates | max over bench_e1/e2/e4/e5 circom_constraints (7442 lut_phi) and uh_gates (15142 generic RR) | match | FIXED (was "< 2^11 constraints and < 2^13 gates", false: 6699, 13143, 15142 exceed 2^11/2^13) |
| 91 | 06-disc | LUT compiled only for B<=4 | bench_e3 B=16 ERROR | match | OK |
| 92 | 06-disc | 15126 separate trades | code/bench/workload_eval.py cf_trades_validation (validation set); not in a CSV | code-derived, not re-counted | OK (flagged) |
| 93 | 06-disc | safe rounding "validated, not proven" | findings W1 note | text | OK |
| 94 | 07-concl | 34 circuits; 101%; 1.8-2.9x; 5%; 7.3e-15 -> 2.2e-18; 41% | as rows above | match | OK |
| 95 | 08-ack | "verified every citation" | notes/literature-matrix.md: most entries "yes", some "not read" | overstated | FIXED (replaced with the checked-against-record statement) |

Non-numeric and unsupported citation claims (Task C), listed separately:

| Location | Claim | Evidence | Action |
|---|---|---|---|
| 01-intro | Sridhar "depth at most four" | not in notes/research/sridhar2026.md | removed |
| 01-intro | "zkML systems approximate neural-network activations" | zkCNN is sumcheck for inference; zkLLM/ZKML/Mystique handle non-linear ops | reworded to "prove inference, including non-polynomial operations" |
| 01-intro | Groth16/UltraHonk cost description cited to tool docs | model claim, tools not read | reworded as our IR cost model, cites kept for toolchains |
| 02-related | Sridhar 2-256x for most functions | valid for >= 64-bit domains only | qualified |
| 02-related | PLONK introduced UltraHonk/Noir arithmetization | PLONK paper does not; matrix says PLONK = universal SNARK | corrected |
| 02-related | Balancer 18-decimal fixed point | LogExpMath uses 20/36-decimal intermediates (matrix) | reworded |
| 02-related | Constant-function market makers give the pricing model (angeris2020improved, angeris2020uniswap) | matrix: DOI resolved, abstract not read | kept, flagged for a read |
| 02-related | Range reduction and tables standard in libraries (tang1989exp, muller1997elementary) | matrix: not read (titles only) | kept, flagged for a read |
| 02-related | Sollya generates certified approximations; CORDIC suits hardware (chevillard2010sollya, volder1959cordic) | matrix: not read | kept, flagged |
| 01-intro | private exchanges build on zk-SNARKs (engelmann2022zswap) | matrix: title only ("zk-SNARK-based swaps") | kept, flagged (title-supported) |

Memo corrections (notes/findings.md):
- F5: RR-vs-direct R1CS counts (305/338 vs 364/405) are predicted counts (ablation_rr.csv); measured circom counts are 386/421 vs 438/481 (ratio 1.13-1.14). Memo now says so.
- F6 W2: memo said the Uniswap ours error 2.28e-10 is "same as TickMath (2.28e-10)". The CSV gives the Q96 port 2.23e-10 against the exact value (tickmath_python_port reference rows 2.33e-10). Memo corrected.
- F6 W1: validation-set size 15126 is code-derived (workload_eval.py), not in a CSV; not re-counted here.

Open items for the authors:
- Several cited sources are "not read" in notes/literature-matrix.md (Tang, Muller, Sollya, CORDIC, CFMM papers, Balancer WeightedMath). Read their abstracts before resubmission, or cut the claims.
- The 0.84 direct-PWP ln error is only in notes/experiments.md; if it is wanted in the paper, re-run the sweep and record it in a CSV.
