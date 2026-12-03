# DeFi non-polynomial formulas and approximation theory: research notes

Access date for all web sources: 2026-12-03. Verification method: raw source files were downloaded with curl and grepped, PDFs were extracted with pdftotext, and bibliographic data was taken from Crossref or arXiv/ePrint citation metadata. WebFetch summaries were used only where stated, and are marked.

## 1. DeFi formula catalogue

### 1.1 Uniswap v3: tick to sqrt price (TickMath)

- **Formula:** price P = 1.0001^tick; stored as sqrtPriceX96 = sqrt(1.0001^tick) * 2^96 (Q64.96). Whitepaper defines the tick index via log base 1.0001 of price (Adams et al., Sec. on oracle, "log_1.0001 (P)").
- **Non-polynomial function:** exponential (power with real base) and square root. Inverse is a logarithm (getTickAtSqrtRatio).
- **Input range and constants (verified in raw source):** `MIN_TICK = -887272`, `MAX_TICK = -MIN_TICK`; `MIN_SQRT_RATIO = 4295128739`; `MAX_SQRT_RATIO = 1461446703485210103287273052203988822378723970342`. Guard: `require(absTick <= uint256(MAX_TICK), 'T')`.
- **How it is computed (verified, lines 25–53):** binary exponentiation in fixed point. `ratio` starts at `0xfffcb933bd6fad37aa2d162d1a594001` if the bit 0x1 of |tick| is set, else `2^128` (0x100000000000000000000000000000000). For each bit 0x2 ... 0x80000 that is set in |tick|, `ratio = (ratio * C_bit) >> 128`. There are **21 hex literals in total**: 2 starting values and **19 per-bit constants** (0x2 through 0x80000, one per bit of a 20-bit integer). If tick > 0, `ratio = type(uint256).max / ratio`. Final step: `sqrtPriceX96 = uint160((ratio >> 32) + (ratio % (1 << 32) == 0 ? 0 : 1))`, which converts Q128.128 to Q128.96 and rounds up.
- **Precision:** the constants are 128-bit fixed point. The code comment states the result is rounded up. The per-bit constants are precomputed; no runtime exp or log is called.
- **Source:** https://raw.githubusercontent.com/Uniswap/v3-core/main/contracts/libraries/TickMath.sol (repo https://github.com/Uniswap/v3-core, file contracts/libraries/TickMath.sol). Whitepaper: https://uniswap.org/whitepaper-v3.pdf (title "Uniswap v3 Core", March 2021, Adams, Zinsmeister, Salem, Keefer, Robinson).

### 1.2 Balancer weighted pool: out-given-in

- **Invariant (verified, whitepaper Eq. 11):** product over tokens k of (B_k)^{W_k} is constant across a trade; for a trade of A_i in for A_o out: `(B_o - A_o)^{W_o} * (B_i + A_i)^{W_i} = B_o^{W_o} * B_i^{W_i}` (rearranged from the displayed Eq. 11 with other tokens unchanged).
- **Out-given-in closed form:** A_o = B_o * (1 - (B_i/(B_i + A_i))^{w_i/w_o}). This form is the one given in the task; I derived it from the verified invariant and did not check the exact equation number printed in the paper.
- **Non-polynomial function:** real power with a non-integer exponent w_i/w_o, which needs exp and ln: x^y = exp(y * ln x).
- **On-chain implementation:** `LogExpMath.sol` (library in balancer-v2-monorepo). Verified in the mirror copy (see "Source provenance" below):
  - All arguments and returns are 18-decimal fixed point (`ONE_18 = 1e18`).
  - Intermediate values use 20-decimal fixed point (`ONE_20 = 1e20`), and 36-decimal fixed point for ln (ln_36).
  - `MAX_NATURAL_EXPONENT = 130e18`, `MIN_NATURAL_EXPONENT = -41e18`. exp reverts outside this range.
  - ln_36 is used only for arguments near 1: `LN_36_LOWER_BOUND = ONE_18 - 1e17` (0.9) to `LN_36_UPPER_BOUND = ONE_18 + 1e17` (1.1). The source comment says ln(0.9) and ln(1.1) can be represented with 36 decimals.
  - exp(x) is computed by decomposing x into powers of two, x_n = 2^(7-n), using precomputed a_n = e^(x_n), then a Taylor series for the small remainder at 20-decimal precision.
  - Multiplications are inlined and must be divided by ONE; the source warns of this.
- **Precision claim:** the file states only that results are computed with extra internal decimals (20, or 36 for ln) and returned at 18 decimals. It does not state a numeric error bound. Any ULP or relative-error figure must be measured, not cited.
- **Source:** https://cdn.jsdelivr.net/npm/@aurora-balancer-labs/v2-solidity-utils@2.4.0/contracts/math/LogExpMath.sol (npm mirror of an Aurora-maintained fork; not the canonical balancer-labs repo, which I did not fetch). Whitepaper: https://docs.balancer.fi/whitepaper.pdf (Fernando Martinelli, Nikolai Mushegian, v2019-09-19; "A non-custodial portfolio manager, liquidity provider, and price sensor"). The URL https://balancer.fi/whitepaper.pdf returned 404.

### 1.3 Curve StableSwap: invariant solved by Newton iteration

- **Whitepaper caveat (verified):** the Egorov 2019 paper says it "is a brief version which doesn't show all the details (most notably, the StableSwap invariant)". It therefore does not contain the invariant or the Newton solver. Do not cite it for the invariant equation.
- **Implementation (verified in source):** `get_D` in `StableSwap3Pool.vy` (https://raw.githubusercontent.com/curvefi/curve-contract/master/contracts/pools/3pool/StableSwap3Pool.vy, 847 lines, master branch, not pinned to a commit). Loop `for _i in range(255)`; each step computes `D_P = D^(n+1) / (n^n * prod x_i)` by a multiply-divide loop over coins, then `D = (Ann * S + D_P * N_COINS) * D / ((Ann - 1) * D + (N_COINS + 1) * D_P)`, where `Ann = amp * N_COINS` and S = sum of balances. Stops when |D - Dprev| is at most 1 (integer arithmetic). `get_y` solves for one balance with the same kind of 255-iteration Newton loop (line 387).
- **Non-polynomial?** The invariant is a polynomial in the balances but has no closed-form root for D or y at general n, so it is solved iteratively. The needed operations are integer multiply and divide only.
- **Whitepaper (Egorov 2019):** https://curve.finance/files/stableswap-paper.pdf (redirects from https://curve.fi/files/stableswap-paper.pdf). Title "StableSwap - efficient mechanism for Stablecoin liquidity", Michael Egorov, November 10, 2019.

### 1.4 Black-Scholes in on-chain options

- **Formula:** call price C = S N(d1) - K e^{-rT} N(d2), with d1 = (ln(S/K) + (r + sigma^2/2) T) / (sigma sqrt T). Needs ln, sqrt, exp, and the standard normal CDF N(.).
- **Primitive RMM-01:** RMM-01 replicates a Black-Scholes covered call using a replicating market maker (RMM). Sterrett, Jepsen, Kim (arXiv 2205.09890, 2022-05-19) introduced it: "RMM-01 is the first implementation of an on-chain expiring option mechanism that relies on arbitrage rather than an external oracle for price."
- **Angeris et al. (arXiv 2103.14769):** the general RMM construction. Abstract: "We present a method for constructing Constant Function Market Makers (CFMMs) whose portfolio value functions match a desired payoff." It covers options and swaps. Note: the author list is Angeris, Evans, Chitra. Kao, Chiang, and Noyes are not authors of this paper; they are authors of the Uniswap-markets paper.
- **Lyra (now Derive):** the Lyra Black-Scholes contract reportedly implements exp, ln, sqrt, std normal, and std NormalCDF functions. This comes from a third-party article (ChainCatcher) and is **not verified** against the repo. See Unverified.

### 1.5 Fixed-point libraries: algorithms (verified from source)

- **ABDK Math 64.64** (https://raw.githubusercontent.com/abdk-consulting/abdk-libraries-solidity/master/ABDKMath64x64.sol, 750 lines):
  - `log_2`: integer part from the most significant bit via shifts, then a 64-iteration loop of squaring the mantissa (`ux *= ux`), extracting one result bit per iteration.
  - `ln(x) = log_2(x) * ln2`, where ln2 is the 128-bit constant `0xB17217F7D1CF79ABC9E3B39803F2F6AF`.
  - `exp_2`: starts from `2^128` and, for each set bit of x, multiplies by a precomputed 128-bit constant (the first is `0x16A09E667F3BCC908B2FB1366EA957D3E`, approximately sqrt(2) in Q128). This is a table-of-constants, bit-by-bit method, not a polynomial. Overflow guard `require(x < 0x400000000000000000)`, which is x < 4 in 64.64 format (the raw value is 2^66, i.e. 4 times 2^64).
  - `sqrt`: `sqrtu` estimates the result from the most significant bit by shifts; the iteration body was not read in full.
- **PRBMath** (https://raw.githubusercontent.com/PaulRBerg/prb-math/main/src/sd59x18/Math.sol, 770 lines; README at https://github.com/PaulRBerg/prb-math):
  - `exp2`: converts x to a 192.64 format and calls `Common.exp2` (the 192.64 routine in the common library, not read in full). Inputs at or above 192e18 revert.
  - `log2`: integer part by most significant bit (`Common.msb`), then an iterative approximation (the code's NatSpec links the Wikipedia "Iterative approximation" method). Source notes: "the results are not perfectly accurate to the last decimal."
  - `sqrt`: Babylonian method, result rounded toward zero (NatSpec).
  - `exp` and `ln` are built from these primitives (exp via exp2 of x * log2(e); ln via log2 times ln2). This last point is from the library structure and was not fully read.

## 2. Approximation-theory notes for the ZK design

- **Range reduction (verified from sources above):** all three on-chain families use it. TickMath splits the exponent into bits and multiplies precomputed constants. ABDK `exp_2` and `log_2` split x into an integer part plus fractional bits. Balancer `exp` decomposes x into powers of two (x_n = 2^(7-n)) and handles the remainder with a Taylor series. Range reduction turns an unbounded input into a bounded remainder, so a circuit only needs a small polynomial or table per piece.
- **Table-driven methods:** Tang (1989, ACM TOMS 15(2), DOI 10.1145/63522.214389) is the canonical table-driven exp: a small table of 2^(j/N) values plus a short polynomial for the remainder. Its 1990 and 1992 companions cover log and expm1 (DOIs 10.1145/98267.98294 and 10.1145/146847.146928, verified in Crossref).
- **Minimax vs. Chebyshev:** Trefethen (SIAM 2019 extended edition, DOI 10.1137/1.9781611975949) covers both: Chebyshev interpolation is near-minimax and cheap to compute, while the true minimax (Remez) polynomial has the smallest maximum error for a given degree. For a fixed-degree circuit, the Remez error is the lower bound. Note: I have not checked the book's exact theorem numbers, so cite by chapter only after verifying.
- **Tooling:** Sollya (Chevillard, Joldeş, Lauter, ICMS 2010, DOI 10.1007/978-3-642-15582-6_5) is the standard tool for minimax polynomials with rounding-error bounds. The `fpminimax` command is part of Sollya, but I did not verify it separately.
- **CORDIC:** Volder (1959, IRE Trans. Electronic Computers EC-8(3), DOI 10.1109/TEC.1959.5222693, pp. 330–334). It uses only shifts and adds, so it is a shift-add iterative method, not polynomial. In ZK it trades many rounds for few multiplications, so its cost profile differs from polynomial approximation.
- **Muller** (Elementary Functions: Algorithms and Implementation, Birkhäuser; Crossref lists 1997, DOI 10.1007/978-1-4757-2646-6) covers range reduction, table methods, and error analysis in general. Crossref also lists a 2006 record (DOI 10.1007/b137928), which may be a later edition; I did not verify that edition's contents.

## 3. Verified BibTeX

Academic entries: BibTeX taken from Crossref (`/works/<DOI>/transform/application/x-bibtex`) or from arXiv/ePrint citation metadata. Whitepapers and code: @misc with the exact URL and the year printed on the document; `note = {Accessed 2026-12-03}`.

```bibtex
@misc{adams2021uniswap,
  title        = {Uniswap v3 Core},
  author       = {Adams, Hayden and Zinsmeister, Noah and Salem, Moody and Keefer, River and Robinson, Dan},
  year         = {2021},
  month        = mar,
  howpublished = {\url{https://uniswap.org/whitepaper-v3.pdf}},
  note         = {Accessed 2026-12-03}
}

@misc{martinelli2019balancer,
  title        = {Balancer: A non-custodial portfolio manager, liquidity provider, and price sensor},
  author       = {Martinelli, Fernando and Mushegian, Nikolai},
  year         = {2019},
  howpublished = {\url{https://docs.balancer.fi/whitepaper.pdf}},
  note         = {Version v2019-09-19. Accessed 2026-12-03}
}

@misc{egorov2019stableswap,
  title        = {StableSwap - efficient mechanism for Stablecoin liquidity},
  author       = {Egorov, Michael},
  year         = {2019},
  month        = nov,
  howpublished = {\url{https://curve.finance/files/stableswap-paper.pdf}},
  note         = {Brief version; the StableSwap invariant is not included in this paper. Accessed 2026-12-03}
}

@misc{tickmath2021source,
  title        = {TickMath.sol (Uniswap v3-core, contracts/libraries/TickMath.sol)},
  author       = {{Uniswap Labs}},
  howpublished = {\url{https://raw.githubusercontent.com/Uniswap/v3-core/main/contracts/libraries/TickMath.sol}},
  note         = {Source file has no year in its header. Accessed 2026-12-03}
}

@inproceedings{angeris2020improved,
  title     = {Improved Price Oracles: Constant Function Market Makers},
  author    = {Angeris, Guillermo and Chitra, Tarun},
  booktitle = {Proceedings of the 2nd ACM Conference on Advances in Financial Technologies (AFT '20)},
  publisher = {ACM},
  year      = {2020},
  month     = oct,
  pages     = {80--91},
  doi       = {10.1145/3419614.3423251}
}

@article{angeris2020uniswap,
  title     = {An Analysis of Uniswap markets},
  author    = {Angeris, Guillermo and Kao, Hsien-Tang and Chiang, Rei and Noyes, Charlie and Chitra, Tarun},
  journal   = {Cryptoeconomic Systems},
  publisher = {Knowledge Futures},
  year      = {2020},
  month     = nov,
  doi       = {10.21428/58320208.c9738e64}
}

@misc{angeris2021replicating,
  title         = {Replicating Market Makers},
  author        = {Angeris, Guillermo and Evans, Alex and Chitra, Tarun},
  year          = {2021},
  month         = mar,
  eprint        = {2103.14769},
  archivePrefix = {arXiv},
  howpublished  = {arXiv:2103.14769},
  note          = {Accessed 2026-12-03}
}

@article{angeris2023replicating,
  title     = {Replicating market makers},
  author    = {Angeris, Guillermo and Evans, Alex and Chitra, Tarun},
  journal   = {Digital Finance},
  volume    = {5},
  number    = {2},
  pages     = {367--387},
  year      = {2023},
  month     = apr,
  doi       = {10.1007/s42521-023-00082-0}
}

@misc{sterrett2022replicating,
  title         = {Replicating Portfolios: Constructing Permissionless Derivatives},
  author        = {Sterrett, Estelle and Jepsen, Waylon and Kim, Evan},
  year          = {2022},
  month         = may,
  eprint        = {2205.09890},
  archivePrefix = {arXiv},
  howpublished  = {arXiv:2205.09890},
  note          = {Introduces RMM-01. Accessed 2026-12-03}
}

@inbook{chevillard2010sollya,
  title     = {Sollya: An Environment for the Development of Numerical Codes},
  author    = {Chevillard, Sylvain and Jolde{\c{s}}, Mioara and Lauter, Christoph},
  booktitle = {Mathematical Software -- ICMS 2010},
  publisher = {Springer Berlin Heidelberg},
  year      = {2010},
  pages     = {28--31},
  doi       = {10.1007/978-3-642-15582-6_5}
}

@article{tang1989exp,
  title     = {Table-driven implementation of the exponential function in IEEE floating-point arithmetic},
  author    = {Tang, Ping-Tak Peter},
  journal   = {ACM Transactions on Mathematical Software},
  volume    = {15},
  number    = {2},
  pages     = {144--157},
  year      = {1989},
  month     = jun,
  doi       = {10.1145/63522.214389}
}

@book{trefethen2019approximation,
  title     = {Approximation Theory and Approximation Practice, Extended Edition},
  author    = {Trefethen, Lloyd N.},
  publisher = {Society for Industrial and Applied Mathematics},
  year      = {2019},
  month     = jan,
  doi       = {10.1137/1.9781611975949}
}

@book{muller1997elementary,
  title     = {Elementary Functions: Algorithms and Implementation},
  author    = {Muller, Jean-Michel},
  publisher = {Birkh{\"a}user Boston},
  year      = {1997},
  doi       = {10.1007/978-1-4757-2646-6}
}

@article{volder1959cordic,
  title     = {The CORDIC Trigonometric Computing Technique},
  author    = {Volder, Jack E.},
  journal   = {IRE Transactions on Electronic Computers},
  volume    = {EC-8},
  number    = {3},
  pages     = {330--334},
  year      = {1959},
  month     = sep,
  doi       = {10.1109/TEC.1959.5222693}
}

@inbook{baum2021p2dex,
  title     = {P2DEX: Privacy-Preserving Decentralized Cryptocurrency Exchange},
  author    = {Baum, Carsten and David, Bernardo and Frederiksen, Tore Kasper},
  booktitle = {Applied Cryptography and Network Security},
  publisher = {Springer International Publishing},
  year      = {2021},
  pages     = {163--194},
  doi       = {10.1007/978-3-030-78372-3_7}
}

@misc{engelmann2022zswap,
  title        = {Zswap: zk-SNARK Based Non-Interactive Multi-Asset Swaps},
  author       = {Engelmann, Felix and Kerber, Thomas and Kohlweiss, Markulf and Volkhov, Mikhail},
  year         = {2022},
  howpublished = {Cryptology ePrint Archive, Paper 2022/1002},
  url          = {https://eprint.iacr.org/2022/1002},
  note         = {Accessed 2026-12-03}
}
```

Count: 16 bibliographic entries. Of these, 15 are academic or whitepaper/paper entries with metadata confirmed from a fetched source. The TickMath entry is a code file with no year in its header, so its year is omitted.

Tang 1989 page numbers and the Trefethen book month are from Crossref. The Muller entry is Crossref's 1997 record and does not indicate which edition it is.

## 4. Unverified

- **Cody & Waite (1980), "Software Manual for the Elementary Functions":** the book was not found in Crossref. Only the SIAM Review review (Thacher, 1982, DOI 10.1137/1024023) was found. No BibTeX for the book was added.
- **Remez algorithm reference:** no separate Remez paper was verified. Use Trefethen for minimax theory.
- **fpminimax:** described as part of Sollya in the task; not verified separately.
- **Balancer LogExpMath canonical repo:** I used an npm mirror of an Aurora-maintained fork (`@aurora-balancer-labs/v2-solidity-utils@2.4.0`). The canonical file in balancer-labs/balancer-v2-monorepo was not fetched, and its precision claims may differ.
- **Balancer numeric error bounds:** no ULP or relative-error figure is stated in the source. Any such claim must be measured.
- **Balancer out-given-in equation number:** the closed form is the one from the task. I did not confirm the exact equation number printed in the whitepaper.
- **Curve get_D on master:** the Curve contract is taken from the master branch, not a pinned commit. The Newton loop was verified only in that version.
- **Curve whitepaper and Newton:** the Egorov paper does not state the Newton method; the Newton detail comes from the contract source, not the paper.
- **Lyra Black-Scholes functions:** exp, ln, sqrt, normal CDF, and the d1/d2 implementation come from a third-party article (ChainCatcher), not the contract. Lyra's Black-Scholes source (now Derive) was not located.
- **ZeroSwap:** the arXiv paper "ZeroSwap: Data-driven Optimal Market Making in DeFi" (arXiv 2310.09413) is a market-making paper, not a zero-knowledge private AMM. I did not verify its contents beyond the search summary. It should not be cited as a ZK DEX.
- **P2DEX zero-knowledge detail:** the Crossref record confirms the title (privacy-preserving DEX, ACNS 2021), but I did not confirm that it uses zero-knowledge proofs. Check the chapter before describing it as ZK.
- **Penumbra:** protocol docs at https://protocol.penumbra.zone/main/dex.html and https://protocol.penumbra.zone/main/dex/swap.html describe batch swaps, public burn and private mint, and a planned sealed-bid upgrade. The search summary said the docs are a work in progress; not fetched in full.
- **Axiom:** a Trail of Bits write-up (https://blog.trailofbits.com/2025/05/30/a-deep-dive-into-axioms-halo2-circuits/) reports that Axiom shut down its ZK coprocessor product and repurposed the library for OpenVM. Not fetched in full; no current official coprocessor docs were found.
- **Brevis:** the docs repo at https://github.com/brevis-network/zkCoprocessor-docs was seen only as a search result (a mirror URL, github.kxpsado.workers.dev, appeared in the results). Not fetched.
- **Angeris et al. 2021 arXiv (2103.14769) authors:** I confirmed Angeris, Evans, Chitra. The author list given in the task (Kao, Chiang, Noyes) is correct only for the Uniswap-markets paper.
- **PRBMath exp2 and Common.exp2:** the 192.64 routine in the common library was not read in full, so the exact algorithm is unverified.
- **ABDK sqrtu iteration:** the iteration body after the MSB estimate was not read.
- **Poh Say Keong (NUS) zk-privacy batch swap project:** found by search at https://pohsaykeong.github.io/zk-privacy-batch-swap/; not verified.
- **Govindarajan et al. (ICBC 2022, DOI 10.1109/icbc54727.2022.9805505) and Li et al. (ICCC 2022, DOI 10.1109/iccc55456.2022.9880750):** Crossref confirms both titles, but I did not verify that either uses ZK proofs.
- **Zswap (ePrint 2022/1002):** metadata confirmed from the ePrint page. The zk-SNARK claim comes from the title; the paper body was not read.
- **Curve code commit:** the StableSwap3Pool.vy file is from the master branch and may have changed since.
- **Tang 1989 page range and volume:** taken from Crossref; not checked against the PDF.
- **Sollya ICMS 2010 page range:** taken from Crossref (pp. 28–31); not checked against the PDF.
