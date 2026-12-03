# NT547 zero-knowledge toolchain

Machine and environment were set up on 2026-12-03. Everything is free and installed user-local (no sudo).

## 1. Hardware

| Item | Value |
|---|---|
| CPU | 13th Gen Intel(R) Core(TM) i7-1360P (16 logical CPUs, 2 threads per core, max 5.0 GHz) |
| RAM | 30 GiB total (about 20 GiB available during the work) |
| OS | Ubuntu, Linux 6.8.0-151-generic, x86_64 |
| Disk | 468 GB root filesystem, 98 GB free at setup time |

Check with: `nproc`, `lscpu | grep 'Model name'`, `free -h`.

## 2. Installed versions

| Tool | Version | Location | Install source |
|---|---|---|---|
| circom | 2.2.3 (`circom compiler 2.2.3`) | `~/.local/bin/circom` | GitHub release `iden3/circom` v2.2.3, asset `circom-linux-amd64` |
| snarkjs | 0.7.6 | `~/.nvm/versions/node/v24.16.0/bin/snarkjs` | `npm install -g snarkjs` (npm registry) |
| circomlib | 2.0.5 | `code/circom/node_modules` | `npm install circomlib` in `code/circom` |
| nargo (Noir) | 1.0.0 (noirc 1.0.0+275d3ab) | `~/.nargo/bin/nargo` | `noirup` (stable), via `https://raw.githubusercontent.com/noir-lang/noirup/refs/heads/main/install` |
| bb (Barretenberg) | 6.0.0 | `~/.bb/bb` | `bbup` (matched to nargo 1.0.0 automatically), via `https://raw.githubusercontent.com/AztecProtocol/aztec-packages/refs/heads/next/barretenberg/bbup/install`. bbup installed `@aztec-foundation/bb-linux-x64@6.0.0` from npm. |
| Node.js | v24.16.0 (npm 11.13.0) | nvm | pre-installed |
| Python | 3.12.3 | `/usr/bin/python3` | pre-installed |
| Python venv | `code/.venv` | | `python3 -m venv code/.venv` |
| numpy | 2.5.5 | venv | PyPI |
| scipy | 1.18.1 | venv | PyPI |
| mpmath | 1.4.1 | venv | PyPI |
| matplotlib | 3.11.2 | venv | PyPI |
| pandas | 3.1.2 | venv | PyPI |

PATH: `~/.local/bin` is already on PATH in the login shell. `~/.nargo/bin` and `~/.bb` are added to `~/.bashrc` by the installers. Agent or non-login shells may not have them, so use the explicit PATH line below:

```bash
export PATH="$HOME/.local/bin:$HOME/.nargo/bin:$HOME/.bb:$PATH"
```

## 3. Powers of tau (ptau)

**Preferred file (not obtained).** `powersOfTau28_hez_final_20.ptau` (about 1.2 GB) and `powersOfTau28_hez_final_18.ptau` (about 300 MB) from `https://storage.googleapis.com/zkevm/ptau/` both return HTTP 403 `AccessDenied` (anonymous `storage.objects.get` denied). The alternate `https://hermez.s3-eu-west-1.amazonaws.com/powersOfTau28_hez_final_18.ptau` and the PSE bucket `https://pse-trusted-setup-ppot.s3.eu-central-1.amazonaws.com/` also returned 403. The Hermez/Polygon public ptau is no longer downloadable from these hosts.

**Fallback used (local, single contributor).** Generated locally with snarkjs by `code/circom/ptau/make_ptau.sh`:

```bash
cd /home/devmate/Documents/NT547/code/circom/ptau
export NODE_OPTIONS=--max-old-space-size=16384
snarkjs powersoftau new bn128 16 pot16_0000.ptau -v
snarkjs powersoftau contribute pot16_0000.ptau pot16_0001.ptau --name="NT547 local contribution 1" -e="$(head -c 64 /dev/urandom | base64)"
snarkjs powersoftau verify pot16_0001.ptau
snarkjs powersoftau prepare phase2 pot16_0001.ptau pot16_final.ptau -v
snarkjs powersoftau verify pot16_final.ptau
```

- File used: `code/circom/ptau/pot16_final.ptau`
- Size: 75,498,940 bytes (72 MiB)
- SHA-256: `fef4ad880d8d9453fd7255cc36bed5dc44cde6a5ee72c1a5e9056aae4f3d883d`
- Curve: bn128 (BN254), 2^16 powers. Supports circuits with up to 2^16 constraints (more than enough for smoke tests; too small for real circuits such as a Merkle-tree or range-proof circuit). `snarkjs powersoftau verify` prints `Powers of Tau Ok!`.
- Security: this is a single-contributor setup for local testing only. Production use needs a multi-party ceremony or a published ptau from a public ceremony.

**2^18 attempt (failed, documented).** `powersoftau new bn128 18` and `contribute` succeeded (about 2 minutes). `prepare phase2` for 2^18 was killed silently three times (no error in the log, the node process disappeared at roughly 21:53, 22:10 and 22:50, with and without `NODE_OPTIONS=--max-old-space-size=16384`), and each run took 20 to 40 minutes. The cause was not confirmed. A concurrent `snarkjs powersoftau prepare phase2 pot17_...` job from another process was also running on this machine, which may explain the memory pressure. The 2^16 fallback was used instead.

Public ptau for larger circuits: the Perpetual Powers of Tau (PSE) and Hermez ceremonies are the usual sources. Their hosts were not reachable from this machine when this document was written, so they must be downloaded again when needed.

## 4. Smoke tests

### 4a. Circom + snarkjs (Groth16 and PLONK)

Circuit `code/circom/smoke/mult.circom`:

```circom
pragma circom 2.0.0;

template Multiplier() {
    signal input a;
    signal input b;
    signal output c;
    c <== a * b;
}

component main = Multiplier();
```

All commands are run from `code/circom/smoke` and use `../ptau/pot16_final.ptau`. The `-l ../node_modules` flag is optional for this circuit but is shown because the circuit set will use circomlib.

```bash
export PATH="$HOME/.local/bin:$PATH"
cd /home/devmate/Documents/NT547/code/circom/smoke
PT=../ptau/pot16_final.ptau

# compile
circom mult.circom --r1cs --wasm --sym -l ../node_modules
snarkjs r1cs info mult.r1cs

# witness for a=3, b=11 (input.json = {"a":"3","b":"11"})
node mult_js/generate_witness.js mult_js/mult.wasm input.json witness.wtns
snarkjs wtns check mult.r1cs witness.wtns      # WITNESS IS CORRECT
snarkjs wtns export json witness.wtns witness.json   # ["1","33","3","11"]

# Groth16
snarkjs groth16 setup mult.r1cs $PT mult_0000.zkey
snarkjs zkey contribute mult_0000.zkey mult_final.zkey --name="NT547 contrib 1" -e="nt547-groth16-contrib"
snarkjs zkey verify mult.r1cs $PT mult_final.zkey            # ZKey Ok!
snarkjs zkey export verificationkey mult_final.zkey verification_key.json
snarkjs groth16 prove mult_final.zkey witness.wtns proof.json public.json
snarkjs groth16 verify verification_key.json public.json proof.json   # OK!

# PLONK (universal setup, no per-circuit contribution)
snarkjs plonk setup mult.r1cs $PT plonk_final.zkey
snarkjs zkey export verificationkey plonk_final.zkey plonk_vkey.json
snarkjs plonk prove plonk_final.zkey witness.wtns plonk_proof.json plonk_public.json
snarkjs plonk verify plonk_vkey.json plonk_public.json plonk_proof.json   # OK!
```

Results: `snarkjs r1cs info mult.r1cs` reported `# of Constraints: 1`, `# of Wires: 4`, `# of Private Inputs: 2`, `# of Public Inputs: 0`, `# of Outputs: 1`. Public output `c = 33`. Groth16 and PLONK both printed `OK!`. `circom` uses `circom compiler 2.2.3`.

Note: circom 2.x marks outputs as public by default; `c` is the public output. Inputs `a` and `b` are private.

Measurement commands:
- R1CS constraints: `snarkjs r1cs info <circuit>.r1cs` (look for `# of Constraints`), or `snarkjs r1cs print`.
- PLONK: the PLONK circuit is the same R1CS file, so `snarkjs r1cs info` gives the same constraint count; the PLONK setup (`plonk_final.zkey`) is sized by the number of constraints and the ptau size.

### 4b. Noir + Barretenberg (UltraHonk)

Project `code/noir/smoke/hello` (created with `nargo new hello`, default `src/main.nr`):

```noir
fn main(x: u64, y: pub u64) {
    assert(x != y);
}
```

`Prover.toml`: `x = "1"` and `y = "2"`.

```bash
export PATH="$HOME/.nargo/bin:$HOME/.bb:$PATH"
cd /home/devmate/Documents/NT547/code/noir/smoke/hello

nargo new hello          # only once, already done
nargo execute            # "[hello] Circuit witness successfully solved", writes target/hello.gz and target/hello.json
nargo info               # ACIR and Brillig opcode counts
bb gates -b target/hello.json
bb write_vk -b target/hello.json -o target/vk
bb prove -b target/hello.json -w target/hello.gz -k target/vk/vk -o target/proof
bb verify -k target/vk/vk -p target/proof/proof -i target/proof/public_inputs    # exit code 0
```

Results:
- `nargo --version`: `nargo version = 1.0.0`
- `nargo info` (stdout table):

```
+---------+------------------+--------------+-----------------+
| Package | Function         | ACIR Opcodes | Brillig Opcodes |
+=========+==================+==============+=================+
| hello   | main             | 4            | 9               |
+---------+------------------+--------------+-----------------+
| hello   | directive_invert | N/A          | 9               |
+---------+------------------+--------------+-----------------+
```

- `bb gates -b target/hello.json` (stdout, JSON):

```
Scheme is: ultra_honk, num threads: 16 (mem: 5.75 MiB)
{"functions": [
  {
        "acir_opcodes": 4,
        "circuit_size": 2809
  }
]}
```

`circuit_size` is the UltraHonk gate count that bb 6.0.0 reports for the circuit (use this number as the UltraHonk gate count; its exact internal padding rule was not checked). `acir_opcodes` is the ACIR opcode count and matches `nargo info`.

- `bb prove` output: `Proof verified successfully`, then `Proof saved to "target/proof/proof"` and `Public inputs saved to "target/proof/public_inputs"` (the proof is 14,656 bytes).
- `bb verify`: `Proof verified successfully`, exit code 0.

The bb 6.0.0 CLI uses `-t/--verifier_target` (default works locally; `noir-recursive`, `evm` and `*-no-zk` variants exist). `bb --help-extended` lists the advanced options.

## 5. Measurement summary

| Metric | Groth16 / PLONK (circom) | UltraHonk (Noir + bb) |
|---|---|---|
| Circuit size (smoke) | 1 R1CS constraint (`snarkjs r1cs info`) | 4 ACIR opcodes, circuit_size 2809 (`bb gates`) |
| Setup | `snarkjs groth16 setup`, `zkey contribute`, `zkey export verificationkey` | `bb write_vk` (no ceremony) |
| Prove | `snarkjs groth16 prove` / `snarkjs plonk prove` | `bb prove -b ... -w ... -k ... -o ...` |
| Verify | `snarkjs groth16 verify` / `snarkjs plonk verify` | `bb verify -k ... -p ... -i ...` |
| Proof size (smoke) | Groth16 `proof.json` (JSON); PLONK `plonk_proof.json` 2,248 bytes | 14,656 bytes (binary) |

Constraint count for a real circuit: `snarkjs r1cs info circuit.r1cs`. Gate count for a Noir circuit: `bb gates -b target/<name>.json`. Compare the numbers only within the same backend (R1CS constraints are not the same as UltraHonk gates).

## 6. Failures and workarounds

| Step | Failure | Workaround |
|---|---|---|
| ptau 2^20 and 2^18 from `storage.googleapis.com/zkevm/ptau/` | HTTP 403 `AccessDenied` for anonymous GET | Local 2^16 ptau (section 3) |
| bbup run without nargo on PATH | `Could not get noir version from nargo --version` | Run `bbup` with `~/.nargo/bin` on PATH (it then resolved noir 1.0.0 and installed bb 6.0.0) |
| 2^18 `snarkjs powersoftau prepare phase2` | Process killed silently at multiple stages (no error text) | Use 2^16 fallback |

## 7. Files

- `code/circom/smoke/mult.circom`, `mult.r1cs`, `mult.sym`, `mult_js/mult.wasm`, `witness.wtns`, `proof.json`, `public.json`, `plonk_proof.json`
- `code/circom/ptau/pot16_final.ptau` and `code/circom/ptau/make_ptau.sh`
- `code/noir/smoke/hello` (Noir project; `target/` has `hello.json`, `hello.gz`, `vk/vk`, `proof/proof`, `proof/public_inputs`)
- `code/.venv` (Python venv)
