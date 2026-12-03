# Paper outline (agreed by lead; drafting agents follow this)

Title: Backend-Aware Approximation of Non-Polynomial Functions in Zero-Knowledge Circuits for DeFi
Authors: Duong Phuoc Thinh, Cao Trinh Thinh (University of Information Technology, VNU-HCM — to be confirmed by the user). Tutor: Tran Tuan Dung (acknowledged; listed as instructor in the report).
Format: IEEEtran conference, target <= 8 pages incl. references. American English. IEEE citations.
Terminology (keep consistent): "method family", "segment bits s", "degree d", "range reduction (RR)",
"piecewise polynomial (PWP)", "global polynomial (GPOLY)", "lookup table (LUT)", "hybrid RR+PWP",
"hint-and-verify", "mixed error", "error bits", "R1CS constraints", "UltraHonk gates", "multiplicative depth".

## I. Introduction (≈0.8 page)
P1 DeFi computes non-polynomial functions: Uniswap v3 maps ticks to sqrt prices via 1.0001^(t/2) [adams2021uniswap, uniswap2022tickmath];
   Balancer weighted pools need x^w = exp(w ln x) [martinelli2019balancer, balancer2025logexpmath]; option/RMM pricing needs ln, sqrt, Φ [angeris2023replicating].
P2 ZK proofs are increasingly used to verify off-chain DeFi computation and private trading (rollups, private DEX: [baum2021p2dex, engelmann2022zswap]); SNARKs [groth2016size, gabizon2019plonk] natively prove only field add/mul,
   so non-polynomial functions must be approximated in fixed point with lookups [gabizon2020plookup], polynomials, or hints.
P3 Gap: zkML work [liu2021zkcnn, chen2024zkml, sun2024zkllm, weng2021mystique] targets activations at low precision; Sridhar et al. [sridhar2026efficiently]
   propose Gauss-Legendre (GL) quadrature and Padé with constant depth, evaluated on one backend (Noir/Barretenberg), without sqrt/ln and without the DeFi-specific issues:
   (i) on-chain algorithms use 256-bit products that overflow the ~254-bit BN254 field; (ii) cancellation in 1 - x^w; (iii) the direction of rounding (a circuit must not pay out more than the exact amount).
   And the cost of each technique differs between R1CS (Groth16) and Plonkish (UltraHonk) arithmetization.
P4 This work: RQ (from notes/brief.md) in one sentence; approach: one IR, two backends, exact cross-check, error vs cost measurement, backend-aware optimizer.
P5 Contributions (each verifiable; numbers filled from results):
   C1 toolchain + open benchmark: one IR → bit-exact interpreter, Circom, Noir; 34 circuits cross-checked to exact equality; 7 method families × 4 functions × 2 backends.
   C2 measurement study: error/constraints/gates/depth/prove time; key findings (fill from results).
   C3 backend-aware adaptive selection of (family, s, d) (fill from E2).
   C4 DeFi workloads: Uniswap (TickMath not portable; our exp_rr reaches 2^-93.4 relative error, R1CS 3390 vs 5992 for a Q96 port);
      Balancer cancellation-free reformulation: 2.2e-18 max relative error vs 7.3e-15 for the bit-exact port of the on-chain code; safe rounding with 0 overpayments.
P6 roadmap.

## II. Background and Related Work (≈1 page)
A. Arithmetization: R1CS + Groth16 [groth2016size], Circom [bellesmunoz2023circom], snarkjs [iden32026snarkjs];
   PLONK [gabizon2019plonk], HyperPlonk [chen2023hyperplonk], Noir [noirlang2026docs] + Barretenberg UltraHonk [aztec2026barretenberg] with lookup-based range checks.
   Cost intuition: R1CS: one constraint per multiplication, one per bit of a decomposition; UltraHonk: gates incl. lookups, fixed table overhead.
B. Lookup arguments: plookup [gabizon2020plookup], Caulk [zapico2022caulk], cq [eagen2022cq], logUp [habock2022multivariate], Lasso/Jolt [setty2024unlocking, arun2024jolt].
C. Non-polynomial functions in ZK and MPC: zkCNN, ZKML, zkLLM (tlookup), Mystique, Kang et al. [kang2022scaling]; floating point [garg2022succinct];
   Sridhar et al. GL/Padé [sridhar2026efficiently]; MPC: SecureML [mohassel2017secureml], CrypTFlow2 [rathee2020cryptflow2], SiRnn [rathee2021sirnn];
   benchmarking/security of SNARK circuits: zk-Bench [ernstberger2024zkbench], SoK [chaliasos2024sok] (under-constrained hints are the top bug class → our cross-check and tamper tests).
D. Elementary function evaluation: range reduction and table-driven methods [tang1989exp, muller1997elementary], Chebyshev approximation [trefethen2019approximation], Sollya [chevillard2010sollya], CORDIC [volder1959cordic].
E. DeFi math: CFMMs [angeris2020improved, angeris2020uniswap], Uniswap v3, Balancer, StableSwap [egorov2019stableswap].
End with positioning sentence.

## III. Method (≈2 pages)
A. Fixed-point model and threat model: X = round(x·2^f) in BN254; floor truncation; malicious prover controls all hints; every hint must be pinned by constraints; correctness = completeness on domain + error bound.
B. One IR, three back ends (Fig. 1 TikZ overview: fitting (mpmath) → IR builder → {interpreter → error metrics; Circom emitter → R1CS/Groth16; Noir emitter → ACIR/UltraHonk} + cross-check). List the IR ops and their R1CS cost (Table I: op, semantics, R1CS cost, UltraHonk realisation).
C. Method families (one paragraph each, with cost): LUT (2^s entries, one-hot in R1CS, ROM array in Noir); PWP (uniform 2^s segments, top bits index a coefficient table, centred local variable, Horner); GPOLY (s=0);
   RR for exp (x = k ln2 + r, k hinted, r range-checked to [-1/2,1/2), 2^k from bits of k) and ln (hinted exponent via ilog2, mantissa normalised and range-checked to [1,2)); hybrid RR+PWP;
   hint-and-verify sqrt (Y = isqrt(X 2^f), check Y^2 <= X 2^f < (Y+1)^2); sigmoid by symmetry fold (σ(-x) = 1-σ(x)) or exp+division;
   paper-direction: Padé (m,m) with division hint; GL inverse check for exp (prove ln y = ∫_1^y dt/t ≈ r within tolerance τ), GL quadrature for ln m directly.
   Rescaling: naive (truncate after every multiplication) vs lazy (truncate only when the field budget of 240 bits would be exceeded).
D. Adaptive backend-aware selection: search over family × s ∈ [0,8] × d ∈ [1,10] × rescaling; exact error on the grid (mixed metric) with float pre-filter; cost = measured or predicted constraints (R1CS) / gates (UltraHonk); return the cheapest config meeting eps and the Pareto frontier.
E. DeFi workloads: W1 Balancer out-given-in with in-circuit MAX_IN_RATIO; cancellation-free form Ao = Bo·v·H(v), v = w·u·L(u), u = Ai/(Bi+Ai), L(u) = -ln(1-u)/u, H(v) = (1-e^{-v})/v; safe rounding Ao - ceil(δ·Ao).
   W2 Uniswap v3: TickMath's Q128 products reach 2^256 > p ≈ 2^254 → port at Q96 with per-bit truncation; ours: exp_rr from tick·ln(1.0001)/2 at scale 110 to output scale 96 with ceil rounding.

## IV. Experimental Setup (≈0.5 page)
Hardware/software (bench_env.txt). Domains and f. Error grid and metrics (mixed error, error bits = log2(max(1, e·2^f))). Cost metrics. Repetitions (1 warm-up + 5, median/IQR). Cross-check gate. Trusted setup: local single-contributor ptau (benchmark only). Baselines list.

## V. Results (≈2 pages) — from code/results only
A. Main comparison (Table II, E1). B. Backend-aware selection (Fig. 2 Pareto, E2 selections). C. Batch amortization (Fig. 3, E3). D. Ablations (lazy vs naive; RR on/off). E. DeFi workloads (Table III, E4 + workloads_accuracy).

## VI. Discussion (≈0.7 page)
Answer RQ; depth vs cost (SNARK cost tracks size not depth — contrast with Sridhar's depth focus); guidelines for DeFi circuit designers; limitations; threats to validity.

## VII. Conclusion + future work (≈0.3 page)
