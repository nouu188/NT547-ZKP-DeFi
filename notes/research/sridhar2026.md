# Sridhar et al. (USENIX Security 2026): Efficiently Provable Approximations for Non-Polynomial Functions

Research notes. Primary source is the paper PDF (usenix26 proceedings version, 18 pages). Page numbers below are the printed proceedings page numbers (5831-5847), and "Table N" refers to the paper's own tables.

## Bibliographic info

- **Title:** Efficiently Provable Approximations for Non-Polynomial Functions
- **Authors (as printed in PDF):** Sriram Sridhar (UC Berkeley); Shravan Srinivasan (Lagrange Labs); Dimitrios Papadopoulos (HKUST); Charalampos Papamanthou (Lagrange Labs and Yale University)
- **Affiliations:** UC Berkeley; Lagrange Labs; Hong Kong University of Science and Technology (HKUST); Lagrange Labs and Yale University. The PDF footnote says Sridhar's work was "partly conducted at Lagrange Labs" (*). The ePrint page lists Papamanthou as "Yale University, Lagrange Labs" (order differs, same affiliations).
- **Venue:** Proceedings of the 35th USENIX Security Symposium, August 12-14, 2026, Baltimore, MD, USA. ISBN 978-1-939133-58-8 (PDF title page).
- **Preprint:** IACR ePrint 2025/2326 (received 2025-12-26; last revised 2026-08-30 per ePrint page; license CC BY 4.0).

## Verified URLs

| Resource | URL | Status |
|---|---|---|
| USENIX presentation page | https://www.usenix.org/conference/usenixsecurity26/presentation/sridhar | Fetched (WebFetch) |
| USENIX paper PDF | https://www.usenix.org/system/files/usenixsecurity26-sridhar.pdf | Fetched and read in full text (18 pp.) |
| USENIX artifact appendix PDF | https://www.usenix.org/system/files/usenixsecurity26-artifact-sridhar.pdf | Listed in search results; NOT read |
| USENIX slides | https://www.usenix.org/system/files/sec26_slides_sridhar.pdf | Listed by WebFetch; NOT read |
| IACR ePrint 2025/2326 | https://eprint.iacr.org/2025/2326 | Fetched (WebFetch summary) |
| Artifact (code + scripts) | https://zenodo.org/records/20246456 | Stated in paper Appendix B (Open Science); NOT opened |

No GitHub repository was found. The USENIX page shows artifact badges (Available, Functional, Reproduced) per the WebFetch summary; I did not verify which badges are displayed.

## Abstract (verbatim, from PDF p. 1; column breaks removed, hyphenation rejoined)

> Zero-Knowledge Proofs (ZKPs) are now widely used to verify the correctness of various types of computations. However, despite phenomenal advancements, current ZKPs are inefficient for applications that need accurate evaluation of non-polynomial functions over floating-point numbers, such as machine learning, decentralized finance, scientific computing, and geolocation. Current state-of-the-art approaches typically emulate floating-point numbers using fixed-point representations (via quantization), and handle non-polynomial functions using lookup tables, piece-wise or low-degree polynomial approximations, which lead to sub-optimal performance and/or loss in accuracy or generality, limiting their potential for adoption in practice.
>
> In this work, we present a general framework for approximating a large class of non-polynomial functions using Gauss-Legendre quadrature, which supports efficient ZKPs of correct computation. We show that our approach can scale to decrease the error up to the inherent limits imposed by quantization, without increasing the multiplicative circuit depth beyond a small constant (≤ 4). This is a strong deviation from prior approximation techniques, where decreasing the error leads to increased multiplicative depth – the main factor determining the error growth of an approximation. We implement and evaluate our approach in Noir/Barretenberg, and we obtain absolute errors 2 − 256× lower than comparable baselines for most non-polynomial functions with low prover overhead. We also demonstrate an efficient prover and low errors for high-accuracy applications in DeFi and astronomy that require non-polynomial functions, again obtaining errors 4 − 64× lower than the baseline approximations.

Note: the PDF text layer shows "2 − 256×" with the dash apparently rendered as a range. Section 1 (Summary of Contributions, item 3) says "as much as a 256× reduction in absolute error", so the range reading "2-256x" is consistent with the body. An earlier WebFetch summary rendered this as "2^256", which is wrong; the PDF does not say that.

## Problem statement

Prove in a zk-SNARK the correct evaluation of non-polynomial (transcendental) functions over large quantization domains, with low prover overhead and low absolute error (Section 1: "Can we prove the correct evaluation of a wide range of non-polynomial functions over large domains with low prover overhead and low absolute error?"). Floating-point is emulated over F_p at high cost (Section 1 cites >8,000 constraints per FP32 multiply in [47] and 64-209 constraints in [10]), so the paper uses fixed-point encoding with a scaling factor s (Section 3: ā = ⌊a·2^s⌋).

## Technique

Two techniques, both proved with non-determinism (prover supplies inverses/witnesses; circuit checks multiplications):

1. **Gauss-Legendre quadrature (primary contribution, Section 4.3).** Many functions f have an inverse whose derivative is algebraic, so f(x) can be written as x = ∫ g(t) dt with g algebraic (Table 1 gives integral forms for e^x, σ(x), tanh, cos, tan, x^k, erf, etc.). The integral is approximated by Σ w_i / (t_i + r) with n nodes t_i and weights w_i. Circuit has constant multiplicative depth regardless of n; the n inverse checks are independent and parallelisable. Error does not compound across terms (weights sum to 2), so error is independent of the domain size and number of terms (Section 1, "High accuracy").
   - Numerical stability trick (Section 4.5.1): write terms as 2y·t_i / (2y·t_i - t_i + 1) so denominators are not near zero.
   - Error budget (Section 4.5.1): Step 1 ≤ 2 bits, Step 2 total 3 bits, Step 3 adds one extra bit.
2. **Padé approximants (independent contribution, Section 4.2).** Rational (m,n) approximants with the same number of Taylor terms but half the degree, giving fewer iterated multiplications (depth O(log d)). Claimed as the first use of Padé approximants for ZK non-polynomial evaluation (Section 1, contribution 2). Error bound (Section 4.5.2): at most 2⌊log d⌋ + 1 bits, d = max(m, n); the authors set m = n.

Baselines use the same non-deterministic multiplication check (Section 4.1), which the authors say they also used for the baselines.

## Functions covered

- Section 4.4 classes: activation (sigmoid, GeLU, SoftMax via exponentials), trigonometric (cos, tan, tanh; arccos/arctan/artanh inverses), power (x^k, and products via logs), non-elementary (erf, Gamma function).
- Table 1 lists integral representations for e^x, σ(x), tanh(x), cos(x), tan(x), x^k, erf(x) (the text-layer extraction of Table 1 is garbled; only these labels were read reliably).
- Table 2 microbenchmarks cover 8 functions: tan, cos, tanh, σ(x), GeLU, x^k, e^(-x), erf(x). The text says "eight non-polynomial functions using five different approximation approaches" (Section 5.1, p. 5842).
- Section 5.1 text lists "trigonometric functions (tan, cos, tanh), activation functions (sigmoid and GeLU), power functions (x^k), and non-elementary functions (erf and e^-x)".
- Not covered: sqrt and log are not in Table 2 (log appears only inside the x^k construction). I did not find them benchmarked.

## Implementation / frameworks

- Noir (Noir Lang), a Rust-like DSL, with the Barretenberg backend (UltraPLONK), BN254 curve, KZG commitments (Section 5, p. 5841).
- Custom lookup tables used for the lookup baseline (Noir native support); range checks via lookups.
- Witness generation in Python with mpmath (arbitrary precision) (Section 5, p. 5841).
- Hardware: 2023 MacBook Pro, Apple M3 Pro, 36 GB RAM, 12 cores (p. 5841).
- Verifier time 3-5 ms; proof sizes 7.6-10.7 KiB (Table 2 caption and p. 5842).
- Artifact: Zenodo record 20246456 (Appendix B): source for GL and Padé in Noir/Barretenberg, baselines, evaluation scripts, README. Paper states accuracy numbers in the tables "were computed manually and are not part of the artifact".

## Key results (numbers as printed)

**Table 2 (microbenchmarks; prover time in ms, amortised over 100 calls; error in bits).** Quantization domain 16/32/64/120 bits. GL = Gauss-Legendre (ours), Padé = ours.
- GL error (merged "Ours (GL)" error column, constant across quantization): tan 4; cos 4; tanh 4; σ(x) 4; GeLU 5; x^k 4; e^-x 4; erf(x) 5 (bits).
- Padé error: tan 2/4/6/6; cos 2/4/6/6; σ 2/4/4/6; erf 4/6/8/8 (bits at 16/32/64/120). (Read from Table 2 image, p. 5841.)
- GL prover time at 120 bits: tan 4.30 ms; σ(x) 4.09 ms; x^k 6.79 ms; erf 86.90 ms (erf at 64 bits: 23.20 ms).
- Lookup-table prover time at 16 bits: tan 20.20 ms; cos 13.50 ms; σ 1.05 ms; erf 14.20 ms.
- Taylor series error at 120 bits: tan "−" (not meaningful), σ 12, GeLU 12, erf 10 (bits).

**Text claims, Section 5.1 (p. 5841-5842):**
- "For larger quantization domains (64 bits and above), our Gauss-Legendre quadrature approach has accuracy of 1-8 bits better than all baselines, which translates to 2-256× better absolute error." (p. 5842)
- "For smaller quantization domains (16 and 32 bits), our Gauss-Legendre quadrature approach is up to 19×, 11.7×, and 1.25× faster than lookup tables, piecewise linear approximations, and Taylor series methods, respectively." (p. 5842)
- Padé: "up to 20.1×, 15.8×, and 1.7× faster than lookup tables, piecewise linear approximations, and Taylor series methods" at 16/32 bits (p. 5842). Padé is "at least 2-3×" faster and more accurate at 64 bits and above (p. 5842).
- Intro contribution 3 (p. 5833) gives the Padé speedup vs Taylor as **2.8×**, while Section 5.1 gives **1.7×** for the same 16/32-bit comparison. This is an internal inconsistency in the paper.

**Table 3 (application benchmarks, 120-bit quantization, p. 5842):**

| Application | Scheme | Error (bits) | Perf. (ms) |
|---|---|---|---|
| Orbital Mechanics (Kepler's equation) | Taylor Series | 10 | 98 |
| | Ours (Padé) | 8 | 98 |
| | Ours (GL) | 5 | 96 |
| Bancor Protocol (DeFi pricing) | Taylor Series | 10 | 92 |
| | Ours (Padé) | 8 | 75 |
| | Ours (GL) | 4 | 74 |

Text (Section 5.2/5.3): "2-6 bits better accuracy, which translates to 4-64× better absolute error" (DeFi, p. 5843; the intro says "4-64x" for both applications on p. 5833). Verifier ~4 ms, proof 7-8 KiB.

**Constraint-count comparisons (Appendix E, p. 5847; scaling factor 64):**
- Table 4 (amortised over 10^4 ops, vs IEEE-754 FP from [10]): ADD 2.25 (ours) vs 85 ([10]), improvement 37.78×; MUL 4.56 vs 64, improvement 14×.
- Table 5 (GeLU PLONK gate cost). Columns as printed: Size | Our Work | [38] | Baseline (from [38]). n=1: 3.5×10^3 | 1.7×10^4 | 1.7×10^7; n=16: 7.1×10^3 | 2.3×10^5 | 2.8×10^8; n=256: 6.4×10^4 | 3.2×10^6 | 4.4×10^9. (The meaning of the last column is as printed; I did not resolve it further.)

## Baselines compared

- Lookup tables (decomposable where possible), Noir custom tables (cited [8, 13, 34, 40] family; implementation in Noir).
- Piecewise linear approximation [15, 43] (fixed 5-bit loss target, Section 4.5.4).
- Taylor series [26, 33] (polynomial).
- Floating-point ZK work: [10] (full IEEE-754 FP32 emulation, 64-209 constraints/op; used in Table 4); [47] (>8000 constraints; cited in intro); [16], [38] (quasi-compliant; [38] is GeLU-specific, used in Table 5).
- Qualitative only: fixed-point works [21, 27, 37, 42, 56, 57] (lookup), VOLE-based [21, 29].

## Limitations (stated or evident in the paper)

The paper has no dedicated "Limitations" section. Points stated in the text:
- Quadrature does not achieve the theoretically optimal (quantization-limited) accuracy of lookup tables, but applies to arbitrary domains (Section 1, contribution 1).
- Prover time for GL grows with quantization bits for some functions (erf: 4.75 ms at 32 bits, 23.20 ms at 64 bits, 86.90 ms at 120 bits, Table 2). (Inferred from table values; the paper does not comment on this.)
- Padé is "achieving slightly higher error but better performance than our novel quadrature-based approach" (Section 1, contribution 2).
- Relies on non-determinism; not suitable for MPC-based privacy-preserving ML (Section 6).
- Input range must be restricted to [-1,1] via quantization-domain choice (Section 4.5).
- Floating-point comparisons are limited to FP32/FP64 precision; fixed-point is claimed to scale with bits.
- Accuracy numbers in tables were computed manually and are not in the artifact (Appendix B).

Future work (Section 6): custom sum-check-based backend to exploit parallelism of wide, constant-depth circuits.

## BibTeX

Built from facts on the USENIX PDF (not from DBLP: DBLP API returned an access-denied page). No page numbers were given on the source, so none are included. The URL and month are from the PDF title block.

```bibtex
@inproceedings{sridhar2026efficiently,
  author    = {Sriram Sridhar and Shravan Srinivasan and Dimitrios Papadopoulos and Charalampos Papamanthou},
  title     = {Efficiently Provable Approximations for Non-Polynomial Functions},
  booktitle = {35th USENIX Security Symposium},
  year      = {2026},
  month     = {August},
  address   = {Baltimore, MD, USA},
  url       = {https://www.usenix.org/conference/usenixsecurity26/presentation/sridhar}
}
```

## What I could not verify

- The USENIX presentation page itself was only partly read (WebFetch summary, quoted abstract was truncated). The abstract above is from the PDF.
- The artifact appendix PDF, the slides, and the Zenodo artifact were not opened; the artifact badges were not checked.
- The DBLP entry does not exist or is not reachable (API blocked). The booktitle is taken as printed on the PDF ("35th USENIX Security Symposium"); the "(USENIX Security 26)" suffix that appeared in a WebFetch summary of the presentation page was not confirmed in the PDF.
- Table 5 column semantics ("Baseline (from [38])") are as printed, not interpreted.
- Constraint-count figures in Table 4/5 are not reproduced; I did not run the artifact.
- The Section 5.1 vs intro discrepancy (2.8× vs 1.7×) is reported as printed, not resolved.
- The Table 2 per-row ratios were not recomputed.
- ePrint 2025/2326 was only read via WebFetch summary, not the full ePrint PDF; I assumed its content matches the USENIX version (both have the same title and authors; the ePrint summary quoted "2-256×" consistent with the PDF).
