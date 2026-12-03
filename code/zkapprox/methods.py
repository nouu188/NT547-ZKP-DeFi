"""Method builders (design spec Section 4) and composable cores.

Conventions
    * A real domain [a, b) at scale f gives integer inputs X in [Xlo, Xhi) with
      Xlo = round(a 2^f), Xhi = round(b 2^f); the circuit input 'x' has interval [Xlo, Xhi-1].
    * n = bitlen(Xhi - Xlo - 1); U = X - Xlo in [0, 2^n).
    * Every public builder returns a Circuit with input 'x' and output 'y' (scale f_out = f), and sets
      circuit.meta = dict(func=..., method=..., params...).

Composable cores
    Each core takes an existing Circuit `c` and an input Node `X` (scale f_in, with a static integer
    interval) and returns the output Node (scale f_out). Builders are thin wrappers around cores.
        lut_core(c, X, func, dom, f_in, f_out, s)
        pwp_core(c, X, func, dom, f_in, f_out, s, d, mode, g)      s = 0 gives a global polynomial
        exp_rr_core(c, X, f_in, f_out, dom=None, inner, g, mode, g_out, round_up, s, d, m, n)
        ln_rr_core(c, X, f_in, f_out, inner, g, mode, s, d, n)
        sqrt_core(c, X, f_in, f_out, method='hint'|'pwp', dom, s, d, mode, g)
        div_core(c, N, D, f)                 floor(N * 2^f / D) with remainder checks
        div_pow2_core(c, D, p)               floor(2^p / D)
        sigmoid_sym_core(c, X, dom, f, s, d, mode, g)
        sigmoid_expdiv_core(c, X, dom, f, exp_s, exp_d, mode, g)
    Scale conventions: exp_rr accepts f_out != f_in (Uniswap: f_in = 110, f_out = 96). pade/gl inners
    require f_in == f_out. ln_rr and sqrt accept f_out != f_in as well.

Deviations / additions (recorded in the report)
    * `range_assert(a, lo, hi)` (IR op 'cast') is used wherever the spec writes a range check
      on an expression: it both range-checks and returns an alias with the tight interval, which
      keeps the Horner scale schedules from being inflated by interval over-estimation.
    * Domains are half-open [a, b) (the spec's bracket notation).
    * exp_pos uses G = 12 (not 20): 2(S+G)+1 < 126 is required for S = 48.
    * div_core / div_pow2_core: when the numerator would exceed the 2^126 hint-argument cap, the
      quotient is computed by long division in chunks (one floordiv hint and remainder checks per chunk).
"""
from __future__ import annotations

import mpmath
from mpmath import mpf

from .fit import centered_interp_coeffs, gauss_legendre, pade
from .ir import EXP_POS_G, Circuit, Node, bitlen
from .poly import build_horner, horner, plan_horner, real_int, coef_bound
from .refs import get_ref

DOMAINS = {
    "exp": (-16.0, 16.0),
    "ln": (2.0 ** -8, 2.0 ** 16),
    "sqrt": (0.0, 2.0 ** 16),
    "sigmoid": (-16.0, 16.0),
}

HINT_CAP = 1 << 126  # hint arguments must be in [0, 2^126)


def _mp(x) -> mpf:
    with mpmath.workdps(60):
        return mpmath.mpf(x)


def _nint(v) -> int:
    with mpmath.workdps(60):
        return int(mpmath.nint(mpmath.mpf(v)))


def _xrange(dom, f: int) -> tuple[int, int]:
    a, b = dom
    with mpmath.workdps(60):
        Xlo = _nint(_mp(a) * mpf(2) ** f)
        Xhi = _nint(_mp(b) * mpf(2) ** f)
    if Xhi <= Xlo:
        raise ValueError("empty domain")
    return Xlo, Xhi


def _new(name: str, method: str, dom, f: int, params: dict, func: str | None = None):
    c = Circuit(f"{method}_{func or name}_f{f}")
    c.meta = dict(func=func or name, method=method, dom=[float(dom[0]), float(dom[1])], f=f, **params)
    return c


def _input(c: Circuit, Xlo: int, Xhi: int) -> Node:
    return c.input("x", Xlo, Xhi - 1)


def _const_ln2_scaled(scale: int) -> int:
    with mpmath.workdps(60):
        return _nint(mpmath.log(2) * mpf(2) ** scale)


def _prod_pow2(c: Circuit, bs: list[Node]) -> Node:
    """2^v for v = sum_i 2^i b_i (bs little-endian booleans): prod_i (1 + b_i (2^(2^i) - 1))."""
    if not bs:
        return c.const(1)
    fac = [c.addc(c.mulc(b, (1 << (1 << i)) - 1), 1) for i, b in enumerate(bs)]
    acc = fac[0]
    for fi in fac[1:]:
        acc = c.mul(acc, fi)
    return acc


def _two_pow(c: Circuit, koff: Node, nb: int, khi: int) -> Node:
    """2^koff for 0 <= koff < 2^nb. Up to 7 bits: bit product (static bound 2^63 .. 2^127). Wider:
    one lookup table of 2^nb entries clamped at 2^khi, whose static bound is 2^khi (the bit product
    of 8 bits would bound by 2^255, beyond the 2^250 field limit)."""
    if nb == 0:
        return c.const(1)
    if nb <= 7:
        return _prod_pow2(c, c.bits(koff, nb))
    if koff.lo < 0:
        raise ValueError("_two_pow: exponent must be non-negative")
    col = [1 << min(j, khi) for j in range(1 << nb)]
    return c.lut(koff, nb, [col])[0]


def _fit(c: Circuit, X: Node, lo: int, hi: int) -> Node:
    """Tighten X to the integer interval [lo, hi] (range-asserting only when needed)."""
    if X.lo >= lo and X.hi <= hi:
        return X
    return c.range_assert(X, lo, hi)


# ---------------------------------------------------------------------------------------------
# Division with remainder checks
# ---------------------------------------------------------------------------------------------

def _check_rem(c: Circuit, t: Node, q: Node, D: Node) -> Node:
    """rem = t - q*D with 0 <= rem < D (remainder checks); returns rem with its tight interval."""
    rem = c.sub(t, c.mul(q, D))
    rem = c.range_assert(rem, 0, D.hi - 1)
    c.range_check(c.lin([(-1, rem), (1, D)], -1), bitlen(D.hi))  # D - rem - 1 >= 0
    return rem


def _frac_div(c: Circuit, rem: Node, D: Node, nfrac: int) -> Node:
    """floor(rem * 2^nfrac / D) for 0 <= rem < D, by long division in chunks (each chunk < 2^126)."""
    kmax = 125 - bitlen(D.hi)
    if kmax < 1:
        raise ValueError("div: divisor too large for a single chunk")
    chunks = []
    left = nfrac
    while left > 0:
        k = min(left, kmax)
        chunks.append(k)
        left -= k
    q = None
    r = rem
    for k in chunks:
        t = c.mulc(r, 1 << k)
        qd = c.hint("floordiv", [t, D], 0, t.hi // D.lo)
        r = _check_rem(c, t, qd, D)
        q = qd if q is None else c.lin([(1 << k, q), (1, qd)], 0)
    return q


def div_core(c: Circuit, N: Node, D: Node, f: int = 0) -> Node:
    """floor(N * 2^f / D) for N >= 0, D > 0 (nodes), with remainder checks 0 <= N 2^f - q D < D.

    If N * 2^f fits the 2^126 hint cap, one floordiv hint is used. Otherwise the integer part
    floor(N / D) is one hint (N itself must be < 2^126) and the f fractional bits come from
    long division in chunks."""
    if D.lo <= 0 or N.lo < 0:
        raise ValueError("div_core: need N >= 0 and D > 0")
    if (N.hi << f) < HINT_CAP:
        t = c.mulc(N, 1 << f) if f > 0 else N
        q = c.hint("floordiv", [t, D], t.lo // D.hi, t.hi // D.lo)
        _check_rem(c, t, q, D)
        return q
    if N.hi >= HINT_CAP:
        raise ValueError("div_core: numerator must be < 2^126 (split it first)")
    qa = c.hint("floordiv", [N, D], N.lo // D.hi, N.hi // D.lo)
    ra = _check_rem(c, N, qa, D)
    qf = _frac_div(c, ra, D, f)
    return c.lin([(1 << f, qa), (1, qf)], 0)


def div_pow2_core(c: Circuit, D: Node, p: int) -> Node:
    """floor(2^p / D) for D > 1, by long division (used by the TickMath reciprocal)."""
    if D.lo <= 1:
        raise ValueError("div_pow2_core: need D >= 2")
    return _frac_div(c, c.const(1), D, p)


# ---------------------------------------------------------------------------------------------
# Lookup and piecewise polynomial cores
# ---------------------------------------------------------------------------------------------

def lut_core(c: Circuit, X: Node, func, dom, f_in: int, f_out: int, s: int) -> Node:
    """Lookup table of 2^s segment-midpoint values of func (scale f_out); no interpolation."""
    Xlo, Xhi = _xrange(dom, f_in)
    n = bitlen(Xhi - Xlo - 1)
    if not (1 <= s <= n - 1):
        raise ValueError("lut: need 1 <= s <= n-1")
    w = n - s
    X = _fit(c, X, Xlo, Xhi - 1)
    U = c.addc(X, -Xlo)
    idx, _low = c.split(U, w)
    fn = get_ref(func)
    ffi = mpf(2) ** f_in
    ffo = mpf(2) ** f_out
    col = []
    with mpmath.workdps(60):
        for i in range(1 << s):
            mid = Xlo + (i << w) + (1 << (w - 1))
            col.append(_nint(fn(mpf(mid) / ffi) * ffo))
    return c.lut(idx, s, [col])[0]


def _pwp_chain(c: Circuit, x: Node, Xlo: int, Xhi: int, func, ft: int, fo: int, s: int, d: int,
               mode: str, g: int = 8, budget: int = 240) -> Node:
    """Piecewise polynomial of func on [Xlo, Xhi) (integer units of 2^-ft), 2^s segments.

    s == 0 gives a global polynomial (gpoly)."""
    n = bitlen(Xhi - Xlo - 1)
    if s == 0:
        return _poly_chain(c, x, Xlo, Xhi, func, ft, fo, d, mode, g, budget)
    if not (1 <= s <= n - 1):
        raise ValueError(f"pwp: need 1 <= s <= n-1 (n={n}, s={s})")
    w = n - s
    x = _fit(c, x, Xlo, Xhi - 1)
    U = c.addc(x, -Xlo)
    idx, low = c.split(U, w)
    nseg = 1 << s
    with mpmath.workdps(60):
        ff = mpf(2) ** ft
        f_ = func if callable(func) else get_ref(func)
        coef = []
        for i in range(nseg):
            L = Xlo + (i << w)
            H = L + (1 << w)
            coef.append(centered_interp_coeffs(f_, mpf(L) / ff, mpf(H) / ff, d))
    mags = [max(abs(coef[i][k]) for i in range(nseg)) for k in range(d + 1)]

    def cbound(k, sc):
        return coef_bound(mags[k], sc)

    plan = plan_horner(1 << (w - 1), ft, d, fo, g, mode, budget, cbound)
    columns = [[real_int(coef[i][k], plan.coef_scale[k]) for i in range(nseg)] for k in range(d + 1)]
    outs = c.lut(idx, s, columns)
    T = c.addc(low, -(1 << (w - 1)))
    return build_horner(c, T, plan, lambda k: outs[k])


def _poly_chain(c: Circuit, x: Node, Xlo: int, Xhi: int, func, ft: int, fo: int, d: int,
                mode: str, g: int = 8, budget: int = 240) -> Node:
    """Global polynomial of func on [Xlo, Xhi), centred at the integer midpoint C."""
    C = (Xlo + Xhi) // 2
    H = max(C - Xlo, Xhi - C)
    x = _fit(c, x, Xlo, Xhi - 1)
    T = c.addc(x, -C)
    with mpmath.workdps(60):
        ff = mpf(2) ** ft
        f_ = func if callable(func) else get_ref(func)
        coeffs = centered_interp_coeffs(f_, mpf(C - H) / ff, mpf(C + H) / ff, d)
    return horner(c, T, ft, coeffs, fo, g, mode, budget)


def pwp_core(c: Circuit, X: Node, func, dom, f_in: int, f_out: int, s: int, d: int,
             mode: str = "lazy", g: int = 8, budget: int = 240) -> Node:
    """Piecewise polynomial (witness coefficients from a lookup) of func on dom; s = 0 -> global poly."""
    Xlo, Xhi = _xrange(dom, f_in)
    return _pwp_chain(c, X, Xlo, Xhi, func, f_in, f_out, s, d, mode, g, budget)


def poly_core(c: Circuit, X: Node, func, dom, f_in: int, f_out: int, d: int, mode: str = "lazy",
              g: int = 8, budget: int = 240) -> Node:
    """Global polynomial (constant coefficients) of func on dom."""
    Xlo, Xhi = _xrange(dom, f_in)
    return _poly_chain(c, X, Xlo, Xhi, func, f_in, f_out, d, mode, g, budget)


# ---------------------------------------------------------------------------------------------
# Range reduction: exp
# ---------------------------------------------------------------------------------------------

def exp_rr_core(c: Circuit, X: Node, f_in: int, f_out: int, dom=None, inner: str = "pwp",
                g: int = 8, mode: str = "lazy", g_out: int | None = None, round_up: bool = False,
                s: int = 4, d: int = 4, m: int = 4, n: int = 8, return_guard: bool = False,
                guard_bits: int | None = None):
    """e^x for x = X / 2^f_in (node X with static interval; K is derived from it), output scale f_out.

    k = round(x / ln 2) is a hint (floordiv on a coarse copy of X with 32 fractional bits, so the hint
    argument stays below 2^126 for any f_in); R = x - k ln 2 is range-checked to [-1/2, 1/2) at scale
    f_in + g (any k passing the check is sound). e^R comes from `inner` at scale f_out + g_out.
    Output y = e^R * 2^k at scale f_out: floor (default) or ceil (round_up, as TickMath's final step).
    return_guard=True also returns the unrounded value at scale f_out + guard_bits (default g_out):
    floor(y 2^guard_bits). Use guard_bits > g_out to keep relative precision for small outputs
    (the guard is a fixed-point value, so its relative resolution is 2^-(f_out + guard_bits - log2 y)).
    dom is accepted for API symmetry and unused (the reduction is domain-free)."""
    if g_out is None:
        g_out = g
    Fi = f_in + g
    Fo = f_out + g_out
    with mpmath.workdps(60):
        ln2 = mpmath.log(2)
        M = mpf(max(abs(X.lo), abs(X.hi))) / mpf(2) ** f_in
        K = int(mpmath.ceil(M / ln2)) + 1
        C1 = _nint(mpf(2) ** 30 / ln2)
    fc = min(f_in, 32)
    Xc = X if fc == f_in else c.trunc(X, f_in - fc)
    C2 = (1 << (fc + 29)) + K * (1 << (fc + 30))
    num = c.lin([(C1, Xc)], C2)
    klo = (Xc.lo * C1 + C2) >> (fc + 30)
    khi = (Xc.hi * C1 + C2) >> (fc + 30)
    koff = c.hint("floordiv", [num, c.const(1 << (fc + 30))], klo, khi)
    k = c.addc(koff, -K)
    LN2G = _nint(ln2 * mpf(2) ** Fi)
    R = c.lin([(1 << g, X), (-LN2G, k)], 0)
    Rt = c.range_assert(R, -(1 << (Fi - 1)), (1 << (Fi - 1)) - 1)

    nb = bitlen(khi)
    P = _two_pow(c, koff, nb, khi)

    if inner == "poly":
        co = centered_interp_coeffs("exp", -0.5, 0.5, d)
        e = horner(c, Rt, Fi, co, Fo, g_out, mode)
    elif inner == "pwp":
        e = _pwp_chain(c, Rt, -(1 << (Fi - 1)), 1 << (Fi - 1), "exp", Fi, Fo, s, d, mode, g_out)
    elif inner in ("pade", "gl"):
        if f_in != f_out or g_out != g:
            raise ValueError(f"exp inner {inner} requires f_in == f_out and g_out == g")
        if inner == "pade":
            e = _pade_inner(c, Rt, Fi, m, mode, g)
        else:
            e = _gl_exp_inner(c, Rt, f_in, g, n)
    else:
        raise ValueError(f"unknown exp inner {inner}")
    prod = c.mul(e, P)  # scale Fo, times 2^(k+K)
    sh = g_out + K
    if round_up:
        y = c.trunc(c.addc(prod, (1 << sh) - 1), sh)
    else:
        y = c.trunc(prod, sh)
    if return_guard:
        gb = g_out if guard_bits is None else guard_bits
        if sh - gb < 0:
            raise ValueError("exp_rr_core: guard_bits exceeds the product scale")
        guard = c.trunc(prod, sh - gb)  # scale f_out + gb
        return y, guard
    return y


def _exp_rr_core(c: Circuit, x: Node, f: int, inner: str, g: int, mode: str, **kw) -> Node:
    """Backward-compatible wrapper: e^x at scale f for the input node x (scale f)."""
    return exp_rr_core(c, x, f, f, inner=inner, g=g, mode=mode, **kw)


def _pade_inner(c: Circuit, Rt: Node, F: int, m: int, mode: str, g: int) -> Node:
    """e^r = P(r)/Q(r) with the (m,m) Pade approximant; the quotient is a floordiv hint."""
    pc, qc = pade("exp", m)
    lo, hi = _nint(mpf(0.5) * mpf(2) ** F), _nint(mpf(2) * mpf(2) ** F)
    Pn = c.range_assert(horner(c, Rt, F, pc, F, g, mode), lo, hi)
    Qn = c.range_assert(horner(c, Rt, F, qc, F, g, mode), lo, hi)
    numr = c.mulc(Pn, 1 << F)
    qd = c.hint("floordiv", [numr, Qn], lo, hi)
    rem = c.sub(numr, c.mul(qd, Qn))
    nbq = bitlen(hi)
    c.range_check(rem, nbq)
    c.range_check(c.lin([(-1, rem), (1, Qn)], -1), nbq)
    return qd


GQ = 40  # fixed-point bits of GL nodes/weights (G=12 gave a 1e-4 quadrature error)


def _gl_exp_inner(c: Circuit, Rt: Node, f: int, g: int, n: int) -> Node:
    """Inverse check (spec 4.7): y = exp_pos hint, L = ln(y) by n-point GL, check |L - r| <= tau (range check)."""
    F = f + g
    G = GQ
    Ur = c.addc(Rt, 1 << (F - 1))  # rpos in [0, 2^F)
    ylo, yhi = _nint(mpf(0.5) * mpf(2) ** F), _nint(mpf(2) * mpf(2) ** F)
    Y = c.hint("exp_pos", [Ur], ylo, yhi, S=F, G=EXP_POS_G)
    H = 1 << (F - 1)
    Q = 1 << (F + G)
    xs, ws = gauss_legendre(n)
    terms = []
    corr = 0
    for xi, wi in zip(xs, ws):
        Xi = _nint(xi * mpf(2) ** G)
        Wi = _nint(wi * mpf(2) ** G)
        Dn = c.lin([((1 << G) + Xi, Y)], (1 << F) * ((1 << G) - Xi))
        Nt = c.lin([(Q, Y), (H, Dn)], -(1 << (2 * F + G)))
        qlo, qhi = Nt.lo // Dn.hi, Nt.hi // Dn.lo
        qd = c.hint("floordiv", [Nt, Dn], qlo, qhi)
        rem = c.sub(Nt, c.mul(qd, Dn))
        nbd = bitlen(Dn.hi)
        c.range_check(rem, nbd)
        c.range_check(c.lin([(-1, rem), (1, Dn)], -1), nbd)
        terms.append((Wi, qd))
        corr += H * Wi
    lnG = c.lin(terms, -corr)  # ln(y) * 2^(F+G)
    diff = c.lin([(1, lnG), (-(1 << G), Rt)], 0)  # (L - r) * 2^(F+G)
    tau_int = 1 << (g + G + 4)  # tau = 2^-(f-4) at scale F+G
    c.range_assert(diff, -tau_int, tau_int)
    return Y


# ---------------------------------------------------------------------------------------------
# Range reduction: ln
# ---------------------------------------------------------------------------------------------

def ln_rr_core(c: Circuit, x: Node, f_in: int, f_out: int, inner: str = "poly", g: int = 8,
               mode: str = "lazy", s: int = 4, d: int = 4, n: int = 8) -> Node:
    """ln x for x = X / 2^f_in (X >= 1), output scale f_out.

    h = floor(log2 X) (hint), mantissa m = X / 2^h in [1,2) via a 2^(Hmax-h) multiplication,
    ln x = ln m + (h - f_in) ln 2; ln m from `inner` on [-1/2, 1/2) centred at 3/2 at scale f_in + g."""
    F = f_in + g
    Hlo = bitlen(x.lo) - 1
    Hhi = bitlen(x.hi) - 1
    if Hhi < 2:
        raise ValueError("ln_rr: domain too small")
    h = c.hint("ilog2", [x], Hlo, Hhi)
    Hmax = Hhi
    E = Hmax - Hlo
    v = c.lin([(-1, h)], Hmax)  # in [0, E]
    S = _prod_pow2(c, c.bits(v, bitlen(E))) if E > 0 else c.const(1)
    T = c.mul(x, S)
    Tr = c.range_assert(T, 1 << Hmax, (1 << (Hmax + 1)) - 1)
    Tm = c.addc(Tr, -3 * (1 << (Hmax - 1)))  # (m - 1.5) at scale Hmax
    if Hmax > F:
        Tms = c.trunc(Tm, Hmax - F)
    else:
        Tms = c.mulc(Tm, 1 << (F - Hmax))  # scale F
    lnfun = lambda t: mpmath.log(mpf(1.5) + t)  # noqa: E731
    if inner == "poly":
        co = centered_interp_coeffs(lnfun, -0.5, 0.5, d)
        lnm = horner(c, Tms, F, co, F, g, mode)
        extra = 0
    elif inner == "pwp":
        lnm = _pwp_chain(c, Tms, -(1 << (F - 1)), 1 << (F - 1), lnfun, F, F, s, d, mode, g)
        extra = 0
    elif inner == "gl":
        lnm = _gl_ln_inner(c, Tms, F, n)
        extra = GQ
    else:
        raise ValueError(f"unknown ln inner {inner}")
    if F + extra - f_out < 0:
        raise ValueError("ln_rr_core: f_out too large")
    LN2 = _const_ln2_scaled(F + extra)
    total = c.lin([(1, lnm), (LN2, h)], -f_in * LN2)
    return c.trunc(total, F + extra - f_out)


def _ln_rr_core(c: Circuit, x: Node, f: int, inner: str, g: int, mode: str, **kw) -> Node:
    """Backward-compatible wrapper (scale f in and out)."""
    return ln_rr_core(c, x, f, f, inner=inner, g=g, mode=mode, **kw)


def _gl_ln_inner(c: Circuit, Tms: Node, F: int, n: int) -> Node:
    """ln m = sum_i w_i u/(2+u(1+xi_i)), u = m-1 in [0,1); returns ln(m)*2^(F+G) (exact floordivs)."""
    G = GQ
    H = 1 << (F - 1)
    U = c.addc(Tms, H)  # u at scale F, in [0, 2^F)
    Nn = c.mulc(U, 1 << (F + G))
    xs, ws = gauss_legendre(n)
    terms = []
    for xi, wi in zip(xs, ws):
        gam = _nint((1 + xi) * mpf(2) ** G)
        Wi = _nint(wi * mpf(2) ** G)
        Dn = c.lin([(gam, U)], 1 << (F + G + 1))  # (2 + u(1+xi)) * 2^(F+G)
        qlo, qhi = Nn.lo // Dn.hi, Nn.hi // Dn.lo
        qd = c.hint("floordiv", [Nn, Dn], qlo, qhi)
        rem = c.sub(Nn, c.mul(qd, Dn))
        nbd = bitlen(Dn.hi)
        c.range_check(rem, nbd)
        c.range_check(c.lin([(-1, rem), (1, Dn)], -1), nbd)
        terms.append((Wi, qd))
    return c.lin(terms, 0)


# ---------------------------------------------------------------------------------------------
# sqrt
# ---------------------------------------------------------------------------------------------

def _isqrt(n: int) -> int:
    import math

    return math.isqrt(n)


def sqrt_core(c: Circuit, X: Node, f_in: int, f_out: int, method: str = "hint", dom=None,
              s: int = 4, d: int = 4, mode: str = "lazy", g: int = 8) -> Node:
    """sqrt(x) for x = X / 2^f_in at scale f_out.

    method 'hint': exact floor(sqrt(X 2^(2 f_out - f_in))) by an isqrt hint and two range checks.
    method 'pwp' : piecewise polynomial on dom (default (0, 2^16))."""
    if method == "pwp":
        dom = dom or DOMAINS["sqrt"]
        return pwp_core(c, X, "sqrt", dom, f_in, f_out, s, d, mode, g)
    if method != "hint":
        raise ValueError(f"unknown sqrt method {method}")
    sh = 2 * f_out - f_in
    if sh < 0:
        raise ValueError("sqrt_hint: need 2 f_out >= f_in")
    if X.lo < 0:
        raise ValueError("sqrt: argument must be non-negative")
    N = c.mulc(X, 1 << sh) if sh > 0 else X  # floor(sqrt(N)) = floor(sqrt(x) 2^f_out)
    Yhi = _isqrt(N.hi)
    Y = c.hint("isqrt", [N], _isqrt(N.lo), Yhi)
    Q = c.mul(Y, Y)
    nb = bitlen(2 * Yhi) + 1
    c.range_check(c.sub(N, Q), nb)  # Y^2 <= N
    c.range_check(c.lin([(1, Q), (2, Y), (-1, N)], 0), nb)  # N < (Y+1)^2
    return Y


# ---------------------------------------------------------------------------------------------
# Sigmoid
# ---------------------------------------------------------------------------------------------

def _sym_split(c: Circuit, x: Node, Xlo: int, Xhi: int):
    """Symmetric domain [-half, half) with half = 2^k. Returns (sgn, a) with sgn = [x >= 0] and
    a in [0, half-1] (range-asserted) such that a = x for x >= 0 and a = -x - 1 for x < 0.

    For x < 0 the one-unit shift (|x| - 1 ulp) changes sigma by at most 2^-f/4, which keeps the
    segments exactly on [0, half) (no extra index bit, no overflow at x = -half)."""
    half = Xhi
    if Xlo != -half or half & (half - 1):
        raise ValueError("sigmoid_sym: domain must be [-2^k, 2^k) at this scale")
    n = bitlen(2 * half - 1)
    sh = c.addc(x, half)  # [0, 2^n)
    sgn, low = c.split(sh, n - 1)
    t1 = c.lin([(-1, low)], half - 1)  # half - 1 - low
    t2 = c.addc(c.mulc(low, 2), -half + 1)  # 2 low - half + 1
    m1 = c.mul(sgn, t2)
    a = c.range_assert(c.add(t1, m1), 0, half - 1)
    return sgn, a


def _fold(c: Circuit, sgn: Node, p: Node, f: int) -> Node:
    one = 1 << f
    t = c.addc(c.mulc(p, 2), -one)
    m = c.mul(sgn, t)
    q = c.lin([(-1, p)], one)
    return c.add(q, m)


def sigmoid_sym_core(c: Circuit, X: Node, dom, f: int, s: int, d: int, mode: str = "lazy",
                     g: int = 8) -> Node:
    """sigma(x) on the symmetric domain dom = [-2^k, 2^k) by a pwp on [0, 2^k) and a sign fold."""
    Xlo, Xhi = _xrange(dom, f)
    sgn, a = _sym_split(c, X, Xlo, Xhi)
    p = _pwp_chain(c, a, 0, Xhi, "sigmoid", f, f, s, d, mode, g)
    return _fold(c, sgn, p, f)


def _lut_fn_chain(c: Circuit, x: Node, Xlo: int, Xhi: int, func, f: int, s: int) -> Node:
    """Lookup table of 2^s segment-midpoint values of func (callable or name) on [Xlo, Xhi), scale f."""
    n = bitlen(Xhi - Xlo - 1)
    if not (1 <= s <= n - 1):
        raise ValueError(f"lut: need 1 <= s <= n-1 (n={n}, s={s})")
    w = n - s
    x = _fit(c, x, Xlo, Xhi - 1)
    U = c.addc(x, -Xlo)
    idx, _low = c.split(U, w)
    fn = get_ref(func)
    ff = mpf(2) ** f
    col = []
    with mpmath.workdps(60):
        for i in range(1 << s):
            mid = Xlo + (i << w) + (1 << (w - 1))
            col.append(_nint(fn(mpf(mid) / ff) * ff))
    return c.lut(idx, s, [col])[0]


def sym_fold_core(c: Circuit, X: Node, func, A: float, f: int, s: int, d: int, mode: str = "lazy",
                  g: int = 8, inner: str = "pwp") -> Node:
    """Generic symmetric fold: g(x) on [-A, A) (A a power of two, scale f) for any g with g(-x) = 1 - g(x).

    sgn = [x >= 0], a = |x| (one-unit shift for x < 0, see _sym_split); p = inner approximation of g
    on [0, A) (inner='pwp': piecewise polynomial with (s, d); inner='lut': 2^s-entry table, d unused);
    output (1 - p) + sgn (2p - 1). func may be a name known to refs.py or a callable on mpf.
    sigmoid_sym_core is the special case func='sigmoid', inner='pwp'; Phi uses func = standard normal cdf."""
    Xlo, Xhi = _xrange((-A, A), f)
    sgn, a = _sym_split(c, X, Xlo, Xhi)
    if inner == "pwp":
        p = _pwp_chain(c, a, 0, Xhi, func, f, f, s, d, mode, g)
    elif inner == "lut":
        p = _lut_fn_chain(c, a, 0, Xhi, func, f, s)
    else:
        raise ValueError(f"unknown sym_fold inner {inner}")
    return _fold(c, sgn, p, f)


def sigmoid_expdiv_core(c: Circuit, X: Node, dom, f: int, exp_s: int, exp_d: int,
                        mode: str = "lazy", g: int = 8) -> Node:
    """sigma(x) = 2^(2f) / (2^f + E), E = e^(-|x|) (exp_rr with pwp inner), floordiv hint + remainder
    checks, then the symmetric fold."""
    Xlo, Xhi = _xrange(dom, f)
    sgn, a = _sym_split(c, X, Xlo, Xhi)
    na = c.mulc(a, -1)
    E = exp_rr_core(c, na, f, f, inner="pwp", g=g, mode=mode, s=exp_s, d=exp_d)
    one = 1 << f
    Er = c.range_assert(E, 0, 2 * one)
    D = c.addc(Er, one)  # in [2^f, 3*2^f]
    y0 = c.hint("floordiv", [c.const(one * one), D], (one * one) // (3 * one), one)
    rem = c.lin([(-1, c.mul(y0, D))], one * one)
    nb = bitlen(3 * one)
    c.range_check(rem, nb)
    c.range_check(c.lin([(-1, rem), (1, D)], -1), nb)
    return _fold(c, sgn, y0, f)


# ---------------------------------------------------------------------------------------------
# Public builders (each returns a Circuit with input 'x', output 'y')
# ---------------------------------------------------------------------------------------------

def build_lut(func: str = "exp", dom=None, f: int = 32, s: int = 8, mode: str = "lazy") -> Circuit:
    """4.1: lookup table of 2^s segment midpoint values. No interpolation."""
    dom = dom or DOMAINS[func]
    Xlo, Xhi = _xrange(dom, f)
    c = _new(func, "lut", dom, f, dict(s=s), func)
    x = _input(c, Xlo, Xhi)
    c.output("y", lut_core(c, x, func, dom, f, f, s))
    return c


def build_pwp(func: str = "exp", dom=None, f: int = 32, s: int = 6, d: int = 4, mode: str = "lazy",
              g: int = 8) -> Circuit:
    """4.2: piecewise polynomial with witness coefficients (s=0 -> global polynomial)."""
    dom = dom or DOMAINS[func]
    Xlo, Xhi = _xrange(dom, f)
    c = _new(func, "pwp" if s > 0 else "gpoly", dom, f, dict(s=s, d=d, mode=mode, g=g), func)
    x = _input(c, Xlo, Xhi)
    c.output("y", pwp_core(c, x, func, dom, f, f, s, d, mode, g))
    return c


def build_gpoly(func: str = "exp", dom=None, f: int = 32, d: int = 8, mode: str = "lazy",
                g: int = 8) -> Circuit:
    """Global polynomial baseline (constant coefficients)."""
    dom = dom or DOMAINS[func]
    Xlo, Xhi = _xrange(dom, f)
    c = _new(func, "gpoly", dom, f, dict(s=0, d=d, mode=mode, g=g), func)
    x = _input(c, Xlo, Xhi)
    c.output("y", poly_core(c, x, func, dom, f, f, d, mode, g))
    return c


def build_exp_rr(dom=(-16.0, 16.0), f: int = 32, inner: str = "pwp", s: int = 4, d: int = 4,
                 m: int = 4, n: int = 8, mode: str = "lazy", g: int = 8) -> Circuit:
    """4.3 range reduction for exp. inner in {poly (degree d), pwp (s,d), pade (m), gl (n)}."""
    Xlo, Xhi = _xrange(dom, f)
    c = _new("exp", "exp_rr", dom, f, dict(inner=inner, s=s, d=d, m=m, n=n, mode=mode, g=g), "exp")
    x = _input(c, Xlo, Xhi)
    c.output("y", exp_rr_core(c, x, f, f, inner=inner, g=g, mode=mode, s=s, d=d, m=m, n=n))
    return c


def build_ln_rr(dom=(2.0 ** -8, 2.0 ** 16), f: int = 32, inner: str = "poly", s: int = 4, d: int = 4,
                n: int = 8, mode: str = "lazy", g: int = 8) -> Circuit:
    """4.4 range reduction for ln. inner in {poly (degree d), pwp (s,d), gl (n)}."""
    Xlo, Xhi = _xrange(dom, f)
    if Xlo < 1:
        raise ValueError("ln_rr: domain must satisfy X >= 1 (a >= 2^-f)")
    c = _new("ln", "ln_rr", dom, f, dict(inner=inner, s=s, d=d, n=n, mode=mode, g=g), "ln")
    x = _input(c, Xlo, Xhi)
    c.output("y", ln_rr_core(c, x, f, f, inner=inner, g=g, mode=mode, s=s, d=d, n=n))
    return c


def build_sqrt_hint(dom=(0.0, 2.0 ** 16), f: int = 32) -> Circuit:
    """4.5 exact floor sqrt via an isqrt hint and two range checks."""
    Xlo, Xhi = _xrange(dom, f)
    if Xlo < 0:
        raise ValueError("sqrt: domain must be non-negative")
    c = _new("sqrt", "sqrt_hint", dom, f, {}, "sqrt")
    x = _input(c, Xlo, Xhi)
    c.output("y", sqrt_core(c, x, f, f, method="hint"))
    return c


def build_sigmoid_sym(dom=(-16.0, 16.0), f: int = 32, s: int = 5, d: int = 3, mode: str = "lazy",
                      g: int = 8) -> Circuit:
    """4.6 symmetric fold: sigmoid on [0, A) by pwp, reflected by the sign bit."""
    Xlo, Xhi = _xrange(dom, f)
    c = _new("sigmoid", "sigmoid_sym", dom, f, dict(inner="pwp", s=s, d=d, mode=mode, g=g), "sigmoid")
    x = _input(c, Xlo, Xhi)
    c.output("y", sigmoid_sym_core(c, x, dom, f, s, d, mode, g))
    return c


def build_sigmoid_expdiv(dom=(-16.0, 16.0), f: int = 32, exp_s: int = 4, exp_d: int = 4,
                         mode: str = "lazy", g: int = 8) -> Circuit:
    """4.6 sigmoid via E = exp(-a) (exp_rr, pwp inner) and a floordiv: sigma(a) = 2^(2f)/(2^f + E)."""
    Xlo, Xhi = _xrange(dom, f)
    c = _new("sigmoid", "sigmoid_expdiv", dom, f,
             dict(exp_inner="pwp", exp_s=exp_s, exp_d=exp_d, mode=mode, g=g), "sigmoid")
    x = _input(c, Xlo, Xhi)
    c.output("y", sigmoid_expdiv_core(c, x, dom, f, exp_s, exp_d, mode, g))
    return c


# ---------------------------------------------------------------------------------------------
# Registry
# ---------------------------------------------------------------------------------------------

METHODS = {
    "lut": build_lut,
    "pwp": build_pwp,
    "gpoly": build_gpoly,
    "exp_rr": build_exp_rr,
    "ln_rr": build_ln_rr,
    "sqrt_hint": build_sqrt_hint,
    "sigmoid_sym": build_sigmoid_sym,
    "sigmoid_expdiv": build_sigmoid_expdiv,
}
