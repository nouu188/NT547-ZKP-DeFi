# Simulated peer review: "Backend-Aware Approximation of Non-Polynomial Functions in Zero-Knowledge Circuits for DeFi"

Venue format: IEEE conference, course project (NT547). Calibration: honest empirical comparison, not a top-venue paper; reviewed rigorously anyway.

Sources read: `paper/main.tex`, `paper/sections/00-08*.tex`, rendered `paper/main.pdf` (9 pages; pages 1-8 body, page 9 is references), figures and tables viewed as rasters, `bib/references.bib` and `paper/main.bbl`, `notes/findings.md`, `notes/number-audit.md`, `notes/research/sridhar2026.md`, `code/results/{e2_selection,best_r1cs,ablation_rr,ablation_rescale,workloads_accuracy,bench_e1,bench_e3,bench_e4,bench_e5,cost_model_fit,crosscheck_summary}`, and `code/zkapprox/{methods,ir,fit}.py` and `tests/test_core.py`.

Independent checks run by the reviewer (scratch scripts in the scratchpad, nothing in the project edited):

| Check | Result |
|---|---|
| Recomputed GL n=4 ln quadrature error, `ln_GL(e^r) - r`, on \|r\| <= ln2/2 | max 1.6e-9 (about 2^-29.2) |
| Same, on \|r\| <= 1/2 (the window the check accepts) | max 4.2e-8 (about 2^-24.5) |
| Tolerance tau = 2^-28 used by the GL check | 3.7e-9 |
| Direct (3,3) Pade of e^r, relative error on \|r\| <= 1/2 | 7.8e-8 (8.4 bits); the E1 CSV reports 6.1e-9 (4.7 bits), which matches a reduction to \|r\| <= ln2/2 (leading-term estimate about 5e-9) |
| E1 "cheapest" vs E2 measured optima at the same targets | E1 chooses by **predicted** R1CS (`best_r1cs.csv` column `r1cs_pred`). E2 (measured) finds cheaper configs: exp PWP at 2^-12 is (s5,d4) = 356 R1CS, not (s6,d3) = 386; exp RR+PWP at 2^-20 is (s3,d3) = 474 R1CS, not (s5,d2) = 481 |
| Balancer port error by pool (`workloads_accuracy.csv`) | 50/50 7.3e-15, 80/20 7.2e-15, 20/80 **4.3e-10** (the 20/80 value is not in the paper); cancel-free 2.2e-18, 1.7e-18, 2.3e-18 |
| Uniswap cost | Ours 3979 R1CS / 9406 UH gates; Q96 port 6699 / 6001 (UH is +57% for ours, not mentioned in the abstract) |
| Paper length | Rendered PDF is 9 pages; references spill onto page 9 |

---

## R1. Methodology and statistics

**Strengths**
- Each method is written once in an IR with an interpreter and two emitters, and a cross-check gate is run on every circuit. This is a sound engineering basis for a comparison.
- Error metric is defined explicitly (eq. mix), with grid design (segment boundaries, neighbours, uniform and random points, seed) and reference precision stated.
- Constraint and gate counts are deterministic and reported separately from time, which is the right call given the fixed-cost regime.
- Selection is done on measured costs (E2), and a cost-model fit is reported honestly (R^2 0.82 for gates).

**Weaknesses**
1. **Selection criterion is inconsistent (critical).** Table II is titled and described as the "cheapest configuration per family", but E1 picks configurations by the IR's *predicted* R1CS count, and the measured E2 data contradicts it at the same targets. exp PWP at 2^-12 is reported as 386 R1CS, but (s5,d4) measures 356 and meets the target (max mix 2.49e-5 <= 2.44e-4). exp RR+PWP at 2^-20 is reported as 481, but (s3,d3) measures 474 and meets the target. The IR predictor has a median ratio 1.20 and a range 1.03-1.91 (`findings.md`, F1), which the paper never states.
2. **Predicted and measured counts are mixed.** The ablation of range reduction (364 vs 305; 405 vs 338) uses predicted counts. The Discussion uses measured counts (421 vs 481). The two sets differ by about 10-20%. Both should be labelled and a single basis used.
3. **Statistics are thin.** Timings are medians of five runs, and Sec. IV promises an IQR "with it", but no table reports an IQR, although `bench_e*.csv` has `*_iqr` columns. No uncertainty is given for any error or overpayment figure. The "max over 2000 trades" is an extreme-value statistic with no tail description.
4. **Baseline search is capped and not shown.** The optimizer grid is s in {0..8}, d in {1..12}. The LUT and GPOLY baselines "miss both targets" (abstract, contributions, Sec. V-A), but Table II has no LUT or GPOLY rows, so the reader cannot check it. The s=12 LUT sigmoid result (9.8e-4) does still miss 2^-12, which should be stated.
5. **Sampling design for Balancer does not test the regime the paper argues about.** Inputs are uniform in [1, 0.3 B_i], so A_i << B_i (where 1-b^w cancels) is rare. The claim that cancellation dominates accuracy is therefore tested only in the mid-range. Maximum *relative* error is also sensitive to small outputs; absolute error in wei is not reported.
6. **Comparison of "max relative error" across implementations.** The on-chain port (7.3e-15) and the circuit (2.2e-18) are compared at different internal precisions (18-decimal wei arithmetic vs f=64), so the "3400x" figure partly measures precision, not formula quality. This needs stating.
7. **Black-Scholes reference point is not a fair baseline.** A float64 A&S 26.2.17 approximation has a known absolute error bound of about 7.5e-8 by construction. The "10^6 times smaller" claim compares a 50-digit-accurate circuit with a fixed-accuracy formula, not with float64 arithmetic. Also, the Black-Scholes parameter ranges are not in the paper at all (see R3).
8. **Reproducibility.** The Black-Scholes input distribution, the 84 edge cases, the A&S coefficient source and the Balancer 15126-trade validation set are not described in Sec. IV. The safe-rounding margin appears only in Limitations.

**Requests**
- R1-a. Rebuild Table II from E2 measured data (or relabel as "best predicted") and state the predicted-vs-measured ratio range in the main text. (Text and re-tabulation from existing CSVs; no new runs.)
- R1-b. Report IQR columns (already in the CSVs) for every timing in Tables II and IV.
- R1-c. Add LUT and GPOLY rows (with their searched s/d grid) to Table II.
- R1-d. Describe the Black-Scholes sampling and the Balancer validation set in Sec. IV. (Text only.)
- R1-e. Add a log-uniform A_i/B_i Balancer test set, or state that the claim is limited to uniform inputs. (Needs new experiment, out of scope; text qualifier is the minimum.)

**Verdict on conclusions:** The constraint-count claims follow from the data. The "backend-aware" headline partly does not (see R4), and the "cheapest" language in Table II does not follow from E2.

---

## R2. ZK and circuit security

**Strengths**
- The hint-and-verify designs are explained well. The square-root checks (0 <= N - Y^2 and 0 <= Y^2 + 2Y - N) correctly characterise floor(sqrt N) (I checked the algebra). The Pade and GL divisions use remainder checks with the bound Qn or Dn, which makes the quotient unique.
- The paper says explicitly that exp range-reduction soundness does not depend on the hint k. That is correct: any k that passes R in [-2^(F-1), 2^(F-1)) gives a valid identity, because the window has width 1 > ln 2. The approximation error is then set by the inner method.
- Tamper testing (first hint +1, witness rejected) is a good idea, and it is reported honestly for three circuits.

**Weaknesses**
1. **The GL "guaranteed error" understates the bound (major).** The circuit checks |ln_GL(yhat) - r| <= tau, where ln_GL is the 4-point Gauss-Legendre quadrature, not ln. Converting that into a bound on |ln yhat - r| needs the quadrature error term too. My recomputation: that term is 1.6e-9 on |r| <= ln2/2 (about 4.5 bits total, so the paper's "4 bits" is roughly right only for the nearest-integer reduction), and 4.2e-8 at |r| = 1/2 (about 7.6 bits). The honest 0.0-bit figure is also explained by the fact that the honest hint e^r passes the check only because the quadrature error is below tau on the range actually used. This is not a soundness break (both figures are inside the 12-bit target), but the stated guarantee is not the one the circuit gives.
2. **Reduction range is described two ways.** Sec. III says r in [-1/2, 1/2), but the honest k (nearest integer, as the Pade error in the CSV implies) gives |r| <= ln2/2. The text should state which range the honest prover uses, and that the check window is wider.
3. **Soundness tests cover three circuits.** The tamper test is run only for exp_rr_pwp, sqrt_hint and ln_rr_pwp. Not tested: GL inner (exp_pos hint), Pade quotient, expdiv sigmoid, Balancer floor and cancel-free hints, Uniswap bit-product hints. The abstract and Sec. IV present the hint discipline as general.
4. **"Identical outputs" rests on ten inputs per circuit.** The correctness gate uses two endpoints and eight random inputs. The abstract's "give identical outputs" is therefore a sample claim. This is cheap to extend, but as written it is overstated.
5. **Under-constrained analysis is absent.** No property-based or automated under-constraint check (for example a Picus-style analysis or a mutation sweep over constraints) is run. The paper cites a SNARK-bug taxonomy as motivation, but does not show that the emitted circuits avoid those classes.
6. **Trusted setup caveat is incomplete.** Groth16 needs a circuit-specific phase-2 ceremony. Sec. IV describes only the Powers-of-Tau file (single contributor, fixed entropy). State how phase 2 was done and that both phases are insecure for deployment.
7. **Cost explanation.** The mechanism "R1CS selector ~2^s, UH ROM reads" is plausible, but the paper has no breakdown of R1CS constraints by source (range checks vs multiplications vs selectors). The Pade/GL cost attribution to bit-decomposition remainder checks is therefore a hypothesis. The R1CS range-check width for the division remainder is set by Dn.hi (about 2^(2F+G)), so the penalty depends on implementation widths as much as on the method.
8. **Field-overflow claims.** The 2^250 interval bound is good. The text should also say how the hint-dependent shift in the ln range reduction (scale X by 2^(Hmax-h)) is constrained in-circuit, and that h itself is range-checked to [0, Hmax].
9. **Circom and Noir cross-check tolerance.** Bit-exact agreement is claimed, but Noir/bb is only checked by execution, not by comparing the proof-system constraint system. This is acceptable for a course project if stated.

**Requests**
- R2-a. Restate the GL guarantee as tau plus the quadrature error on the actual reduction range, and give both numbers. (Text.)
- R2-b. State the honest reduction interval and the check window separately. (Text.)
- R2-c. Limit the soundness claim to the tested circuits, or extend the tamper test to all hint types. (Text now; extending tests needs new experiment, out of scope.)
- R2-d. Describe phase 2 of the Groth16 setup. (Text.)
- R2-e. Qualify "identical outputs" in the abstract and contributions to "on 10 inputs per circuit". (Text.)

---

## R3. DeFi practitioner

**Strengths**
- The Balancer out-given-in formula is correctly reproduced (I checked eq. Balancer and the cancellation-free rewrite 1-b^w = vH(v)). The cap (A_i <= 0.3 B_i as 3B_i - 10A_i >= 0, 92 bits) matches Balancer v2 MAX_IN_RATIO.
- The Uniswap ported constants and the "rounding up as TickMath does" convention are correct for `getSqrtRatioAtTick`.
- Rounding direction is taken seriously. The overpayment metric (fraction above exact) is the right one to report.

**Weaknesses**
1. **The Uniswap comparison is framed against a redesigned baseline.** The "Q96 port" changes TickMath's Q128 constants to Q96 to keep products below the field, so it is not the on-chain algorithm. The 41% constraint saving is against that port. Real TickMath cannot run in the field, so the honest comparison is against the port as an accuracy and cost reference. The abstract should say this.
2. **The UltraHonk penalty is omitted from the abstract.** "Ours" uses 9406 gates against 6001 for the port (+57%). The paper's own thesis is that costs depend on the backend, so omitting this is a framing error.
3. **Balancer abstract figure is against the port, not against the direct formula.** The abstract says the cancel-free form "lowers the maximum relative error from 7.3e-15 to 2.2e-18". The direct formula (the more natural baseline) is 2.2e-12, worse than the port. The cancel-free form also costs +46% R1CS (5170 vs 3552) and is not cheaper in UH (4630 vs 4251). None of this is in the abstract.
4. **Realism of inputs.** Balances are uniform integers over [1e18, 1e27] wei, which is nine orders of magnitude and not a realistic pool distribution. The input is uniform in [1, 0.3 B_i]. The 20/80 pool shows a port error of 4.3e-10, which the paper omits. Fees, in-given-out, and multi-token pools are out of scope and should be listed.
5. **Black-Scholes parameters are missing.** The paper never states the input distribution (findings give S,K in [1,1e6], 0.5 <= S/K <= 2, sigma in [0.2,2], T in [7/365, 1], r in [0,0.1], |d| < 32 with proof by bound). It also does not describe the 84 edge cases. A DeFi reader cannot judge the 1.6e-13 figure without these.
6. **Black-Scholes rounding is inconsistent with the paper's own guidance.** Sec. V-F says safe rounding is not applied because 46% of outputs lie above the exact value, and guideline 5 says to state and test the rounding direction. The overpayment magnitude (in wei or token units) is never reported, so the reader cannot tell whether 46% matters economically.
7. **Uniswap "one ULP" claim is only true at the smallest price.** The 2.3e-10 relative error is one unit in the last place only where the price is 2^-64-ish. Elsewhere one ULP is a smaller relative error, so the claim should be restated as absolute error in ULP, using the `max_abs_err` column.
8. **Overpayment and fees.** The paper says safe rounding "removes overpayments" but never states the absolute magnitude of the underpayment it introduces (up to about 1e-15 relative). For a pool with 1e27 wei balances that is about 1e12 wei per trade, which should be stated.
9. **Practical guidelines.** Guideline 2 says "use range reduction only where the domain requires it. For exp on a narrow domain ..." but the exp domain used is [-16,16), which is the wide domain the paper uses everywhere else. The guideline should name the domain.

**Requests**
- R3-a. Put the Black-Scholes sampling ranges and edge cases in Sec. IV. (Text.)
- R3-b. Report Balancer and Uniswap absolute errors (wei, ULP) alongside relative errors, and include the 80/20 and 20/80 pools in a table. (Text, from existing CSVs.)
- R3-c. Add the UH penalty and the R1CS penalty of the cancel-free and Uniswap circuits to the abstract. (Text.)
- R3-d. Rewrite guideline 2 with an explicit domain. (Text.)

---

## R4. Devil's advocate

**Strongest arguments that the claims are overstated**

1. **The "backend-aware" headline rests on one case.** The "up to 101%" penalty is a single pair (exp PWP, R1CS vs UH). The other pairs are 0.5%, 10%, 6%, 1% and 46%. In 2 of 12 (family, target) combinations the optima coincide (exp PWP at 2^-16 and 2^-24), so "differs at every target" is false. Findings F3 says 10 of 12. The sentence needs the per-family breakdown.
2. **The units differ across backends.** The penalties are in constraints and gates. Those are not time or money. The paper's own data say prove times are flat (0.32-0.38 s and 0.08-0.10 s) and fixed-cost dominated. UH rounds sizes to a power of two, so a 6% gate difference may not change prove time at all (findings F3). The backend-aware conclusion is therefore about counts, not about the cost a user pays.
3. **Mechanisms are asserted, not measured.** "Prover time tracked circuit size" (Sec. VI-B) cannot be inferred from times that are dominated by fixed costs, as the paper itself says. The only scaling evidence is the batch experiment (E3). The Pade/GL explanation (bit-decomposition in R1CS) has no per-source breakdown behind it.
4. **Alternative explanation for the Pade/GL R1CS penalty.** The remainder range-check width is bitlen(Dn.hi), which for GL is about 2F+G bits. A narrower division or a different table layout would change the R1CS count without changing the method. The "1.8-2.9x" penalty could be partly an implementation artifact of this choice, and the paper does not test it.
5. **"Within 5% in UltraHonk" is itself a single-backend fact.** UH gates for Pade and GL sit within 5% of the hybrid because UH range checks are lookups. That does not show Padé/GL are competitive, only that one backend's cost model does not penalise them.
6. **Small circuits.** Every single-evaluation circuit is below 2^11 constraints and 2^13 gates. The paper does not show whether the R1CS/UH ranking survives at circuit sizes where asymptotics matter. The generalisation to "the backend decides" is not supported at these sizes.
7. **Selection bias in the configuration grid.** The grid is s in {0..8}, d in {1..12}, with two rescaling modes, but the LUT and GPOLY baselines are capped at s=8 and d=8. Several "wins" (sym-fold sigmoid, hint sqrt, cancel-free Balancer) are compared with baselines that were not tuned to the same extent. The sqrt baseline is only LUT and polynomial; no Newton-step or ln/exp-based sqrt is tried, so "hint sqrt wins" is a weak claim.
8. **The Sridhar comparison is not fair as written.**
   - (a) The paper says Sridhar "does not benchmark DeFi-specific arithmetic" and "omits three issues". Sridhar's own evaluation includes a Bancor DeFi pricing application (errors 4-64x lower). The claim must be narrowed to the 256-bit products, cancellation and rounding issues.
   - (b) The paper re-implements GL and Pade in its own IR. It does not run Sridhar's Zenodo artifact, so the numbers are not comparable to Sridhar's Table 2 or Table 3.
   - (c) "Error in bits" is said to be "the same unit". Sridhar's bits are at quantization domains of 16-120 bits with absolute error, and the paper uses mixed error at f=32. The equivalence is asserted, not shown.
   - (d) Sridhar claims GL depth at most 4; this paper's RR+GL exp has depth 6. This is not discussed.
   - (e) Sridhar's GL error is 4 bits at every quantization level, but the paper's honest GL error is 0.0 bits. The guaranteed-bound comparison in Sec. VI-B therefore rests on the reduction-range issue in R2.
9. **"Honest" vs "guaranteed" accuracy is a presentation choice.** Table II lists the honest 0.0 bits for GL. A reader scanning the table sees GL as the most accurate exp method, which the guaranteed figure does not support.
10. **Timing evidence is weak.** Five runs per timing, no IQR shown, single machine, Groth16 in JavaScript and UH in native code. The paper admits the cross-backend time comparison is invalid, but the abstract and Sec. V-A still compare times between backends in several places.

**Verdict:** The constraint-count results are real and reproducible from the CSVs. The headline "best approximation depends on the backend" is supported only in counts, for small circuits, and for one dominant pair. The Sridhar comparison needs to be narrowed and labelled as a re-implementation.

---

## Editor synthesis

**Decision: Major revision** (for a course-project standard).

Rationale: the data and code are in good shape and most required changes are text-level, but the paper has one headline table ("cheapest") that its own measured data contradicts, abstract claims that omit costs the paper itself reports, a stated security guarantee (GL) that the circuit does not deliver as written, missing parameters for one of three DeFi workloads, leaked research notes in the bibliography, and a 9-page submission against an 8-page limit. All of these can be fixed without new experiments except the items flagged below. After the critical and major items are done, the paper is a reasonable course-project submission.

### Prioritised required changes

| ID | Severity | Location | Problem | Fix |
|---|---|---|---|---|
| C-01 | critical | Table II (`tab:main`); Sec. V-A text ("386 constraints" at 2^-12); Sec. VI guideline 2 | Table II claims the cheapest configuration but is chosen by predicted R1CS. Measured E2 data gives cheaper configurations at the same target: exp PWP 2^-12 (s5,d4) 356 vs 386; exp RR+PWP 2^-20 (s3,d3) 474 vs 481. | Re-tabulate from `e2_selection.csv` (measured), or relabel as "best by predicted cost, measured values shown" and quote the measured optima. Text plus re-tabulation; no new runs. |
| C-02 | critical | Abstract; Contributions (Uniswap bullet); Conclusion | Uniswap "41% fewer constraints" omits +57% UH gates (9406 vs 6001), which contradicts the paper's backend-dependence thesis. | Add the UH penalty to the abstract and the conclusion. Text only. |
| C-03 | critical | Abstract; Contributions (Balancer bullet); Sec. V-C | "Lowers max relative error from 7.3e-15 to 2.2e-18" compares to the on-chain port, not the direct formula (2.2e-12, worse than the port). Cancel-free costs +46% R1CS and is not cheaper in UH. Both facts are omitted. | State the baseline explicitly (port), give the direct-formula error, and add the cost penalty. Text only. |
| M-01 | major | Sec. III "Square root"; Sec. III GL paragraph; Sec. VI-B "Honest and guaranteed error" | GL guarantee understated. Check is \|ln_GL(yhat) - r\| <= tau, not \|ln yhat - r\|. Quadrature error is 1.6e-9 on \|r\| <= ln2/2 and 4.2e-8 at \|r\| = 1/2 (tau = 3.7e-9). Guaranteed bound is about 4.5 bits (nearest-integer reduction) and about 7.6 bits (full window), not 4. | Restate the guarantee as tau plus the quadrature error on the stated range, give both numbers, and keep the 12-bit target conclusion. Text only. |
| M-02 | major | Sec. III (r range) vs Sec. V (Pade 4.7 bits) | Reduction range written as [-1/2,1/2); the reported Pade error (4.7 bits) matches an honest reduction to \|r\| <= ln2/2 (direct (3,3) Pade on [-1/2,1/2] is 8.4 bits). | State the honest reduction rule and the check window separately. Text only. |
| M-03 | major | Sec. IV-B (Balancer), Sec. V-C, Limitations | Safe-rounding margin (15126-trade validation) appears only in Limitations. Test distribution underrepresents A_i << B_i. 20/80 port error (4.3e-10) omitted. | Move the validation set to Results; report all three pools; state the input distribution limit. Text now; log-uniform A/B test is a new experiment (out of scope). |
| M-04 | major | Sec. IV (Black-Scholes), Sec. V-F | Black-Scholes input ranges, edge cases, A&S coefficient source and |d| bound not described. | Add ranges and edge-case description to Sec. IV. Text only. |
| M-05 | major | Sec. V-F | "10^6 times smaller than float64 A&S" compares a 50-digit-accurate circuit with a formula whose absolute error is about 7.5e-8 by design. | Remove or reframe as "against a classical approximation with known bound". Text only. |
| M-06 | major | Sec. V-F; Guideline 5; Sec. VI | Black-Scholes overpays in 46% of outputs with no safe rounding applied, against the paper's own rounding guidance. Overpayment magnitude not reported. | Report overpayment in token units, justify not applying safe rounding, and mention it in guidelines. Text only. Applying safe rounding to Black-Scholes is a new experiment (out of scope; minor code change). |
| M-07 | major | Sec. V-B "Backend-aware selection"; Abstract; Contributions | "Differs at every target from 2^-12 to 2^-24" is false per family: optima coincide for exp PWP at 2^-16 and 2^-24 (10 of 12 combinations differ). "Cheapest (s,d)" does not say per family. | State "per family, 10 of 12 (family, target) combinations"; give the table. Text only. |
| M-08 | major | Sec. VI-B "Mechanisms" | "Prover time tracked circuit size" cannot be inferred from fixed-cost-dominated times. The R1CS mechanism is untested (no breakdown by constraint source). | Mark as hypothesis; cite batch (E3) as the only scaling evidence; optionally report constraint breakdown from existing IR counts. Text only; per-source breakdown can come from existing `n_range_check`, `n_mul` columns. |
| M-09 | major | Sec. II (Sridhar paragraph); Sec. I | "Omits DeFi-specific arithmetic" contradicts Sridhar's Bancor application. Comparison is with a re-implementation, not their artifact. Bit conventions asserted equal. GL depth 6 vs their <= 4 not discussed. | Narrow the claim to the three issues; state that Sridhar's artifact was not run; state the bit convention and its difference; discuss depth. Text only. Running the artifact is a new experiment (out of scope). |
| M-10 | major | Table II; Sec. V-A | LUT and GPOLY "miss both targets" but no rows; search grid for LUT capped at s<=8 is not stated in the table. | Add rows (or a footnote with best errors and grid); state that s=12 sigmoid LUT still misses 2^-12. Text only. |
| M-11 | major | Sec. IV (Statistics); Tables II, IV | IQR promised but not reported; medians of five runs; no uncertainty. | Add IQR columns from existing CSVs. Text/table only. |
| M-12 | major | Sec. IV (Correctness gate); Abstract | "Identical outputs" on 10 inputs per circuit is a sample claim, stated as an identity. | Qualify the wording; extending the gate is a new experiment (cheap, but out of scope). |
| M-13 | major | Sec. IV / Limitations (soundness tests) | Tamper tests cover 3 of 34 circuits and none of the GL, Pade, expdiv, Balancer or Uniswap hints. Abstract presents hint discipline as general. | Restrict the claim to the tested circuits. Extending tests is a new experiment (out of scope). |
| M-14 | major | Sec. IV (Trusted setup); Limitations | Groth16 phase 2 (circuit-specific) not described. | State phase 2 procedure and that both phases are benchmark-only. Text only. |
| M-15 | major | Bibliography (`bib/references.bib`; `main.bbl` entries for Kang et al., Sterrett et al., Balancer WeightedMath) | Internal verification notes leaked into rendered references: "no venue stated on the arXiv page; no published version found in Crossref"; "introduces RMM-01. Accessed ..."; a nine-line WeightedMath entry with commit-date notes. | Remove notes from the bib; keep only IEEE fields and URLs. Text only. |
| M-16 | major | Whole document (format) | Rendered PDF is 9 pages; references spill onto page 9 (8 pages body+refs expected). | Trim about 10 lines (shorten URLs and bib entries, tighten Sec. VI). Text only. |
| M-17 | major | Sec. V-E (Ablation), Sec. VI guideline 2 | Ablation uses predicted counts (364 vs 305); Discussion uses measured (421 vs 481); "narrow domain" for exp on [-16,16). | Use one basis; state the predicted-vs-measured ratio; define "narrow". Text only. |
| M-18 | major | Sec. III "Backend-aware selection"; Sec. V-A | Predicted-vs-measured R1CS ratio (median 1.20, range 1.03-1.91) not in main text. | Add to Sec. III or V-A. Text only. |
| m-01 | minor | Sec. V-C (Batch) | Per-evaluation UH gates = total/B; the fall from 5491 to 482 reflects a fixed overhead of about 5k gates (inferred from E3 values). | Say so; note that single-eval and batch numbers are not directly comparable. Text only. |
| m-02 | minor | Sec. V-E (Ablations) | Lazy rescaling sign convention ambiguous ("+19.4%" saving vs "-48.3%"); ablation is R1CS only, but lazy is also selected for UH optima. | Define sign; state the ablation is R1CS only. Text only. |
| m-03 | minor | Sec. V-D; Table IV caption; Sec. VI-B Limitations | Circom s=12 LUT: caption says "did not compile", text says compiled for B<=4 with raised stack limit, B=16 failed. | Make the three statements consistent, distinguishing sigmoid LUT from Balancer LUT. Text only. |
| m-04 | minor | Sec. II/Abstract; Sec. IV | "Error 60 digits" (Intro) vs "50 to 80 digits" (Abstract) vs per-workload references (Sec. IV). | Use one sentence in Sec. IV and align the Intro. Text only. |
| m-05 | minor | Sec. V-D / Table IV | "About 3400 times" vs computed 3318 (7.3e-15/2.2e-18). | Use "about 3300". Text only. |
| m-06 | minor | Sec. V-D | Uniswap "ours" is slightly less accurate than the port after rounding (2.3e-10 vs 2.2e-10); not stated. | State it. Text only. |
| m-07 | minor | Abstract; Sec. V-D | "One ULP" stated without units; true only at smallest price. | Report max absolute error in ULP. Text only (`max_abs_err` exists in CSV). |
| m-08 | minor | Sec. III ln range reduction | Hint-dependent shift and range check on h not stated explicitly. | Add one sentence. Text only. |
| m-09 | minor | Sec. IV (Environment) | Node.js and snarkjs timings are not comparable across backends; stated in Limitations but used in abstract-adjacent discussion. | Move the comparability caveat next to the timing claims. Text only. |
| m-10 | minor | Sec. VI-B guideline 2 | "For exp on a narrow domain" (see M-17). | Covered by M-17. |
| m-11 | minor | Sec. I (contributions) | "34 test circuits (15 functional, 19 primitive)" vs findings "19 per-op synthetic". | Use one term. Text only. |
| m-12 | minor | Acknowledgment | AI-tool disclosure placed in the Acknowledgment section. | Move to a "Use of AI tools" statement if the venue asks for one. Text only. |
| m-13 | minor | Sec. III Padé / GL | Reader cannot see the GL node precision choice (40-bit constants, chosen because 12 bits gave 1e-4 error) in the paper. | Add one sentence. Text only. |
| m-14 | minor | Sec. I | Uses "Q96 port of TickMath" before defining TickMath or the Q96 constants (defined later in Sec. III). | Add a forward reference. Text only. |

Items needing a new experiment, out of scope for text-only revision: M-03 (log-uniform Balancer test), M-06 (safe rounding for Black-Scholes), M-09 (running Sridhar's artifact), M-12 (larger correctness gate), M-13 (tamper tests for all hint types). Each is marked above; the text fixes listed in the same rows are sufficient for a course-project submission.

### Writing and presentation issues

**Clarity for non-specialists**
- Undefined abbreviations: UH (UltraHonk, first used in Table I), RR (range reduction, Table II), ACIR (Fig. 1), BN254 (Sec. III, not explained), G16 and bb (Table IV), E1-E5 and F/W labels (used in captions and text but never defined in Sec. IV), PWP and GPOLY defined only in Sec. III.
- The abstract is dense: "mixed error", "error bits", "R1CS", "UltraHonk gates", "Q64.96" appear without definition. Give one plain sentence for each, or drop the jargon.
- Sec. III eq. (Horner) uses symbols (S_k, rho_k, f_o, g) before a plain-language summary of lazy vs naive rescaling. Add a two-sentence summary before the equation.
- "Honest" and "guaranteed" error (Sec. VI-B) are used without defining the adversary model in one place.

**Figures and tables**
- Fig. 1: box text at footnote size is hard to read at column width; it is readable only when zoomed.
- Fig. 2: annotations (s=6, d=4 etc.) overlap markers; legend at top is small. Mark the chosen point in each panel with a legend entry.
- Fig. 3: six legend entries that differ mainly by marker shape and colour pair (Groth16 blue, bb orange) are hard to tell apart at print size; the caption does not say which curve is which backend beyond the legend. Use distinct line styles and label each series directly.
- Table I (IR operations): the "lin" and "add" rows share one semantics cell; "UltraHonk (Noir)" column header should say "UltraHonk realization". Good otherwise.
- Table II: no LUT/GPOLY rows; "UH gates" column header undefined; footnote $^*$ explained but the 0.0 GL row needs its guaranteed value next to it.
- Table IV: long caption; the Balancer s=12 LUT row omission is explained in the caption and should be a footnote. Column "Prove G16 / bb (s)" should give IQR or drop the spread.

**Captions that do not stand alone**
- Fig. 2 caption refers to "E2" without saying what E2 is.
- Fig. 3 caption says "per-evaluation" without defining evaluation (batch size B) in the caption itself.
- Table III caption does not say the optimum is per backend at 2^-20 only (the caption says so, but the text mentions other targets).
- Table IV caption uses "E4", "E5" and file names; replace the file names with a one-line data source.

**Inconsistent terminology**
- "Mixed error" vs "relative error" vs "e_mix": pick one name for e_mix and use it everywhere.
- "Guaranteed" vs "honest" vs "bound": define once.
- "Cancellation-free" vs "cancel-free" (Table IV) vs "cancel-free, safe"; use one form.
- "Pade" is written as Pad\'{e} in the text but "Padé" in the figure legend; match the rendered form.
- "range reduction" vs "RR" vs "RR+PWP": define the abbreviation at first use.
- "hint" and "hint-and-verify": the paper uses both for the same construction; define once.

**IEEE formatting**
- Page count: 9 pages (see M-16).
- Bibliography contains internal notes (see M-15).
- The \todo macro is defined and no \todo appears in the rendered PDF (checked). The author e-mail TODO is in a comment in `main.tex`; the rendered author block has no e-mail, which some venues require.
- Caption warning in the LaTeX log (caption package, unknown document class) is harmless but appears on every float; it is a symptom of the subcaption/IEEEtran combination and can be left.
- Equations are numbered by IEEE style; cross-references use \cref, which renders as "Eq. (3)". Fine.
- Acknowledgment section placement (before references) follows IEEE, but the AI-disclosure paragraph sits inside it (see m-12).
