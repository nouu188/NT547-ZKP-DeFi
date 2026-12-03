"""Backend drivers: compile, witness, prove and verify the emitted circuits.

Circom / Groth16 (all commands run inside the circuit's work dir, exact commands in
code/TOOLCHAIN_USAGE.md):
    circom main.circom --r1cs --wasm --sym -l <circomlib node_modules>
    snarkjs r1cs info main.r1cs                                  (constraint count)
    node main_js/generate_witness.js main_js/main.wasm input.json witness.wtns
    snarkjs wtns export json witness.wtns witness.json            (outputs = signals 1..k)
    snarkjs wtns check main.r1cs witness.wtns                     (R1CS satisfaction)
    snarkjs groth16 setup main.r1cs <ptau> g16_0000.zkey
    snarkjs zkey export verificationkey g16_0000.zkey vk.json
    snarkjs groth16 prove g16_0000.zkey witness.wtns proof.json public.json
    snarkjs groth16 verify vk.json public.json proof.json

Noir / UltraHonk (Noir 1.0.0, bb 6.0.0):
    nargo compile                                                 (target/circuit.json)
    nargo info --json                                             (ACIR opcodes)
    nargo execute                                                 (Prover.toml -> target/circuit.gz, prints outputs)
    bb gates -b target/circuit.json                               (gate count)
    bb write_vk -b target/circuit.json -o vk_dir
    bb prove -b target/circuit.json -w target/circuit.gz -k vk_dir/vk -o proof_dir
    bb verify -k vk_dir/vk -p proof_dir/proof -i proof_dir/public_inputs

Timing functions take `reps` and return the list of wall-clock samples in seconds.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path

from .emit_circom import P, circom_input_name, circom_output_name, emit_circom, fe
from .emit_noir import emit_noir, noir_input_names
from .ir import Circuit

ROOT = Path(__file__).resolve().parents[1]           # code/
CIRCOMLIB = ROOT / "circom" / "node_modules"
# Powers of tau for Groth16. The shared circom/ptau/pot18_final.ptau was still being rewritten by
# another process during the benchmark run, so the crosscheck uses a private 2^14 ceremony
# (build/ptau/pot14_final.ptau, enough for every circuit here: all < 2^14 constraints).
PTAU = ROOT / "build" / "ptau" / "pot14_final.ptau"
TOOL_DIRS = [
    str(Path.home() / ".local" / "bin"),
    str(Path.home() / ".nargo" / "bin"),
    str(Path.home() / ".bb"),
]


def _env() -> dict:
    env = dict(os.environ)
    env["PATH"] = os.pathsep.join(TOOL_DIRS + [env.get("PATH", "")])
    return env


class ToolError(RuntimeError):
    pass


def _run(cmd: list[str], cwd: Path, timeout: int = 3600) -> subprocess.CompletedProcess:
    r = subprocess.run(cmd, cwd=str(cwd), env=_env(), capture_output=True, text=True, timeout=timeout)
    if r.returncode != 0:
        raise ToolError(f"command failed ({r.returncode}): {' '.join(cmd)}\n{r.stdout[-2000:]}\n{r.stderr[-2000:]}")
    return r


def _timed(cmd: list[str], cwd: Path, timeout: int = 3600) -> tuple[subprocess.CompletedProcess, float]:
    t0 = time.perf_counter()
    r = _run(cmd, cwd, timeout)
    return r, time.perf_counter() - t0


def to_signed(v: int) -> int:
    v %= P
    return v - P if v > P // 2 else v


def _ensure_dir(d: Path) -> Path:
    d.mkdir(parents=True, exist_ok=True)
    return d


# =============================================================================================
# Circom / Groth16
# =============================================================================================

@dataclass
class CircomBuild:
    dir: Path
    constraints: int
    wires: int
    compile_s: float
    output_names: list[str]
    ir_outputs: list[str]
    input_names: dict[str, str]
    main_js: Path = field(init=False)
    r1cs: Path = field(init=False)

    def __post_init__(self):
        self.main_js = self.dir / "main_js"
        self.r1cs = self.dir / "main.r1cs"


def circom_build(circuit: Circuit, workdir: Path, tamper_hint: int | None = None) -> CircomBuild:
    """Write main.circom, compile to R1CS + WASM, and read the constraint count."""
    d = _ensure_dir(Path(workdir))
    (d / "main.circom").write_text(emit_circom(circuit, tamper_hint=tamper_hint))
    t0 = time.perf_counter()
    _run(["circom", "main.circom", "--r1cs", "--wasm", "--sym", "-l", str(CIRCOMLIB)], d)
    compile_s = time.perf_counter() - t0
    info = _run(["snarkjs", "r1cs", "info", "main.r1cs"], d).stdout
    info = re.sub(r"\x1b\[[0-9;]*m", "", info)
    m = re.search(r"# of Constraints:\s*(\d+)", info) or re.search(r"Constraints:\s*(\d+)", info)
    wires = re.search(r"# of Wires:\s*(\d+)", info) or re.search(r"Wires:\s*(\d+)", info)
    if not m:
        raise ToolError("could not parse constraint count:\n" + info)
    return CircomBuild(
        dir=d,
        constraints=int(m.group(1)),
        wires=int(wires.group(1)) if wires else -1,
        compile_s=compile_s,
        output_names=[circom_output_name(k) for k in circuit.outputs],
        ir_outputs=list(circuit.outputs),
        input_names={k: circom_input_name(k) for k in circuit.inputs},
    )


def circom_witness(build: CircomBuild, inputs: dict[str, int], check: bool = True,
                   reps: int = 1) -> tuple[dict[str, int], list[float]]:
    """Compute the witness for Python-integer inputs.

    Returns (outputs as signed Python ints keyed by IR output name, witness-gen timings).
    With check=True the witness is verified against the R1CS by `snarkjs wtns check`
    (this is a separate step and is not included in the timings)."""
    d = build.dir
    inp = {build.input_names[k]: fe(v) for k, v in inputs.items()}
    (d / "input.json").write_text(json.dumps(inp))
    times = []
    for _ in range(reps):
        _, dt = _timed(["node", str(build.main_js / "generate_witness.js"),
                        str(build.main_js / "main.wasm"), "input.json", "witness.wtns"], d)
        times.append(dt)
    _run(["snarkjs", "wtns", "export", "json", "witness.wtns", "witness.json"], d)
    w = json.loads((d / "witness.json").read_text())
    out = {}
    # outputs are signals 1..k in declaration order (main has no public inputs)
    for i, name in enumerate(build.ir_outputs):
        out[name] = to_signed(int(w[1 + i]))
    if check:
        _run(["snarkjs", "wtns", "check", "main.r1cs", "witness.wtns"], d)
    return out, times


def groth16_setup(build: CircomBuild, ptau: Path = PTAU) -> float:
    """Single-party Groth16 setup (benchmark use only; not a ceremony). Returns seconds."""
    d = build.dir
    _, dt = _timed(["snarkjs", "groth16", "setup", "main.r1cs", str(ptau), "g16_0000.zkey"], d)
    _run(["snarkjs", "zkey", "export", "verificationkey", "g16_0000.zkey", "vk.json"], d)
    return dt


def groth16_prove(build: CircomBuild, reps: int = 1) -> tuple[list[float], int]:
    """Prove the witness in witness.wtns. Returns (timings, proof size in bytes of proof.json)."""
    d = build.dir
    times = []
    for _ in range(reps):
        _, dt = _timed(["snarkjs", "groth16", "prove", "g16_0000.zkey", "witness.wtns",
                        "proof.json", "public.json"], d)
        times.append(dt)
    return times, (d / "proof.json").stat().st_size


def groth16_verify(build: CircomBuild, reps: int = 1) -> tuple[bool, list[float]]:
    d = build.dir
    ok = True
    times = []
    for _ in range(reps):
        t0 = time.perf_counter()
        r = subprocess.run(["snarkjs", "groth16", "verify", "vk.json", "public.json", "proof.json"],
                           cwd=str(d), env=_env(), capture_output=True, text=True)
        times.append(time.perf_counter() - t0)
        ok = ok and r.returncode == 0 and "OK!" in re.sub(r"\x1b\[[0-9;]*m", "", r.stdout + r.stderr)
    return ok, times


# =============================================================================================
# Noir / UltraHonk
# =============================================================================================

@dataclass
class NoirBuild:
    dir: Path
    circuit: Circuit
    acir_opcodes: int
    compile_s: float
    input_names: dict[str, str]
    output_names: list[str]

    @property
    def bytecode(self) -> Path:
        return self.dir / "target" / "circuit.json"

    @property
    def witness(self) -> Path:
        return self.dir / "target" / "circuit.gz"


def _parse_noir_output(text: str) -> list[int]:
    m = re.search(r"Circuit output:\s*(\[.*\]|\(.*\)|0x[0-9a-fA-F]+|\d+)", text)
    if not m:
        raise ToolError("no 'Circuit output' in nargo output:\n" + text[-1000:])
    s = m.group(1)
    vals = re.findall(r"0x[0-9a-fA-F]+|\d+", s)
    return [int(v, 16) if v.startswith("0x") else int(v) for v in vals]


def noir_build(circuit: Circuit, workdir: Path) -> NoirBuild:
    d = _ensure_dir(Path(workdir))
    main_nr, toml = emit_noir(circuit)
    (d / "src").mkdir(exist_ok=True)
    (d / "src" / "main.nr").write_text(main_nr)
    (d / "Nargo.toml").write_text(toml)
    t0 = time.perf_counter()
    _run(["nargo", "compile", "--force"], d)
    compile_s = time.perf_counter() - t0
    info = json.loads(_run(["nargo", "info", "--json"], d).stdout)
    acir = [f for p in info["programs"] for f in p["functions"] if f["name"] == "main"][0]["opcodes"]
    return NoirBuild(d, circuit, acir, compile_s, noir_input_names(circuit), list(circuit.outputs))


def noir_bb_gates(build: NoirBuild) -> int:
    r = _run(["bb", "gates", "-b", "target/circuit.json"], build.dir)
    data = json.loads(r.stdout)
    # bb gates prints {"functions":[{"acir_opcodes":..,"circuit_size":..,...}]} (or a top-level dict)
    if isinstance(data, dict) and "functions" in data:
        return int(data["functions"][0].get("circuit_size", data["functions"][0].get("gates", -1)))
    return int(data.get("circuit_size", data.get("gates", -1)))


def noir_execute(build: NoirBuild, inputs: dict[str, int], reps: int = 1) -> tuple[dict[str, int], list[float]]:
    """nargo execute with Prover.toml. Returns outputs (signed ints, IR output order) and timings."""
    d = build.dir
    lines = []
    for k, v in inputs.items():
        lines.append(f'{build.input_names[k]} = "{int(v) % P}"')
    (d / "Prover.toml").write_text("\n".join(lines) + "\n")
    times = []
    text = ""
    for _ in range(reps):
        r, dt = _timed(["nargo", "execute"], d)
        times.append(dt)
        text = r.stdout + r.stderr
    vals = _parse_noir_output(text)
    if len(vals) != len(build.output_names):
        raise ToolError(f"expected {len(build.output_names)} outputs, got {vals}")
    return {k: to_signed(v) for k, v in zip(build.output_names, vals)}, times


def noir_bb_setup(build: NoirBuild) -> float:
    """bb write_vk (UltraHonk verification key). Returns seconds."""
    _, dt = _timed(["bb", "write_vk", "-b", "target/circuit.json", "-o", "vk_dir"], build.dir)
    return dt


def noir_bb_prove(build: NoirBuild, reps: int = 1) -> tuple[list[float], int]:
    d = build.dir
    times = []
    for _ in range(reps):
        _, dt = _timed(["bb", "prove", "-b", "target/circuit.json", "-w", "target/circuit.gz",
                        "-k", "vk_dir/vk", "-o", "proof_dir"], d)
        times.append(dt)
    return times, (d / "proof_dir" / "proof").stat().st_size


def noir_bb_verify(build: NoirBuild, reps: int = 1) -> tuple[bool, list[float]]:
    """bb verify; a failing verification (non-zero exit) is reported as ok=False."""
    d = build.dir
    ok = True
    times = []
    for _ in range(reps):
        t0 = time.perf_counter()
        try:
            _run(["bb", "verify", "-k", "vk_dir/vk", "-p", "proof_dir/proof",
                  "-i", "proof_dir/public_inputs"], d)
        except ToolError:
            ok = False
        times.append(time.perf_counter() - t0)
    return ok, times
