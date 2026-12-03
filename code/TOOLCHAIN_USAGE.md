# Toolchain usage (exact commands run by code/zkapprox/backend.py)

Environment: `export PATH=$HOME/.local/bin:$HOME/.nargo/bin:$HOME/.bb:$PATH`
(backend.py prepends these directories itself). Versions: circom 2.2.3, snarkjs 0.7.6,
nargo / noirc 1.0.0, bb 6.0.0 (UltraHonk default scheme).

Paths used by backend.py (all relative to `code/`):

- circomlib: `circom/node_modules` (passed with `-l`)
- Groth16 powers of tau: `build/ptau/pot14_final.ptau`. The shared
  `circom/ptau/pot18_final.ptau` was being rewritten by another process during the benchmark
  (`snarkjs powersoftau prepare phase2 ... pot18_final.ptau`), so it was not used. The private file
  was made with `snarkjs powersoftau new bn128 14`, one `contribute` (fixed local entropy string)
  and `prepare phase2`. It is a benchmark-only ceremony (single contributor). Every circuit
  in the study has fewer than 2^14 constraints.
- Working directories: `build/crosscheck/<circuit>/circom` and `build/crosscheck/<circuit>/noir`
  (soundness: `build/crosscheck/soundness/<circuit>/{control,tampered}`).

## Circom / Groth16 (circom/ and snarkjs)

Run inside the circuit's `circom/` directory.

| step | command | timed |
|---|---|---|
| compile | `circom main.circom --r1cs --wasm --sym -l <code>/circom/node_modules` | wall (compile_s) |
| constraints | `snarkjs r1cs info main.r1cs` (parses `# of Constraints`) | no |
| witness | `node main_js/generate_witness.js main_js/main.wasm input.json witness.wtns` | yes (reps) |
| witness -> JSON | `snarkjs wtns export json witness.wtns witness.json` | no |
| R1CS check | `snarkjs wtns check main.r1cs witness.wtns` | no |
| setup | `snarkjs groth16 setup main.r1cs <code>/build/ptau/pot14_final.ptau g16_0000.zkey` | yes |
| vk | `snarkjs zkey export verificationkey g16_0000.zkey vk.json` | no |
| prove | `snarkjs groth16 prove g16_0000.zkey witness.wtns proof.json public.json` | yes (reps) |
| verify | `snarkjs groth16 verify vk.json public.json proof.json` (expects "OK!") | yes (reps) |

`input.json` maps each Circom input `in_<name>` to a decimal string mod p.
Outputs are read from `witness.json`: signals `1..k` in declaration order, decoded as signed
integers (values above p/2 are negative). Proof size is the byte size of `proof.json`.

## Noir / UltraHonk (nargo and bb)

Run inside the circuit's `noir/` directory (`Nargo.toml`, `src/main.nr`, `Prover.toml`).

| step | command | timed |
|---|---|---|
| compile | `nargo compile --force` -> `target/circuit.json` | wall (nargo_compile_s) |
| ACIR opcodes | `nargo info --json` (main function's `opcodes`) | no |
| gates | `bb gates -b target/circuit.json` (JSON, `circuit_size`) | no |
| execute | `nargo execute` after writing `Prover.toml`; outputs parsed from the line `Circuit output: [...]`, witness -> `target/circuit.gz` | yes (reps) |
| vk | `bb write_vk -b target/circuit.json -o vk_dir` | yes |
| prove | `bb prove -b target/circuit.json -w target/circuit.gz -k vk_dir/vk -o proof_dir` | yes (reps) |
| verify | `bb verify -k vk_dir/vk -p proof_dir/proof -i proof_dir/public_inputs` (non-zero exit = rejected) | yes (reps) |

`nargo compile --force` is only used at build time. The per-input `nargo execute` runs use the
compiled artifact (no `--force`).

## Crosscheck driver

`code/.venv/bin/python code/bench/crosscheck.py` (options `--only SUBSTR`, `--no-proofs`,
`--no-soundness`). Writes `code/results/crosscheck.csv` and `code/results/crosscheck_summary.txt`.

Soundness spot check: `emit_circom(circuit, tamper_hint=k)` adds +1 to the witness value of the
k-th hint node (0-based). The circuit is then witnessed with the same `generate_witness.js` and
`snarkjs wtns check`; the witness must be rejected.
