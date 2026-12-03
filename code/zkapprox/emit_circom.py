"""Circom emitter for the circuit IR (design spec Section 2 and Section 9).

Every IR node becomes either a signal (`signal sN <== ...;`), an alias of an existing signal
(proj / cast), or a literal (const). Witness-only values (hints, split/lut/bit decompositions)
are constrained by the same range checks the IR cost model counts:

    range_check(a, n), input range, split(a, w), trunc(a, s):   Dec(n) (n boolean bits, recomposed)
    lut(idx, s):                                               Dec(s) + one-hot product tree
    hint(kind, args, lo, hi):                                  `<--` on a Circom function, then Dec(bitlen(hi-lo))

Integers are encoded mod the BN254 scalar field p. All IR intervals satisfy |v| < 2^250, so the
field arithmetic coincides with integer arithmetic on every value the circuit touches.

Entry point: `emit_circom(circuit, tamper_hint=None) -> str`.
`tamper_hint` (an index counting hint nodes from 0) adds +1 to that hint's witness value; it exists
only for the soundness spot checks in code/bench/crosscheck.py.
"""
from __future__ import annotations

import re

from .ir import Circuit, EXP_POS_TERMS, bitlen, exp_pos_constant

P = 21888242871839275222246405745257275088548364400416034343698204186575808495617


def fe(v: int) -> str:
    """Decimal literal of v mod p (negative integers map to p - |v|)."""
    return str(int(v) % P)


def circom_input_name(name: str) -> str:
    return "in_" + re.sub(r"\W", "_", name)


def circom_output_name(name: str) -> str:
    return "out_" + re.sub(r"\W", "_", name)


DEC_TEMPLATE = """template Dec(n) {
    // n-bit decomposition: out[i] boolean and in == sum_i 2^i out[i]  (requires 1 <= n <= 250)
    signal input in;
    signal output out[n];
    var lc = 0;
    var e = 1;
    for (var i = 0; i < n; i++) {
        out[i] <-- (in >> i) & 1;
        out[i] * (out[i] - 1) === 0;
        lc += out[i] * e;
        e = e + e;
    }
    lc === in;
}
"""

HINT_FUNCS = """function floordiv(n, d) {
    return n \\ d;
}

function isqrt(n) {
    var res = 0;
    for (var i = 125; i >= 0; i--) {
        var cand = res + 2 ** i;
        if (cand * cand <= n) {
            res = cand;
        }
    }
    return res;
}

function ilog2(n) {
    var r = 0;
    var t = n;
    while (t > 1) {
        t = t \\ 2;
        r++;
    }
    return r;
}
"""


def exp_pos_function(S: int, G: int) -> tuple[str, str]:
    """Circom function replicating ir.hint_exp_pos with S, G baked in (same operation sequence)."""
    name = f"exp_pos_S{S}_G{G}"
    P_ = S + G
    C = exp_pos_constant(S, G)
    text = f"""function {name}(rpos) {{
    var term = {1 << P_};
    var E = term;
    for (var k = 1; k <= {EXP_POS_TERMS}; k++) {{
        term = (term * rpos) \\ (k * {1 << S});
        E = E + term;
    }}
    return (E * {C}) \\ {1 << (S + 2 * G)};
}}
"""
    return name, text


class _Emitter:
    def __init__(self, circuit: Circuit, tamper_hint: int | None):
        self.c = circuit
        self.tamper_hint = tamper_hint
        self.names: dict[int, str] = {}
        self.parts: dict[int, list[str]] = {}
        self.body: list[str] = []
        self.bit_groups: dict[tuple[int, int], str] = {}
        self.hint_index = 0
        self.exp_funcs: dict[str, str] = {}
        self.used_hints: set[str] = set()

    # ---------------------------------------------------------------- helpers
    def _line(self, s: str) -> None:
        self.body.append("    " + s)

    def _sig(self, tag: str, expr: str) -> str:
        self._line(f"signal {tag} <== {expr};")
        return tag

    def _range(self, expr: str, n: int, tag: str) -> str | None:
        """Constrain expr to [0, 2^n). Returns the component name (outputs out[i]) or None."""
        if n == 0:
            self._line(f"{expr} === 0;")
            return None
        self._line(f"component {tag} = Dec({n});")
        self._line(f"{tag}.in <== {expr};")
        return tag

    @staticmethod
    def _lin_expr(terms: list[tuple[int, str]], c0: int = 0) -> str:
        parts = []
        for coef, nm in terms:
            if coef % P == 0:
                continue
            parts.append(f"{fe(coef)} * {nm}")
        if c0 % P != 0 or not parts:
            parts.append(fe(c0))
        return " + ".join(parts)

    def _exp_fn(self, S: int, G: int) -> str:
        name, text = exp_pos_function(S, G)
        self.exp_funcs[name] = text
        return name

    # ---------------------------------------------------------------- nodes
    def emit_node(self, n) -> None:
        c = self.c
        op, args, p, nid = n.op, n.args, n.params, n.id
        N = [self.names.get(a) for a in args]

        if op == "input":
            nm = circom_input_name(p["name"])
            self.names[nid] = nm
            expr = nm if p["lo"] == 0 else f"({nm} - {fe(p['lo'])})"
            self._range(expr, bitlen(p["hi"] - p["lo"]), f"in{nid}")
        elif op == "const":
            self.names[nid] = fe(p["v"])
        elif op == "add":
            self.names[nid] = self._sig(f"s{nid}", f"{N[0]} + {N[1]}")
        elif op == "sub":
            self.names[nid] = self._sig(f"s{nid}", f"{N[0]} - {N[1]}")
        elif op == "addc":
            self.names[nid] = self._sig(f"s{nid}", f"{N[0]} + {fe(p['c'])}")
        elif op == "mulc":
            self.names[nid] = self._sig(f"s{nid}", f"{fe(p['c'])} * {N[0]}")
        elif op == "lin":
            expr = self._lin_expr(list(zip(p["coeffs"], N)), p["c0"])
            self.names[nid] = self._sig(f"s{nid}", expr)
        elif op == "mul":
            self.names[nid] = self._sig(f"s{nid}", f"{N[0]} * {N[1]}")
        elif op == "trunc":
            s = p["s"]
            a_hi = c.nodes[args[0]].hi
            a_lo = c.nodes[args[0]].lo
            off = 0 if a_lo >= 0 else ((-a_lo + (1 << s) - 1) >> s) << s
            k = bitlen(a_hi + off)
            shift_const = -(off >> s)
            if k == 0:
                self._line(f"{N[0]} + {fe(off)} === 0;") if off else self._line(f"{N[0]} === 0;")
                self.names[nid] = self._sig(f"s{nid}", fe(shift_const))
            else:
                x = f"({N[0]} + {fe(off)})" if off else N[0]
                comp = self._range(x, k, f"t{nid}")
                terms = [(1 << (i - s), f"{comp}.out[{i}]") for i in range(s, k)]
                expr = self._lin_expr(terms, shift_const)
                self.names[nid] = self._sig(f"s{nid}", expr)
        elif op == "split":
            w, k = p["w"], p["n"]
            if k == 0:
                self._line(f"{N[0]} === 0;")
                self.parts[nid] = ["0", "0"]
            else:
                comp = self._range(N[0], k, f"sp{nid}")
                hi_terms = [(1 << (i - w), f"{comp}.out[{i}]") for i in range(w, k)]
                lo_terms = [(1 << i, f"{comp}.out[{i}]") for i in range(w)]
                hi = self._sig(f"s{nid}_hi", self._lin_expr(hi_terms, 0))
                lo = self._sig(f"s{nid}_lo", self._lin_expr(lo_terms, 0))
                self.parts[nid] = [hi, lo]
        elif op == "proj":
            self.names[nid] = self.parts[args[0]][p["i"]]
        elif op == "cast":
            self.names[nid] = N[0]
        elif op == "range_check":
            self._range(N[0], p["n"], f"rc{nid}")
        elif op == "bit":
            key = (args[0], p["n"])
            if key not in self.bit_groups:
                self.bit_groups[key] = self._range(N[0], p["n"], f"bt{nid}")
            self.names[nid] = f"{self.bit_groups[key]}.out[{p['i']}]"
        elif op == "lut":
            self._emit_lut(nid, N[0], p["s"], p["columns"])
        elif op == "hint":
            self._emit_hint(nid, p, N, n)
        elif op == "assert_eq":
            self._line(f"{N[0]} === {N[1]};")
        else:
            raise ValueError(f"emit_circom: unsupported op {op}")

    def _emit_lut(self, nid: int, idx: str, s: int, columns: list[list[int]]) -> None:
        if s == 0:
            self._line(f"{idx} === 0;")
            self.parts[nid] = [fe(col[0]) for col in columns]
            return
        comp = self._range(idx, s, f"lu{nid}")
        level: list[str | None] = [None]  # None == constant 1
        for j in range(s):
            b = f"{comp}.out[{j}]"
            lows, highs = [], []
            if not level or level == [None]:
                lows.append(self._sig(f"s{nid}_l{j}_0", f"1 - {b}"))
                highs.append(self._sig(f"s{nid}_h{j}_0", b))
            else:
                for i, L in enumerate(level):
                    P_ = self._sig(f"s{nid}_p{j}_{i}", f"{L} * {b}")
                    lows.append(self._sig(f"s{nid}_l{j}_{i}", f"{L} - {P_}"))
                    highs.append(P_)
            level = lows + highs
        sel = level  # sel[i] == 1 iff idx == i
        outs = []
        for jc, col in enumerate(columns):
            terms = [(v, sel[i]) for i, v in enumerate(col) if v % P != 0]
            outs.append(self._sig(f"s{nid}_c{jc}", self._lin_expr(terms, 0)))
        self.parts[nid] = outs

    def _emit_hint(self, nid: int, p: dict, N: list, n) -> None:
        kind = p["kind"]
        k = self.hint_index
        self.hint_index += 1
        if kind == "floordiv":
            call = f"floordiv({N[0]}, {N[1]})"
            self.used_hints.add("floordiv")
        elif kind == "isqrt":
            call = f"isqrt({N[0]})"
            self.used_hints.add("isqrt")
        elif kind == "ilog2":
            call = f"ilog2({N[0]})"
            self.used_hints.add("ilog2")
        elif kind == "exp_pos":
            call = f"{self._exp_fn(p['S'], p['G'])}({N[0]})"
        else:
            raise ValueError(f"unknown hint {kind}")
        if self.tamper_hint == k:
            call = f"({call}) + 1"
        tag = f"s{nid}"
        self._line(f"signal {tag} <-- {call};")
        self.names[nid] = tag
        lo, hi = n.lo, n.hi
        expr = f"({tag} - {fe(lo)})" if lo else tag
        self._range(expr, bitlen(hi - lo), f"h{nid}")

    # ---------------------------------------------------------------- driver
    def run(self) -> str:
        c = self.c
        for n in c.nodes:
            self.emit_node(n)
        out_decl, out_assign = [], []
        for name, node in c.outputs.items():
            on = circom_output_name(name)
            out_decl.append(f"    signal output {on};")
            out_assign.append(f"    {on} <== {self.names[node.id]};")
        in_decl = [f"    signal input {circom_input_name(nm)};" for nm in c.inputs]
        funcs = [HINT_FUNCS if self.used_hints else ""]
        funcs += list(self.exp_funcs.values())
        head = [
            "pragma circom 2.1.6;",
            "",
            DEC_TEMPLATE,
            *(["/* hint functions: identical integer algorithms to ir.py */"] if self.used_hints or self.exp_funcs else []),
            *funcs,
            "template Main() {",
            *in_decl,
            *out_decl,
        ]
        tail = [*out_assign, "}", "", "component main = Main();", ""]
        return "\n".join(head + self.body + tail)


def emit_circom(circuit: Circuit, tamper_hint: int | None = None) -> str:
    """Return the Circom source (pragma 2.1.6) computing `circuit`.

    Inputs are private signals named `in_<name>`; outputs are public signals `out_<name>`,
    declared in circuit.outputs order (witness indices 1..k)."""
    return _Emitter(circuit, tamper_hint).run()
