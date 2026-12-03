"""Circuit IR (design spec Section 2).

A `Circuit` is an ordered list of `Node`s in topological order (a node only refers to
earlier node ids).  Every node carries:
    id      position in `Circuit.nodes`
    op      operation name (see OPS below)
    args    tuple of node ids
    params  dict of static parameters
    lo, hi  integer interval of the node value (exact over all admissible inputs)
    depth   multiplicative depth

The same node list drives the bit-exact interpreter (`evaluate`, `evaluate_many`), the
R1CS cost predictor (`stats`) and, later, the Circom/Noir emitters.

Ops and their R1CS cost (predicted; see `_cost`):
    input        range check of (X - lo) in [0, 2^bitlen(hi-lo))         bitlen(hi-lo)
    const        -                                                         0
    add/sub/addc/mulc/lin                                                  0   (linear)
    mul          one constraint                                            1
    trunc(a,s)   floor(a / 2^s) via split of a+OFF                         bitlen(a.hi+OFF)
    split(a,w)   (a >> w, a mod 2^w) -- single node, two `proj` outputs    bitlen(a.hi)
    range_check  0 <= a < 2^n                                              n
    bit          one boolean per bit (bits(a,n) creates n nodes)          1 each
    lut(idx,s)   one-hot product tree + index bits                        max(0, 2^s-2) + s
    hint         unconstrained; followed by range_check(h-lo)             0 (+ range check)
    assert_eq    linear equality                                          0
    proj         output selector of split/lut                             0
    hint/proj/split/lut/trunc outputs are witnesses; linear combinations of witnesses are free.
    Output node `lo/hi` describe the value; `split` and `lut` nodes themselves hold no int value.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Callable

BOUND_BITS = 250          # all true integer values must satisfy |v| < 2^250
HINT_ARG_BITS = 126       # hint arguments of exp_pos must lie in [0, 2^126)
WIDE_HINT_ARG_BITS = 250  # floordiv / isqrt / ilog2 arguments must lie in [0, 2^250)
_BOUND = 1 << BOUND_BITS
_HINT_ARG_MAX = 1 << HINT_ARG_BITS
_WIDE_HINT_ARG_MAX = 1 << WIDE_HINT_ARG_BITS


def hint_arg_limit(kind: str) -> int:
    """Exclusive upper bound on hint arguments: 2^126 for exp_pos, 2^250 for the wide hints."""
    return _HINT_ARG_MAX if kind == "exp_pos" else _WIDE_HINT_ARG_MAX


def bitlen(n: int) -> int:
    """bit length of |n| (0 for n == 0)."""
    return abs(int(n)).bit_length()


class ConstraintViolation(Exception):
    """Raised by the interpreter when a constraint (range, split, booleanity, hint, assert) fails."""

    def __init__(self, node_id: int, op: str, msg: str):
        super().__init__(f"node {node_id} ({op}): {msg}")
        self.node_id = node_id
        self.op = op


# ---------------------------------------------------------------------------------------------
# Hint kinds (identical integer algorithms in Python, Circom and Noir)
# ---------------------------------------------------------------------------------------------

def hint_floordiv(n: int, d: int) -> int:
    """floor(n / d) for d > 0 (Python floor semantics; n >= 0 by builder contract)."""
    if d <= 0:
        raise ValueError("floordiv: divisor must be positive")
    return n // d


def hint_isqrt(n: int) -> int:
    """floor(sqrt(n)), exact."""
    return math.isqrt(n)


def hint_ilog2(n: int) -> int:
    """floor(log2(n)) for n > 0."""
    if n <= 0:
        raise ValueError("ilog2: argument must be positive")
    return n.bit_length() - 1


EXP_POS_TERMS = 40  # Taylor terms k = 0..40


def exp_pos_scale_ok(S: int, G: int) -> bool:
    """True when all intermediates of exp_pos stay below 2^126 (spec Section 2)."""
    P = S + G
    # largest intermediate: E*C <= e*2^P * e^(-1/2)*2^P + ... < 2^(2P+1); term*rpos < 2^(2P)
    return S >= 0 and G >= 0 and (2 * P + 1) < HINT_ARG_BITS


EXP_POS_G = 12  # spec suggested G=20, but 2(S+G)+1 < 126 forces G <= 14 at S = 48; see notes


def hint_exp_pos(rpos: int, S: int, G: int = EXP_POS_G) -> int:
    """Fixed-point exp(rpos/2^S - 1/2), output at scale 2^S.

    Exact integer algorithm (every division is a floor; `>>` is floor for non-negative values):
        P      = S + G                                  internal scale 2^P
        term_0 = 2^P
        term_k = (term_{k-1} * rpos) // (k * 2^S)     for k = 1..40
        E      = sum_{k=0}^{40} term_k                   ~ exp(rpos/2^S) * 2^P
        C      = round(exp(-1/2) * 2^P)                  computed once with mpmath (integer constant)
        out    = (E * C) >> (S + 2G)                     = (E*C) >> (2P - S); scale 2^S
    Requires 0 <= rpos <= 2^S (so exp(rpos/2^S) <= e), and exp_pos_scale_ok(S, G).
    Bounds: term_{k-1}*rpos < 2^(P+S) ; E*C < 2^(2P+1).  The result approximates
    round(exp(rpos/2^S - 1/2) * 2^S) up to a few units in the last place.
    Circom and Noir must replicate exactly this sequence of operations; `C` is emitted as a
    decimal constant by the emitters from the same function `exp_pos_constant`.
    """
    if not (0 <= rpos <= (1 << S)):
        raise ValueError("exp_pos: rpos out of [0, 2^S]")
    if not exp_pos_scale_ok(S, G):
        raise ValueError("exp_pos: S+G too large for 126-bit intermediates")
    P = S + G
    C = exp_pos_constant(S, G)
    term = 1 << P
    E = term
    den_base = 1 << S
    for k in range(1, EXP_POS_TERMS + 1):
        term = (term * rpos) // (k * den_base)
        E += term
    return (E * C) >> (S + 2 * G)


_EXP_POS_CONST_CACHE: dict[tuple[int, int], int] = {}


def exp_pos_constant(S: int, G: int) -> int:
    """C = round(exp(-1/2) * 2^(S+G)), computed with mpmath at 60 digits."""
    key = (S, G)
    if key not in _EXP_POS_CONST_CACHE:
        import mpmath

        with mpmath.workdps(60):
            v = mpmath.exp(-mpmath.mpf(1) / 2) * mpmath.mpf(2) ** (S + G)
            _EXP_POS_CONST_CACHE[key] = int(mpmath.nint(v))
    return _EXP_POS_CONST_CACHE[key]


HINTS: dict[str, Callable[..., int]] = {
    "floordiv": hint_floordiv,
    "isqrt": hint_isqrt,
    "ilog2": hint_ilog2,
    "exp_pos": hint_exp_pos,
}


# ---------------------------------------------------------------------------------------------
# Nodes and circuit
# ---------------------------------------------------------------------------------------------

@dataclass(eq=False)
class Node:
    id: int
    op: str
    args: tuple
    params: dict
    lo: int
    hi: int
    depth: int

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return f"Node({self.id},{self.op},args={self.args},lo={self.lo},hi={self.hi},d={self.depth})"


OPS = (
    "input", "const", "add", "sub", "addc", "mulc", "lin", "mul", "trunc", "split", "proj",
    "range_check", "bit", "lut", "hint", "assert_eq", "cast",
)
_OPCODE = {name: i for i, name in enumerate(OPS)}

# multiplicative depth added by an op (on top of max depth of its args)
_DEPTH_INC = {"mul": 1}


class Circuit:
    def __init__(self, name: str):
        self.name = name
        self.nodes: list[Node] = []
        self.inputs: dict[str, Node] = {}
        self.outputs: dict[str, Node] = {}
        self.meta: dict = {}
        self._compiled = None

    # ------------------------------------------------------------------ helpers
    def _new(self, op: str, args, params: dict, lo: int, hi: int, depth: int | None = None) -> Node:
        if lo > hi:
            raise ValueError(f"{op}: empty interval [{lo},{hi}]")
        if max(abs(lo), abs(hi)) >= _BOUND:
            raise OverflowError(f"{self.name}: {op} interval [{lo},{hi}] exceeds 2^{BOUND_BITS}")
        if depth is None:
            depth = max((a.depth for a in args), default=0) + _DEPTH_INC.get(op, 0)
        node = Node(len(self.nodes), op, tuple(a.id for a in args), params, int(lo), int(hi), depth)
        self.nodes.append(node)
        self._compiled = None
        return node

    @staticmethod
    def _check_node(a) -> None:
        if not isinstance(a, Node):
            raise TypeError(f"expected Node, got {type(a).__name__}")

    # ------------------------------------------------------------------ sources
    def input(self, name: str, lo: int, hi: int) -> Node:
        if name in self.inputs:
            raise ValueError(f"duplicate input {name}")
        if lo > hi:
            raise ValueError("input: lo > hi")
        n = self._new("input", (), {"name": name, "lo": int(lo), "hi": int(hi)}, lo, hi, 0)
        self.inputs[name] = n
        return n

    def const(self, v: int) -> Node:
        return self._new("const", (), {"v": int(v)}, v, v, 0)

    # ------------------------------------------------------------------ linear
    def add(self, a: Node, b: Node) -> Node:
        self._check_node(a); self._check_node(b)
        return self._new("add", (a, b), {}, a.lo + b.lo, a.hi + b.hi)

    def sub(self, a: Node, b: Node) -> Node:
        self._check_node(a); self._check_node(b)
        return self._new("sub", (a, b), {}, a.lo - b.hi, a.hi - b.lo)

    def addc(self, a: Node, c: int) -> Node:
        self._check_node(a)
        return self._new("addc", (a,), {"c": int(c)}, a.lo + c, a.hi + c)

    def mulc(self, a: Node, c: int) -> Node:
        self._check_node(a)
        p, q = a.lo * c, a.hi * c
        return self._new("mulc", (a,), {"c": int(c)}, min(p, q), max(p, q))

    def lin(self, terms: list[tuple[int, Node]], c0: int = 0) -> Node:
        lo = hi = int(c0)
        for c, a in terms:
            self._check_node(a)
            p, q = c * a.lo, c * a.hi
            lo += min(p, q)
            hi += max(p, q)
        args = tuple(a for _, a in terms)
        return self._new("lin", args, {"coeffs": [int(c) for c, _ in terms], "c0": int(c0)}, lo, hi)

    # ------------------------------------------------------------------ non-linear
    def mul(self, a: Node, b: Node) -> Node:
        self._check_node(a); self._check_node(b)
        ps = (a.lo * b.lo, a.lo * b.hi, a.hi * b.lo, a.hi * b.hi)
        return self._new("mul", (a, b), {}, min(ps), max(ps))

    def trunc(self, a: Node, s: int) -> Node:
        self._check_node(a)
        if s < 0:
            raise ValueError("trunc: negative shift")
        if s == 0:
            return a
        return self._new("trunc", (a,), {"s": int(s)}, a.lo >> s, a.hi >> s, depth=a.depth)

    def split(self, a: Node, w: int) -> tuple[Node, Node]:
        """a in [0, 2^n) with n = bitlen(a.hi). Returns (a >> w, a mod 2^w)."""
        self._check_node(a)
        if a.lo < 0:
            raise ValueError("split: argument must be non-negative (add an offset first)")
        if w < 0:
            raise ValueError("split: negative w")
        n = bitlen(a.hi)
        if w > n:
            w = n
        base = self._new("split", (a,), {"w": int(w), "n": n}, 0, 0, depth=a.depth)
        hi_part = self._proj(base, 0, 0, a.hi >> w, a.depth)
        lo_part = self._proj(base, 1, 0, (1 << w) - 1, a.depth)
        return hi_part, lo_part

    def _proj(self, src: Node, i: int, lo: int, hi: int, depth: int) -> Node:
        return self._new("proj", (src,), {"i": i}, lo, hi, depth=depth)

    def range_check(self, a: Node, n: int) -> None:
        self._check_node(a)
        if n < 0:
            raise ValueError("range_check: negative n")
        self._new("range_check", (a,), {"n": int(n)}, 0, 0, depth=a.depth)

    def bits(self, a: Node, n: int) -> list[Node]:
        """Little-endian booleans of a in [0, 2^n). Only for n <= 16."""
        self._check_node(a)
        if not (0 <= n <= 16):
            raise ValueError("bits: n must be in [0,16]; use split for wider values")
        out = []
        for i in range(n):
            out.append(self._new("bit", (a,), {"i": i, "n": n}, 0, 1, depth=a.depth))
        if n > 0:
            # recomposition a == sum_i 2^i b_i (linear, 0 constraints in R1CS)
            rec = self.lin([(1 << i, b) for i, b in enumerate(out)], 0)
            self.assert_eq(a, rec)
        return out

    def range_assert(self, a: Node, lo: int, hi: int) -> Node:
        """Assert lo <= a <= hi (range check of a - lo) and return an alias of a whose static
        interval is the tight [lo, hi]. Used to keep downstream interval analysis tight."""
        self._check_node(a)
        if lo > hi:
            raise ValueError("range_assert: lo > hi")
        d = self.addc(a, -lo)
        self.range_check(d, bitlen(hi - lo))
        return self._new("cast", (a,), {}, lo, hi, depth=a.depth)

    def lut(self, idx: Node, s: int, columns: list[list[int]]) -> list[Node]:
        self._check_node(idx)
        if s < 0 or s > 20:
            raise ValueError("lut: s out of range")
        size = 1 << s
        for col in columns:
            if len(col) != size:
                raise ValueError("lut: column length must be 2^s")
        base = self._new(
            "lut", (idx,), {"s": int(s), "columns": [[int(v) for v in col] for col in columns]},
            0, 0, depth=idx.depth + s,
        )
        outs = []
        for j, col in enumerate(columns):
            outs.append(self._proj(base, j, min(col), max(col), base.depth))
        return outs

    def hint(self, kind: str, args: list[Node], lo: int, hi: int, **params) -> Node:
        """Unconstrained witness, followed by range_check(h - lo, bitlen(hi - lo))."""
        if kind not in HINTS:
            raise ValueError(f"unknown hint kind {kind}")
        for a in args:
            self._check_node(a)
            limit = hint_arg_limit(kind)
            if a.lo < 0 or a.hi >= limit:
                raise ValueError(f"hint {kind}: argument interval [{a.lo},{a.hi}] not in [0,2^{limit.bit_length() - 1})")
        if kind == "floordiv" and len(args) != 2:
            raise ValueError("floordiv takes (n, d)")
        if kind == "floordiv" and args[1].lo <= 0:
            raise ValueError("floordiv: divisor interval must be positive")
        if lo > hi:
            raise ValueError("hint: lo > hi")
        h = self._new("hint", tuple(args), {"kind": kind, **params}, lo, hi, depth=0)
        d = self.addc(h, -lo)
        self.range_check(d, bitlen(hi - lo))
        return h

    def assert_eq(self, a: Node, b: Node) -> None:
        self._check_node(a); self._check_node(b)
        self._new("assert_eq", (a, b), {}, 0, 0)

    def output(self, name: str, a: Node) -> None:
        self._check_node(a)
        if name in self.outputs:
            raise ValueError(f"duplicate output {name}")
        self.outputs[name] = a

    # ------------------------------------------------------------------ cost
    def _trunc_cost(self, a: Node, s: int) -> int:
        off = 0 if a.lo >= 0 else ((-a.lo + (1 << s) - 1) >> s) << s
        return bitlen(a.hi + off)

    def _cost(self, node: Node) -> int:
        op = node.op
        if op == "input":
            return bitlen(node.params["hi"] - node.params["lo"])
        if op == "mul":
            return 1
        if op == "trunc":
            return self._trunc_cost(self.nodes[node.args[0]], node.params["s"])
        if op == "split":
            return node.params["n"]
        if op == "range_check":
            return node.params["n"]
        if op == "bit":
            return 1
        if op == "lut":
            s = node.params["s"]
            return max(0, (1 << s) - 2) + s
        return 0

    def stats(self) -> dict:
        counts: dict[str, int] = {}
        r1cs = 0
        rc_bits = 0
        lut_entries = 0
        n_hints = 0
        max_width = 0
        for node in self.nodes:
            counts[node.op] = counts.get(node.op, 0) + 1
            c = self._cost(node)
            r1cs += c
            if node.op in ("input", "trunc", "split", "range_check", "bit"):
                rc_bits += c
            if node.op == "lut":
                lut_entries += 1 << node.params["s"]
            if node.op == "hint":
                n_hints += 1
            if node.op in ("input", "trunc", "split", "range_check", "bit", "mul", "lut",
                           "add", "sub", "addc", "mulc", "lin", "hint", "proj", "const"):
                w = bitlen(max(abs(node.lo), abs(node.hi))) + (1 if node.lo < 0 else 0)
                if w > max_width:
                    max_width = w
        depth_out = max((self.outputs[k].depth for k in self.outputs), default=0)
        depth_all = max((n.depth for n in self.nodes), default=0)
        return {
            "name": self.name,
            "n_nodes": len(self.nodes),
            "op_counts": counts,
            "n_mul": counts.get("mul", 0),
            "r1cs_predicted": r1cs,
            "range_check_bits": rc_bits,
            "lut_entries": lut_entries,
            "n_hints": n_hints,
            "depth_out": depth_out,
            "depth_max": depth_all,
            "max_bit_width": max_width,
        }

    # ------------------------------------------------------------------ interpreter
    def _compile(self):
        if self._compiled is None:
            # a node is "tainted" if it depends on an unconstrained hint: its value is only
            # constrained by the range checks that follow the hint, so an out-of-interval value
            # there is a constraint violation rather than an interval-analysis bug.
            taint = [False] * len(self.nodes)
            prog = []
            for n in self.nodes:
                t = n.op == "hint" or any(taint[a] for a in n.args)
                taint[n.id] = t
                prog.append((_OPCODE[n.op], n.id, n.args, n.params, n.lo, n.hi, t))
            self._compiled = prog
        return self._compiled

    def _run(self, inputs: dict[str, int]) -> list:
        prog = self._compile()
        vals: list = [None] * len(self.nodes)
        for code, out, args, p, lo, hi, tainted in prog:
            if code == 0:  # input
                v = inputs[p["name"]]
                if not (p["lo"] <= v <= p["hi"]):
                    raise ConstraintViolation(out, "input", f"{p['name']}={v} outside [{p['lo']},{p['hi']}]")
                vals[out] = v
            elif code == 1:  # const
                vals[out] = p["v"]
            elif code == 2:  # add
                vals[out] = vals[args[0]] + vals[args[1]]
            elif code == 3:  # sub
                vals[out] = vals[args[0]] - vals[args[1]]
            elif code == 4:  # addc
                vals[out] = vals[args[0]] + p["c"]
            elif code == 5:  # mulc
                vals[out] = vals[args[0]] * p["c"]
            elif code == 6:  # lin
                acc = p["c0"]
                for c, a in zip(p["coeffs"], args):
                    acc += c * vals[a]
                vals[out] = acc
            elif code == 7:  # mul
                vals[out] = vals[args[0]] * vals[args[1]]
            elif code == 8:  # trunc
                vals[out] = vals[args[0]] >> p["s"]
            elif code == 9:  # split
                a = vals[args[0]]
                if not (0 <= a < (1 << p["n"])):
                    raise ConstraintViolation(out, "split", f"value {a} outside [0,2^{p['n']})")
                w = p["w"]
                vals[out] = (a >> w, a & ((1 << w) - 1))
            elif code == 10:  # proj
                vals[out] = vals[args[0]][p["i"]]
            elif code == 11:  # range_check
                a = vals[args[0]]
                if not (0 <= a < (1 << p["n"])):
                    raise ConstraintViolation(out, "range_check", f"value {a} not in [0,2^{p['n']})")
            elif code == 12:  # bit
                a = vals[args[0]]
                if not (0 <= a < (1 << p["n"])):
                    raise ConstraintViolation(out, "bit", f"value {a} not in [0,2^{p['n']})")
                vals[out] = (a >> p["i"]) & 1
            elif code == 13:  # lut
                idx = vals[args[0]]
                cols = p["columns"]
                if not (0 <= idx < (1 << p["s"])):
                    raise ConstraintViolation(out, "lut", f"index {idx} outside [0,2^{p['s']})")
                vals[out] = tuple(col[idx] for col in cols)
            elif code == 14:  # hint
                kind = p["kind"]
                argv = [vals[a] for a in args]
                limit = hint_arg_limit(kind)
                for v in argv:
                    if not (0 <= v < limit):
                        raise ConstraintViolation(out, "hint", f"argument {v} not in [0,2^{limit.bit_length() - 1})")
                extra = {k: v for k, v in p.items() if k != "kind"}
                try:
                    h = HINTS[kind](*argv, **extra)
                except ValueError as e:
                    raise ConstraintViolation(out, "hint", str(e)) from e
                vals[out] = h
            elif code == 16:  # cast (identity; range was checked by the preceding range_check)
                vals[out] = vals[args[0]]
            elif code == 15:  # assert_eq
                if vals[args[0]] != vals[args[1]]:
                    raise ConstraintViolation(
                        out, "assert_eq", f"{vals[args[0]]} != {vals[args[1]]}")
            # sanity: every int-valued node must lie inside its static interval
            # (hint values are constrained by the range check that follows them, so skip them)
            if code not in (9, 11, 13, 14, 15):
                v = vals[out]
                if v is not None and not (lo <= v <= hi):
                    if tainted:
                        raise ConstraintViolation(
                            out, OPS[code], f"value {v} outside [{lo},{hi}] (derived from a hint)")
                    raise AssertionError(
                        f"{self.name}: node {out} ({OPS[code]}) value {v} outside interval [{lo},{hi}]")
        return vals

    def _outputs_from(self, vals) -> dict[str, int]:
        return {k: vals[n.id] for k, n in self.outputs.items()}

    def evaluate(self, inputs: dict[str, int]) -> dict[str, int]:
        """Bit-exact evaluation; raises ConstraintViolation if any constraint is violated."""
        return self._outputs_from(self._run(inputs))

    def evaluate_many(self, list_of_inputs: list[dict[str, int]]) -> list[dict[str, int]]:
        """Same as evaluate, over many input dicts (single precompiled program)."""
        self._compile()
        return [self._outputs_from(self._run(inp)) for inp in list_of_inputs]
