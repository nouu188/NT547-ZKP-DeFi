# START HERE (updated 2026-12-04)

Framed by the tutor's rubric: **read a CORE-ranked paper → reproduce part of it → measure → improve/extend.**
All numbers come from real runs (`code/results/*.csv`, `code/artifact/results/`); none are invented.

## 1. Deliverables
| What | File | Size |
|---|---|---|
| **Presentation** (progress report, exactly 10 slides) | `slides/slides.pdf` | 10 pages |
| Same slides with speaker notes (what to say, ~9-10 min) | `slides/slides-notes.pdf` | 10 pages |
| **Report** (the written deliverable) | `report/main.pdf` | 57 pages |
| **Study guide** — learn everything from zero (~2 h), incl. Q&A drill, Vietnamese summary box, 1-page cheat sheet | `guide/study-guide.pdf` | 20 pages |
| **Study guide in Vietnamese** (same content, technical terms kept in English, English sentences to say in the talk) | `guide/study-guide-vi.pdf` | 24 pages |
| (Not needed any more) paper, detailed deck | `paper/`, `slides/slides-detailed.pdf` | kept, not maintained |

**Your 2-hour path:** study guide (sections 0-4 first, then "Our improvements" and "The 10 slides, one by one") →
`slides/slides-notes.pdf` → cheat sheet (guide p. 19) → ask me to quiz you.

## 2. The project along the rubric
1. **READ** — Sridhar et al., "Efficiently Provable Approximations for Non-Polynomial Functions", USENIX Security 2026
   (CORE A* — please double-check on portal.core.edu.au). Idea: Gauss-Legendre "area" check and Padé fractions, on Noir only.
2. **REPRODUCE** (report Ch. 4)
   - Ran the **authors' own artifact**: prover times reproduce (all 16 cells 6-32% faster on our laptop; 32-bit lookup
     slow-down does not reproduce). Their exact old tool versions failed; their error-bit script is not released.
   - **Rebuilt their setting ourselves** (E6): GL "~4 bits" holds for e^{-x} when nodes grow with precision (3.5 bits at
     8 nodes, 32-bit); Padé/Taylor error bits only partly comparable.
3. **MEASURE** — 6 experiments (E1-E6), 34/34 circuits cross-checked bit-exactly on two proof systems.
4. **IMPROVE / EXTEND** (report Ch. 5 and 7)
   - Pick the method per proof system: Groth16 1.8-2.9x fewer constraints than Padé/GL; UltraHonk (the paper's own system)
     13-31% fewer gates than Padé in 3 of 4 cases and 1.8-3.2x fewer than GL; best setting differs in 10 of 12 cases.
   - Fix DeFi formulas: Balancer error 2.2e-12 (direct) / 7.3e-15 (on-chain code) → 2.2e-18; safe rounding: 0 overpayments
     in 2000 trades; Uniswap's on-chain maths overflows the proof field → redesigned (41% fewer constraints, 57% more gates).
   - Extensions: second proof system (Groth16), sqrt and ln, Black-Scholes (1.6e-13 of spot vs 1-2% for shortcuts).
   - Critical finding: GL's guaranteed error (4.5-7.6 bits) is weaker than its honest error (0 bits).

## 3. Applied decisions
- [x] University of Information Technology, VNU-HCM; authors Duong Phuoc Thinh (23521497), Cao Trinh Thinh (23521493);
      supervisor Tran Tuan Dung.
- [x] No paper needed — report is the written deliverable; presentation = exactly 10 slides.
- [x] Explicit, professional AI-use statement (report Appendix C).
- [ ] Still open: talk deadline (slide 9 says "to be confirmed").

## 4. Where things are (for the brainstorm)
- `notes/findings.md` — all key numbers + interpretation (single source of truth; sections F1-F9 + rubric map)
- `notes/reproduction-artifact.md` — how we ran the authors' code; `notes/research/sridhar-table2.md` — their Table 2
- `notes/review-simulated.md`, `notes/number-audit.md` — review and number checks
- `code/` — prototype (Python IR → Circom + Noir), benchmarks; `code/artifact/` — the authors' artifact and our run scripts
- `notes/ai-use-log.md` — AI-use log

## 5. Honest caveats
One laptop; small circuits (fixed costs dominate timings — we compare constraint/gate counts); error bounds measured on
grids, not proven (except sqrt hint-and-verify); local single-contributor trusted setup (benchmark only); the paper's
error-bit metric could not be reproduced exactly because its script is not public.
