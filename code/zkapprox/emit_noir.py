"""Noir (Noir 1.0) emitter for the circuit IR (design spec Section 2 and Section 9).

Constraint pattern per IR op (all integers are Field elements, p = BN254 scalar field):
    range_check(a, n), input range, split(a, w), trunc(a, s):
        quotient q = floor(x / 2^s) from an unconstrained helper `fdiv` (binary long division on
        the 254 bits of x, exact for any non-negative x < p), then the constraints
        x - q*2^s < 2^s  and  q < 2^(n-s)  via `assert_max_bit_size`.
    bits(a, n): unconstrained bit vector, booleanity asserted, a < 2^n asserted (recomposition is
        the IR's own assert_eq).
    lut(idx, s): idx < 2^s asserted, columns read from `global` arrays indexed by `idx as u32`.
    hint(kind, args, lo, hi): `unsafe` call to an unconstrained hint function (same integer
        algorithm as ir.py), followed by the range check of (h - lo) in bitlen(hi - lo) bits.
    mul, add, lin, ...: native Field arithmetic (valid because all true values satisfy |v| < 2^250).

Entry point: `emit_noir(circuit) -> (main_nr, nargo_toml)`. `main` takes one Field parameter per
IR input (named by the sanitized input name) and returns `pub [Field; k]` with the outputs in
circuit.outputs order.
"""
from __future__ import annotations

import re

from .ir import EXP_POS_TERMS, Circuit, bitlen, exp_pos_constant

P = 21888242871839275222246405745257275088548364400416034343698204186575808495617

BITS_WIDTH = 254  # width of the bit decompositions used by fbits / fdiv


def fe(v: int) -> str:
    return str(int(v) % P)


def noir_name(name: str) -> str:
    s = re.sub(r"\W", "_", name)
    return s if not s[:1].isdigit() else "_" + s


NARGO_TOML = """[package]
name = "circuit"
type = "bin"
authors = [""]

[dependencies]
"""

HELPERS = """// Unconstrained helpers. Every caller constrains the results (see emitted assertions).
unconstrained fn fbits(n: Field) -> [bool; 254] {
    n.to_le_bits()
}

// floor(n / d) by binary long division over the 254 bits of n (exact for n < p, 0 < d < 2^250).
unconstrained fn fdiv(n: Field, d: Field) -> Field {
    let bits: [bool; 254] = n.to_le_bits();
    let mut q: Field = 0;
    let mut r: Field = 0;
    for j in 0..254 {
        let i = 253 - j;
        r = r * 2 + (bits[i] as Field);
        if !(r.lt(d)) {
            r = r - d;
            q = q * 2 + 1;
        } else {
            q = q * 2;
        }
    }
    q
}

unconstrained fn pow2_table() -> [Field; 251] {
    let mut t: [Field; 251] = [0; 251];
    t[0] = 1;
    for i in 1..251 {
        t[i] = t[i - 1] * 2;
    }
    t
}

unconstrained fn hint_floordiv(n: Field, d: Field) -> Field {
    fdiv(n, d)
}

// floor(sqrt(n)) by bitwise search (result < 2^126, candidates squared stay below p).
unconstrained fn hint_isqrt(n: Field) -> Field {
    let pows = pow2_table();
    let mut res: Field = 0;
    for j in 0..126 {
        let i = 125 - j;
        let cand = res + pows[i];
        if !(n.lt(cand * cand)) {
            res = cand;
        }
    }
    res
}

// floor(log2(n)) for n > 0.
unconstrained fn hint_ilog2(n: Field) -> Field {
    let pows = pow2_table();
    let mut r: Field = 0;
    for i in 0..250 {
        if !(n.lt(pows[i + 1])) {
            r = (i + 1) as Field;
        }
    }
    r
}
"""


class _NoirEmitter:
    def __init__(self, circuit: Circuit):
        self.c = circuit
        self.lines: list[str] = []
        self.globals: list[str] = []
        self.names: dict[int, str] = {}
        self.parts: dict[int, list[str]] = {}
        self.bit_groups: dict[tuple[int, int], str] = {}
        self.exp_funcs: dict[str, str] = {}
        self.params: list[str] = []

    def _l(self, s: str) -> None:
        self.lines.append("    " + s)

    def _safety(self, text: str) -> None:
        self._l(f"// Safety: {text}")

    def _nrange(self, var: str, n: int) -> None:
        if n == 0:
            self._l(f"assert({var} == 0);")
        else:
            self._l(f"{var}.assert_max_bit_size::<{n}>();")

    @staticmethod
    def _lin_expr(terms: list[tuple[int, str]], c0: int = 0) -> str:
        parts = [f"{fe(c)} * {v}" for c, v in terms if c % P != 0]
        if c0 % P != 0 or not parts:
            parts.append(fe(c0))
        return " + ".join(parts)

    def _exp_fn(self, S: int, G: int) -> str:
        name = f"hint_exp_pos_S{S}_G{G}"
        if name not in self.exp_funcs:
            P_ = S + G
            C = exp_pos_constant(S, G)
            self.exp_funcs[name] = f"""unconstrained fn {name}(rpos: Field) -> Field {{
    let mut term: Field = {1 << P_};
    let mut e: Field = term;
    for k in 1..{EXP_POS_TERMS + 1} {{
        term = fdiv(term * rpos, (k as Field) * {1 << S});
        e = e + term;
    }}
    fdiv(e * {C}, {1 << (S + 2 * G)})
}}
"""
        return name

    def emit_node(self, n) -> None:
        c = self.c
        op, args, p, nid = n.op, n.args, n.params, n.id
        V = [self.names.get(a, f"v{a}") for a in args]
        v = f"v{nid}"

        if op == "input":
            nm = noir_name(p["name"])
            self.params.append(nm)
            self._l(f"let {v} = {nm};")
            if p["lo"] == 0:
                self._nrange(v, bitlen(p["hi"] - p["lo"]))
            else:
                d = f"d{nid}"
                self._l(f"let {d} = {v} - {fe(p['lo'])};")
                self._nrange(d, bitlen(p["hi"] - p["lo"]))
            self.names[nid] = v
        elif op == "const":
            self._l(f"let {v} = {fe(p['v'])};")
            self.names[nid] = v
        elif op == "add":
            self._l(f"let {v} = {V[0]} + {V[1]};")
            self.names[nid] = v
        elif op == "sub":
            self._l(f"let {v} = {V[0]} - {V[1]};")
            self.names[nid] = v
        elif op == "addc":
            self._l(f"let {v} = {V[0]} + {fe(p['c'])};")
            self.names[nid] = v
        elif op == "mulc":
            self._l(f"let {v} = {fe(p['c'])} * {V[0]};")
            self.names[nid] = v
        elif op == "lin":
            self._l(f"let {v} = {self._lin_expr(list(zip(p['coeffs'], V)), p['c0'])};")
            self.names[nid] = v
        elif op == "mul":
            self._l(f"let {v} = {V[0]} * {V[1]};")
            self.names[nid] = v
        elif op == "trunc":
            s = p["s"]
            a = c.nodes[args[0]]
            off = 0 if a.lo >= 0 else ((-a.lo + (1 << s) - 1) >> s) << s
            k = bitlen(a.hi + off)
            shift_const = -(off >> s)
            x = f"x{nid}"
            self._l(f"let {x} = {V[0]} + {fe(off)};" if off else f"let {x} = {V[0]};")
            if k <= s:
                self._nrange(x, k)
                self._l(f"let {v} = {fe(shift_const)};")
            else:
                q = f"q{nid}"
                r = f"r{nid}"
                self._safety("the quotient is range-checked and the remainder check pins it down.")
                self._l(f"let {q}: Field = unsafe {{ fdiv({x}, {1 << s}) }};")
                self._l(f"let {r} = {x} - {q} * {1 << s};")
                self._nrange(r, s)
                self._nrange(q, k - s)
                self._l(f"let {v} = {q} + {fe(shift_const)};" if shift_const % P else f"let {v} = {q};")
            self.names[nid] = v
        elif op == "split":
            w, k = p["w"], p["n"]
            hi, lo = f"v{nid}_hi", f"v{nid}_lo"
            if k == 0:
                self._l(f"assert({V[0]} == 0);")
                self._l(f"let {hi} = 0;")
                self._l(f"let {lo} = 0;")
            else:
                q = f"q{nid}"
                self._safety("the quotient is range-checked and the remainder check pins it down.")
                self._l(f"let {q}: Field = unsafe {{ fdiv({V[0]}, {1 << w}) }};")
                self._l(f"let {lo} = {V[0]} - {q} * {1 << w};")
                self._nrange(lo, w)
                self._nrange(q, k - w)
                self._l(f"let {hi} = {q};")
            self.parts[nid] = [hi, lo]
        elif op == "proj":
            self.names[nid] = self.parts[args[0]][p["i"]]
        elif op == "cast":
            self.names[nid] = V[0]
        elif op == "range_check":
            self._nrange(V[0], p["n"])
        elif op == "bit":
            key = (args[0], p["n"])
            if key not in self.bit_groups:
                bv = f"bits{nid}"
                self._nrange(V[0], p["n"])
                self._safety("the bits are booleanity-checked below and recomposed by the IR's assert_eq.")
                self._l(f"let {bv}: [bool; {BITS_WIDTH}] = unsafe {{ fbits({V[0]}) }};")
                self.bit_groups[key] = bv
            bv = self.bit_groups[key]
            self._l(f"let {v} = {bv}[{p['i']}] as Field;")
            self._l(f"assert({v} * (1 - {v}) == 0);")
            self.names[nid] = v
        elif op == "lut":
            s = p["s"]
            idx = V[0]
            self._nrange(idx, s)
            outs = []
            for j, col in enumerate(p["columns"]):
                cv = f"v{nid}_c{j}"
                if s == 0:
                    self._l(f"let {cv} = {fe(col[0])};")
                else:
                    g = f"TBL{nid}_{j}"
                    entries = ", ".join(fe(x) for x in col)
                    self.globals.append(f"global {g}: [Field; {1 << s}] = [{entries}];")
                    self._l(f"let {cv} = {g}[{idx} as u32];")
                outs.append(cv)
            self.parts[nid] = outs
        elif op == "hint":
            kind = p["kind"]
            if kind == "floordiv":
                call = f"hint_floordiv({V[0]}, {V[1]})"
            elif kind == "isqrt":
                call = f"hint_isqrt({V[0]})"
            elif kind == "ilog2":
                call = f"hint_ilog2({V[0]})"
            elif kind == "exp_pos":
                call = f"{self._exp_fn(p['S'], p['G'])}({V[0]})"
            else:
                raise ValueError(f"unknown hint {kind}")
            h = f"h{nid}"
            self._safety("the hint is range-checked below and pinned by the constraints that use it.")
            self._l(f"let {h}: Field = unsafe {{ {call} }};")
            d = f"d{nid}"
            self._l(f"let {d} = {h} - {fe(n.lo)};" if n.lo else f"let {d} = {h};")
            self._nrange(d, bitlen(n.hi - n.lo))
            self.names[nid] = h
        elif op == "assert_eq":
            self._l(f"assert({V[0]} == {V[1]});")
        else:
            raise ValueError(f"emit_noir: unsupported op {op}")

    def run(self) -> str:
        for n in self.c.nodes:
            self.emit_node(n)
        outs = [self.names[node.id] for node in self.c.outputs.values()]
        k = len(outs)
        sig = ", ".join(f"{nm}: Field" for nm in self.params)
        body = "\n".join(self.lines)
        parts = [
            HELPERS,
            *self.exp_funcs.values(),
            *self.globals,
            f"fn main({sig}) -> pub [Field; {k}] {{",
            body,
            f"    [{', '.join(outs)}]",
            "}",
            "",
        ]
        return "\n".join(parts)


def emit_noir(circuit: Circuit) -> tuple[str, str]:
    """Return (main.nr source, Nargo.toml source) computing `circuit`."""
    em = _NoirEmitter(circuit)
    main = em.run()
    return main, NARGO_TOML


def noir_input_names(circuit: Circuit) -> dict[str, str]:
    """Python input name -> Noir parameter name."""
    return {k: noir_name(k) for k in circuit.inputs}
