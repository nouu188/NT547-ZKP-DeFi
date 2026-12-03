# Reproduction of Sridhar et al. (USENIX Security 2026) microbenchmarks with the authors' artifact

Paper: Sridhar, Srinivasan, Papadopoulos, Papamanthou, "Efficiently Provable Approximations for Non-Polynomial Functions", USENIX Security 2026.
Reported numbers: `/home/devmate/Documents/NT547/notes/research/sridhar-table2.md` (Table 2 and Table 3, transcribed).

## 1. Artifact

- Source: Zenodo concept record 20246456 (no login needed). The API call on the concept record redirects to the latest version, record 21706296, "SS-C4/non-linear-artifact: Final artifact", published 2026-07-30, license CC-BY-4.0, source tag `final-art` of `https://github.com/SS-C4/non-linear-artifact`.
- Downloaded: `https://zenodo.org/api/records/21706296/files/SS-C4/non-linear-artifact-final-art.zip/content` (1,001,417 bytes, sha256 `dfe90d3efc09dfd8bebfcc5fc551f8856f01e0a6830b17bbaf58e249a9aef4e3`).
- Extracted to `/home/devmate/Documents/NT547/code/artifact/src/`. The zip holds commit `03d8764`.
- Contents: `README.md`, `Nargo.toml`, `requirements.txt` (mpmath 1.3.0, sympy 1.14.0, toml 0.10.2), `scripts/` (generators `poly_gen.py`, `pade_gen.py`, `gl_gen.py`, `lookup_gen.py`, `pwl_gen.py`, `run_prover.py`, `run_all.py`, `find_optimal_params.py`, fixed-point gadgets), `src/` (Noir circuits).
- Review before running: I read `README.md`, `run_prover.py` (all), `run_all.py` (config and subprocess sections), and the generator write paths. Writes are confined to the artifact tree (`src/*/constants.nr`, `Prover.toml`, `src/main.nr`, `target/`). No network calls, no `rm`, no `sudo`. The only external commands are `nargo`, `bb` and `noir-profiler` found on PATH.
- The artifact's own `.DS_Store` was removed during extraction (macOS metadata).
- Artifact appendix (`https://www.usenix.org/system/files/usenixsecurity26-artifact-sridhar.pdf`) states: tested on Apple M3 Pro, 12 cores, 36 GB; Python 3.13; `sympy==1.14.0`, `toml==0.10.2`; Noir `nargo v1.0.0-beta.21`; Barretenberg `bb v5.0.0`. It also says some microbenchmark runs can fail when a random input lands near the quantization-range edge, and that such runs may be repeated.

## 2. Isolation and toolchain

Working root: `/home/devmate/Documents/NT547/code/artifact/` (new directory created for this task).

- Python: `code/artifact/.venv` created with the system `python3` (3.12.3; Python 3.13 is not installed, so the README's 3.13+ requirement was not met). Installed only `requirements.txt` via `.venv/bin/python -I -m pip install -r src/requirements.txt`. Artifact scripts were run as `python3 -I`, with `.venv/bin` first on PATH.
- nargo, bb: my own commands prepended `~/.nargo/bin` and `~/.bb` to PATH for that command only. `~/.nargo`, `~/.bb` and the PATH files were not modified. `noirup` and `bbup` were not run.
- Pinned binaries downloaded from GitHub releases into `code/artifact/tools/`:
  - `tools/nargo-1.0.0-beta.21/nargo` from `noir-lang/noir` release `v1.0.0-beta.21` (`nargo-x86_64-unknown-linux-gnu.tar.gz`). Reports `nargo version = 1.0.0-beta.21`.
  - `tools/bb-5.0.0/bb` from `AztecProtocol/aztec-packages` release `v5.0.0` (`barretenberg-amd64-linux.tar.gz`). Reports `5.0.0`.
- Installed (used for the main results): nargo `1.0.0` (noirc `1.0.0+275d3ab1`) at `~/.nargo/bin`, bb `6.0.0` at `~/.bb`.
- Machine: Intel i7-1360P, 16 threads, 30 GB RAM, Ubuntu 24.04 kernel 6.8. bb reported `num threads: 16`.
- Timing discipline: every generation-plus-prove config ran under `flock /tmp/claude-1002/s/893103802001/scratchpad/bench.lock`.

## 3. Commands

Scripts written by me (outside the artifact `src/` tree):
- `code/artifact/analysis/run_one.sh`: per config, runs the artifact's generator, then `python3 -I scripts/run_prover.py <method>` five times, then `run_prover.py <method> --execute-only --profile-gates` once for the gate count.
- `code/artifact/analysis/run_matrix.sh`: the 16-config matrix (below), each under flock.
- `code/artifact/analysis/err_bits.py`, `err_pass.sh`: honest-error measurement (see section 5).
- `code/artifact/analysis/summarize.py`, `summarize2.py`: medians.

Representative manual commands (what `run_one.sh` runs, with the same arguments):
```
cd code/artifact/src
export PATH=../.venv/bin:/home/devmate/.nargo/bin:/home/devmate/.bb:$PATH
python3 -I scripts/pade_gen.py sigmoid 100 3 16
python3 -I scripts/run_prover.py pade
python3 -I scripts/run_prover.py pade --execute-only --profile-gates
```

Configs: the artifact's own `run_all.py` "Optimal" presets for `sigmoid` and `inv_exp` (`inv_exp` = 1/e^x = e^{-x}, the paper's e^{-x} row), scales 16 and 32 bits, 100 inputs, five reps each:

| Method | 16-bit | 32-bit |
|---|---|---|
| Padé (`pade_gen.py`, m = n) | degree 3 | degree 5 |
| Gauss–Legendre (`gl_gen.py`) | 4 points | 8 points |
| Taylor (`poly_gen.py`) | degree 5 | degree 13 |
| Lookup (`lookup_gen.py`, log_base 8) | base 2^8 | base 2^8 |

Pinned-version attempt (sigmoid only, 4 methods × 2 scales × 5 reps, nargo beta.21 + bb 5.0.0): see section 6.

## 4. What ran and results (bb 6.0.0, nargo 1.0.0, i7-1360P)

Full raw data: `code/artifact/results/bench.csv` (80 timed proves; the honest-error column in that file is wrong, see section 5), `code/artifact/results/logs/` (every run's full log). Medians: `code/artifact/results/summary.csv`.

"Prove per call" = median total prover time for the 100-call circuit / 100, which is the paper's "amortised" definition. Total prover time is the `Prover Time` value printed by `run_prover.py`, which parses bb's `Total:` line.

| Function | Method | Bits | Reported prove ms/call (paper, M3 Pro) | Reproduced prove ms/call (median, 5 reps) | Range over 5 reps (total ms) | Reproduced verify ms (median) | Circuit size (gates, noir-profiler) |
|---|---|---|---|---|---|---|---|
| σ(x) | Padé | 16 | 0.98 | 0.82 | 74.3–94.1 | 2.39 | 4118 |
| σ(x) | Padé | 32 | 1.03 | 0.97 | 86.9–106.1 | 3.97 | 5017 |
| σ(x) | GL | 16 | 1.09 | 0.94 | 85.2–129.1 | 2.44 | 5266 |
| σ(x) | GL | 32 | 1.26 | 1.06 | 100.6–122.5 | 2.69 | 7834 |
| σ(x) | Taylor | 16 | 1.00 | 0.88 | 86.4–93.3 | 3.70 | 4536 |
| σ(x) | Taylor | 32 | 1.21 | 1.04 | 96.1–113.2 | 4.32 | 7514 |
| σ(x) | Lookup | 16 | 1.05 | 0.94 | 87.2–96.5 | 4.24 | 5289 |
| σ(x) | Lookup | 32 | 1.48 | 1.07 | 98.9–117.2 | 3.11 | 7475 |
| e^{-x} | Padé | 16 | 0.98 | 0.85 | 80.9–95.3 | 4.37 | 4218 |
| e^{-x} | Padé | 32 | 1.03 | 0.92 | 88.4–96.9 | 2.95 | 5117 |
| e^{-x} | GL | 16 | 1.09 | 0.97 | 92.2–103.6 | 5.27 | 5666 |
| e^{-x} | GL | 32 | 1.53 | 1.26 | 120.2–129.8 | 3.32 | 8634 |
| e^{-x} | Taylor | 16 | 1.00 | 0.91 | 84.6–96.0 | 2.37 | 4636 |
| e^{-x} | Taylor | 32 | 1.20 | 1.08 | 107.8–130.8 | 4.28 | 7714 |
| e^{-x} | Lookup | 16 | 1.04 | 0.86 | 80.4–97.5 | 2.67 | 5039 |
| e^{-x} | Lookup | 32 | 1.46 | 1.00 | 94.8–101.1 | 2.49 | 7200 |

Note on the paper's e^{-x} vs the artifact's `inv_exp`: 1/e^x = e^{-x}, so `inv_exp` is taken as the paper's e^{-x} row. The paper does not say which artifact function it used.

Other measured values (medians across the 16 configs):
- Proof size: 7616 bytes (7.44 KiB) for every config except e^{-x} GL 32-bit, which is 8000 bytes (7.81 KiB). Paper: "7.6–10.7 KiB". Our 7616 B is 7.44 KiB, so the paper probably uses a different unit or size definition.
- Verifier time: 2.4–5.3 ms median across configs. Paper: 3–5 ms. Consistent.
- Proving key time (bb "Proving key computed"): 7–13 ms. Not reported in the paper.
- All 80 timed runs passed bb's verifier (`bb verify completed successfully` in every log).

Reading the table: our per-call numbers are 5–25% lower than the paper's at the same settings, for every method. The rank order at 16-bit is about the same for σ(x) and e^{-x} (Padé lowest, then Taylor, then the others). The paper's claimed 32-bit gap, where lookups are much slower (1.48 vs Padé 1.03), does not reproduce: our lookup at 32-bit is 1.00–1.07 ms, close to Padé. The paper's "Padé up to 1.7× faster than Taylor at 16/32-bit" (its Section 5.1) is about 1.07× under the artifact's own parameter choices (Taylor degree 5 vs 13). The artifact's Taylor and Padé degrees are its own presets, not the paper's (the paper does not state them), so this comparison is not directly the paper's.

## 5. Error bits: not reproduced

- The paper's error column is the adversarial slack, the number of low-order bits a cheating prover can change undetected. The artifact has no script that outputs that number. `find_optimal_params.py` and `run_all.py` only search for parameters that make the circuit prove, not for an error metric.
- The circuits do contain bit-size assertions (for example `assert_max_bit_size::<LOG_SCALE + k>` in `src/pade_approx/mod.nr`, `src/poly_approx/mod.nr`). The constant `k` is the closest analogue of the slack, but I did not verify a mapping from those constants to Table 2's bits, so I did not report them as a reproduced error.
- What I did measure (honest witness, the approximation error to the exact f(x) in fixed-point LSBs, max over 100 inputs, via `analysis/err_bits.py`): 0.54–0.88 LSB for every config (`code/artifact/results/err_summary.csv`). That is at quantization level. It is a different quantity from the paper's column and should not be compared with Table 2's error bits.
- The `honest_err` column in `bench.csv` is wrong (a key-name bug and a `KeyError` for GL/lookup witnesses). Use `err_summary.csv` instead. Those values come from a fresh regeneration of each config, because the generators draw inputs from an unseeded `mpmath.rand()`.

## 6. Failures and deviations

1. **Pinned versions (nargo beta.21 + bb 5.0.0) fail.** Command: `flock .../bench.lock analysis/run_one.sh sigmoid <method> <16|32> ...` with `NARGO_DIR=.../tools/nargo-1.0.0-beta.21 BB_DIR=.../tools/bb-5.0.0`. Every `bb prove` failed (40 of 40 runs; sigmoid, 4 methods, 16 and 32 bit, 5 reps). Output:
   ```
   bb command: prove
   Scheme is: ultra_honk, num threads: 16
   error converting into field Circuit::opcodes
   ```
   The failure is in `bb prove`, so the proof is never written. `run_prover.py` then ran `bb verify` on a stale proof, which reported `verified: 0`, and the timing fields were left empty. The proof-size values in `bench_pinned_beta21_bb5.csv` are from the stale file and are not valid. Logs: `code/artifact/results/logs_pinned/`. The pinned results are therefore not reported.
   - Fix attempt not completed: I tried to run nargo 1.0.0 (installed) with bb 5.0.0 to isolate which binary is at fault. The auto-mode permission classifier denied that command, so I did not retry it and did not try other ways around the denial. nargo beta.21 with bb 6.0.0 was not tried. The Noir/bb pairing is therefore unresolved. The appendix's stated pairing (beta.21 + bb 5.0.0) does not work on this machine's downloads.
2. **Intermittent generator failure.** The first matrix run had no rows for sigmoid, lookup, 16-bit. `lookup_gen.py sigmoid 100 8 16` raised:
   ```
   File ".../scripts/lookup_gen.py", line 231, in <module>
       lookup_outputs = [tables[i][coeffs[i]] for i in range(len(coeffs))]
   IndexError: list index out of range
   ```
   Rerunning the same config (under the lock) succeeded, and 0 of 100 standalone generations failed. Cause: the inputs come from an unseeded `mpmath.rand()`, so a rare input lands on the table edge. This matches the appendix's warning. The rerun's rows are in `bench.csv`. Original failure log: overwritten by the rerun (the traceback is quoted above).
3. **Witnesses are not reproducible bit-for-bit.** All generators call `mpmath.rand()` without a seed. Timings are for one random witness per config; the proof size is the same for all configs, but input values differ between runs.
4. **Python version.** README and appendix require Python 3.13. Only 3.12.3 is installed; the pinned packages work on it. Not tested on 3.13.
5. **Zenodo version.** The paper and appendix cite record 20246456. The API for that record redirects to version 21706296 (latest). I used the latest version. The earlier version may differ.
6. **Stale `Prover.toml` content.** `gl_gen.py` and `pwl_gen.py` open `Prover.toml` with `r+`, so a write does not truncate. `Prover.toml` after a GL run still held other experiments' tables until regenerated. It did not affect results, since each run regenerated the file it needed, but it is a latent bug.
7. **Parameters.** The artifact's presets (from its own `run_all.py`) were used, not the paper's, which the paper does not state. Taylor degree, Padé m = n, GL node count and lookup base in the paper's Table 2 may differ.
8. **Gate count.** `noir-profiler` "Circuit size" (for example Padé σ 16-bit: 4118 gates, opcode count 1000) is the gate count reported here. The paper does not give gate counts for Table 2.

## 7. Files

- Paper values: `/home/devmate/Documents/NT547/notes/research/sridhar-table2.md`
- This note: `/home/devmate/Documents/NT547/notes/reproduction-artifact.md`
- Artifact: `/home/devmate/Documents/NT547/code/artifact/` (`src/`, `tools/`, `.venv/`, `analysis/`, `results/`)
- Raw timings: `/home/devmate/Documents/NT547/code/artifact/results/bench.csv`
- Medians: `/home/devmate/Documents/NT547/code/artifact/results/summary.csv`
- Honest error: `/home/devmate/Documents/NT547/code/artifact/results/err_summary.csv`
- Pinned-version attempt (invalid): `/home/devmate/Documents/NT547/code/artifact/results/bench_pinned_beta21_bb5.csv`, `results/logs_pinned/`
