"""Tests for the Circom and Noir emitters.

Fast tests check the generated text. Tool tests (circom / nargo) run one small synthetic circuit
through the real toolchain and compare every output with the Python interpreter; they are skipped
when the tools are not installed."""
import shutil
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from zkapprox.emit_circom import P, emit_circom, fe  # noqa: E402
from zkapprox.emit_noir import emit_noir  # noqa: E402
from zkapprox.ir import Circuit, EXP_POS_G, exp_pos_constant, hint_exp_pos  # noqa: E402
from zkapprox.methods import build_lut, build_sqrt_hint  # noqa: E402


def _small_circuit() -> Circuit:
    c = Circuit("small")
    x = c.input("x", -1000, 5000)
    t = c.trunc(c.addc(x, 17), 3)
    hi, lo = c.split(c.addc(x, 1001), 4)
    q = c.hint("floordiv", [c.addc(x, 1001), c.const(7)], 0, 1000)
    cols = c.lut(lo, 4, [[i * i - 5 for i in range(16)]])
    c.output("y", c.lin([(1, c.mul(t, hi)), (1, cols[0]), (1, q)], 5))
    c.output("z", t)
    return c


def test_fe_negative_maps_mod_p():
    assert fe(-1) == str(P - 1)
    assert fe(P + 3) == "3"


def test_circom_text_structure():
    src = emit_circom(_small_circuit())
    assert src.startswith("pragma circom 2.1.6;")
    assert "template Main()" in src
    assert "component main = Main();" in src
    assert "signal input in_x;" in src
    assert "signal output out_y;" in src and "signal output out_z;" in src
    assert "function floordiv(n, d)" in src
    assert "<--" in src  # hint witness assignment


def test_circom_outputs_declared_in_order():
    src = emit_circom(_small_circuit())
    assert src.index("signal output out_y;") < src.index("signal output out_z;")


def test_exp_pos_function_uses_ir_constant():
    c = Circuit("ep")
    x = c.input("x", 0, 2 ** 32)
    c.output("y", c.hint("exp_pos", [x], 0, 2 ** 33, S=32, G=EXP_POS_G))
    src = emit_circom(c)
    assert str(exp_pos_constant(32, EXP_POS_G)) in src
    main_nr, _ = emit_noir(c)
    assert str(exp_pos_constant(32, EXP_POS_G)) in main_nr
    # the IR algorithm itself is deterministic
    assert hint_exp_pos(2 ** 31, 32) == hint_exp_pos(2 ** 31, 32)


def test_noir_text_structure():
    main_nr, toml = emit_noir(_small_circuit())
    assert "fn main(x: Field) -> pub [Field; 2]" in main_nr
    assert "fdiv(" in main_nr and "unsafe" in main_nr
    assert 'name = "circuit"' in toml
    # every unsafe block is preceded by a Safety comment
    lines = main_nr.splitlines()
    for i, line in enumerate(lines):
        if "unsafe" in line and "fn " not in line and "unconstrained" not in line:
            assert lines[i - 1].strip().startswith("// Safety:"), line


def test_noir_lut_uses_global_table():
    c = Circuit("lutg")
    x = c.input("x", 0, 2 ** 6 - 1)
    cols = c.lut(x, 6, [[i for i in range(64)]])
    c.output("y", cols[0])
    main_nr, _ = emit_noir(c)
    assert "global TBL" in main_nr and "as u32]" in main_nr


def _tool(name: str) -> bool:
    import os
    extra = [str(Path.home() / ".local/bin"), str(Path.home() / ".nargo/bin")]
    return shutil.which(name, path=os.pathsep.join(extra + [os.environ.get("PATH", "")])) is not None


@pytest.mark.skipif(not _tool("circom"), reason="circom not installed")
def test_circom_end_to_end(tmp_path):
    from zkapprox import backend as B

    c = _small_circuit()
    cb = B.circom_build(c, tmp_path / "circom")
    for xv in [-1000, -7, 0, 4999]:
        exp = c.evaluate({"x": xv})
        got, _ = B.circom_witness(cb, {"x": xv}, check=True)
        assert got == exp


@pytest.mark.skipif(not (_tool("circom") and _tool("nargo")), reason="circom/nargo not installed")
def test_noir_end_to_end(tmp_path):
    from zkapprox import backend as B

    c = _small_circuit()
    nb = B.noir_build(c, tmp_path / "noir")
    for xv in [-1000, -7, 0, 4999]:
        exp = c.evaluate({"x": xv})
        got, _ = B.noir_execute(nb, {"x": xv})
        assert got == exp


@pytest.mark.skipif(not (_tool("circom") and _tool("nargo")), reason="circom/nargo not installed")
def test_sqrt_hint_end_to_end(tmp_path):
    from zkapprox import backend as B

    c = build_sqrt_hint(dom=(0.0, 4.0), f=8)
    cb = B.circom_build(c, tmp_path / "circom")
    nb = B.noir_build(c, tmp_path / "noir")
    Xhi = 4 * 2 ** 8
    for xv in [0, 1, 17, Xhi - 1]:
        exp = c.evaluate({"x": xv})
        assert B.circom_witness(cb, {"x": xv})[0] == exp
        assert B.noir_execute(nb, {"x": xv})[0] == exp


@pytest.mark.skipif(not (_tool("circom") and _tool("nargo")), reason="circom/nargo not installed")
def test_lut_end_to_end(tmp_path):
    from zkapprox import backend as B

    c = build_lut("sqrt", dom=(0.0, 4.0), f=8, s=3)
    cb = B.circom_build(c, tmp_path / "circom")
    nb = B.noir_build(c, tmp_path / "noir")
    for xv in [0, 100, 1023]:
        exp = c.evaluate({"x": xv})
        assert B.circom_witness(cb, {"x": xv})[0] == exp
        assert B.noir_execute(nb, {"x": xv})[0] == exp
