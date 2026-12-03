# Sridhar et al. (USENIX Security 2026): reported numbers (Table 2, Table 3) and setup

Source: `https://www.usenix.org/system/files/usenixsecurity26-sridhar.pdf` (18-page PDF, USENIX pp. 5840-5843).
Table 2 is on PDF page 12 (USENIX p. 5841) and was read from a 250-dpi render of that page. Table 3 is in Section 5.2-5.3 text (USENIX p. 5842-5843) and was read from the `pdftotext -layout` text layer. Cells were transcribed by reading the rendered image; no cell is guessed. The Table 2 GL error column is a single vertically merged cell per function, so one value applies to all quantization rows.

## Table 2 (Section 5.1, USENIX p. 5841)

Caption: amortised prover time, 100 calls each. Verifier 3-5 ms across all experiments; proof size 7.6-10.7 KiB. "−" means the lookup/piecewise table would be too large, or for Taylor that the error is too large to compare.

Column order: Error (bits): Lookups | Piecewise Linear | Taylor Series | Ours (Padé) | Ours (GL, merged). Prover (ms): Lookups | Piecewise Linear | Taylor Series | Ours (Padé) | Ours (GL).

### σ(x) (sigmoid)

| Quant. bits | Err Lookups | Err Piecewise | Err Taylor | Err Padé | Err GL (merged) | Ms Lookups | Ms Piecewise | Ms Taylor | Ms Padé | Ms GL |
|---|---|---|---|---|---|---|---|---|---|---|
| 16 | 1 | 5 | 4 | 2 | 4 | 1.05 | 4.18 | 1.00 | 0.98 | 1.09 |
| 32 | 3 | 5 | 6 | 4 | 4 | 1.48 | 6.59 | 1.21 | 1.03 | 1.26 |
| 64 | 5 | − | 10 | 4 | 4 | 2.28 | − | 2.38 | 1.23 | 2.43 |
| 120 | 7 | − | 12 | 6 | 4 | 2.85 | − | 4.34 | 1.80 | 4.09 |

### e^{-x}

| Quant. bits | Err Lookups | Err Piecewise | Err Taylor | Err Padé | Err GL (merged) | Ms Lookups | Ms Piecewise | Ms Taylor | Ms Padé | Ms GL |
|---|---|---|---|---|---|---|---|---|---|---|
| 16 | 1 | 5 | 4 | 2 | 4 | 1.04 | 3.98 | 1.00 | 0.98 | 1.09 |
| 32 | 3 | 5 | 6 | 4 | 4 | 1.46 | 11.50 | 1.20 | 1.03 | 1.53 |
| 64 | 5 | − | 8 | 4 | 4 | 2.30 | − | 1.76 | 1.20 | 2.49 |
| 120 | 7 | − | 10 | 6 | 4 | 2.82 | − | 2.65 | 1.84 | 4.31 |

(Column headers in the table: the first "Lookups" error column and the Ms columns are as printed. The GL error cell is merged, so the value 4 is shared by all four rows of each function.)

### Other rows, for context (same table, same reading)

- tan: Err GL merged 4; Ms GL 1.06 / 1.50 / 2.49 / 4.30 at 16/32/64/120. Ms Padé 1.00 / 1.06 / 1.51 / 1.79.
- cos: Err GL merged 4; Ms GL 1.13 / 1.13 / 2.52 / 4.42. Ms Padé 1.00 / 1.05 / 1.48 / 1.77.
- tanh: Err GL merged 4; Ms GL 1.20 / 1.71 / 2.86 / 6.85. Ms Padé 1.00 / 1.05 / 1.49 / 1.78.
- GeLU: Err GL merged 5; Ms GL 1.19 / 1.68 / 2.77 / 4.82. Ms Padé 1.03 / 1.11 / 1.57 / 2.54.
- x^k: Err GL merged 4; Ms GL 1.20 / 1.77 / 2.95 / 6.79. Ms Padé 1.10 / 1.31 / 1.74 / 2.62.
- erf(x): Err GL merged 5; Ms GL 2.37 / 4.75 / 23.20 / 86.90. Ms Padé 1.01 / 1.12 / 1.65 / 2.49.

## Table 3 (Section 5.2-5.3, USENIX p. 5842-5843)

Quant. 120 bits for both applications. Prover in ms.

| Application | Scheme | Error (bits) | Prover (ms) |
|---|---|---|---|
| Orbital mechanics (Kepler) | Taylor Series | 10 | 98 |
| Orbital mechanics | Ours (Padé) | 8 | 98 |
| Orbital mechanics | Ours (GL) | 5 | 96 |
| Bancor protocol | Taylor Series | 10 | 92 |
| Bancor protocol | Ours (Padé) | 8 | 75 |
| Bancor protocol | Ours (GL) | 4 | 74 |

Both applications: verifier ~4 ms, proof 7-8 KiB (text, Section 5.2/5.3).

## Setup text, as stated in the paper

- Hardware (Section 5, p. 5840): 2023 MacBook Pro, Apple M3 Pro, 36 GB RAM, 12 cores, default Barretenberg parallelism.
- Software (Section 5): Noir (high-level language) on the Barretenberg backend (UltraPLONK). BN254 curve, KZG commitments. **Noir and Barretenberg version numbers are not stated in the paper body.** Check the artifact.
- Inputs (Section 5, p. 5841): real inputs drawn uniformly at random in [−1, 1]. Rescaling is used to choose the quantization domain; this is a change of units only.
- Witness generation: arbitrary-precision arithmetic (mpmath, Python).
- Timing (Section 5.1 and Table 2 caption): "amortised over 100 calls" means the cumulative prover time for proving 100 calls to the function, divided by 100, reported per call.
- Lookups: when the function is decomposable, each subtable has "28 entries" per the text layer (the exponent is most likely 2^8, lost in extraction; not verified visually). The number of subtables grows with the quantization domain. Lookup error is at most 1 bit per input and output value (Section 4.5.3).
- Piecewise linear: accuracy loss fixed to 5 bits; number of segments increased until the approximation error is within that bound (Section 4.5.4).
- Taylor series: "order of the polynomial" adjusted so the accuracy loss is comparable to the proposed methods. **The exact degrees per row are not stated in the paper body.**
- Padé: numerator and denominator have the same order m = n, chosen for the best prover time at a given error (Section 5.1). **The exact (m, n) per row is not stated in the paper body.**
- Gauss–Legendre: the number of nodes/order is chosen "to ensure a reasonable trade-off between accuracy and performance" (Section 5.1). **The exact node count per function is not stated in the paper body.**
- Witness generation uses mpmath (arbitrary precision) so the reference values are accurate; the paper says this is "enough for error measurement for all quantization domains" (Section 5, p. 5841).
- GL error (Section 4.5.1): the two inverse checks together contribute 3 bits, and the weighted-sum step adds a single extra bit from compounding.

## Unstated items to resolve from the artifact

Padé (m, n) per function and quantization, the GL order per function, Taylor degree per row, Noir and bb versions, and the exact parallelism flags. These are in the code/config of the artifact, not in the paper.
