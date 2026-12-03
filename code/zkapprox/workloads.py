"""DeFi workload circuits (Task 4).

W1  Balancer v2 weighted pool, out-given-in (fixed point scale f = 64):
        Ao = Bo * (1 - (Bi / (Bi + Ai)) ^ (wi / wo)),   Ai <= 0.3 Bi (MAX_IN_RATIO)
    Circuit inputs (integers, wei):
        Bi  in [1e18, 1e27]   input balance
        Bo  in [1e18, 1e27]   output balance
        Ai  in [1, 3e26]      amount in; the circuit also enforces Ai <= 0.3 Bi through
                              range_check(3 Bi - 10 Ai, 92 bits)
    Output: Ao (integer wei, truncated: floor(Bo * (2^f - pow) / 2^f)).
    Variants (same math, different transcendental back-ends):
        'adaptive'   ln by pwp on [0.75, 1) and exp by pwp on [w ln(1/1.3), 0] (narrow domains)
        'generic_rr' ln_rr_core and exp_rr_core with pwp inners (domain-free range reduction)
        'lut'        lookup tables with 2^lut_s segments for ln and exp (accuracy-collapse baseline)
    Pool weights enter as an integer ratio w = wi / wo (wo a power of two or 1).
    Cancellation-free variants (balancer_cancelfree, block comment before it): 'cancelfree' computes
        Ao = floor(Bo v H(v)), v = w u L(u), u = Ai/(Bi+Ai), with L and H fitted pieces; 'cancelfree_safe'
        returns Ao - ceil(delta Ao) so that the circuit never pays more than the exact amount on the
        validation set (delta = CF_DELTA_NUM / 2^64).

W2  Uniswap v3 sqrtPriceX96 = sqrt(1.0001^tick) * 2^96, tick in [-887272, 887272].
    Circuit input: tick (integer).  Output: y (integer, scale 96) and, for 'ours', guard
    (scale 96 + g_out, unrounded).
    'ours'  x = tick * ln(1.0001)/2 as mulc(tick, round(ln(1.0001)/2 * 2^110)) (scale 110), then
            exp_rr_core(f_in=110, f_out=96) with pwp inner; the final step rounds UP (ceil), as
            TickMath does for its final >>32 (we have no Q128 fraction at scale 96, so the rounding
            is applied to the guard-scale value).
    'port'  the TickMath bit-product algorithm at Q96: start ratio 2^96, for each of the 20 bits of
            |tick| one multiplication by a Q96 constant (Q128 constant >> 32) and trunc(96); for
            tick >= 0 the reciprocal floor(2^192 / r) by long division (div_pow2_core).
            A direct Q128 port needs 2^256 products, which exceed the BN254 field (2^254); the Q96
            port keeps every product below 2^192.
"""
from __future__ import annotations

import math
from fractions import Fraction

import mpmath
from mpmath import mpf

from . import defi_refs as dr
from .ir import Circuit, bitlen
from .methods import (_xrange, div_core, div_pow2_core, exp_rr_core, ln_rr_core, lut_core, pwp_core, sqrt_core,
                      sym_fold_core)

W1_B_LO = 10**18
W1_B_HI = 10**27
W1_AI_LO = 1
W1_AI_HI = 3 * 10**26  # floor(0.3 * 10^27)
W1_F = 64
W1_LN_DOM = (0.75, 1.0)  # b = Bi/(Bi+Ai) lies in [1/1.3, 1) = [0.769, 1) when Ai <= 0.3 Bi
W1_EXP_MARGIN = 2.0 ** -40  # slack around the exp domain for the quantized ln output

UNI_F_IN = 110
UNI_F_OUT = 96
UNI_TICK_MIN = -887272
UNI_TICK_MAX = 887272


def _nint(v) -> int:
    with mpmath.workdps(60):
        return int(mpmath.nint(mpmath.mpf(v)))


def exp_domain_for_weight(w: Fraction) -> tuple[float, float]:
    """Domain of exp(w * ln b) for b in [1/1.3, 1]: [w ln(1/1.3), 0] with a small margin."""
    with mpmath.workdps(60):
        lo = mpf(w.numerator) / w.denominator * mpmath.log(mpf(10) / 13)
    return (float(lo) - W1_EXP_MARGIN, W1_EXP_MARGIN)


def _scale_by_ratio(c: Circuit, L, wi: int, wo: int):
    """w * L for w = wi / wo: mulc by wi, then trunc by log2(wo) (wo must be a power of two)."""
    num = c.mulc(L, wi)
    if wo == 1:
        return num
    if wo & (wo - 1):
        raise ValueError("pool weight denominator must be a power of two")
    return c.trunc(num, wo.bit_length() - 1)


def balancer_out_given_in(variant: str, wi: int = 1, wo: int = 1, *, ln_s: int = 0, ln_d: int = 0,
                          exp_s: int = 0, exp_d: int = 0, lut_s: int = 12, mode: str = "lazy",
                          g: int = 8, f: int = W1_F) -> Circuit:
    """W1 circuit. ln_s/ln_d and exp_s/exp_d configure the pwp pieces ('adaptive' and 'generic_rr');
    lut_s configures the 'lut' variant. Inputs Bi, Bo, Ai; output Ao (see module docstring)."""
    if variant not in ("adaptive", "generic_rr", "lut"):
        raise ValueError(f"unknown variant {variant}")
    c = Circuit(f"W1_balancer_{variant}_w{wi}-{wo}_f{f}")
    c.meta = dict(
        workload="W1", variant=variant, wi=wi, wo=wo, f=f, mode=mode, g=g,
        ln=dict(s=ln_s, d=ln_d) if variant != "lut" else dict(lut_s=lut_s),
        exp=dict(s=exp_s, d=exp_d) if variant != "lut" else dict(lut_s=lut_s),
        inputs={
            "Bi": f"input balance (wei), integer in [{W1_B_LO}, {W1_B_HI}]",
            "Bo": f"output balance (wei), integer in [{W1_B_LO}, {W1_B_HI}]",
            "Ai": f"amount in (wei), integer in [{W1_AI_LO}, {W1_AI_HI}]; Ai <= 0.3 Bi enforced in-circuit",
        },
        output="Ao = trunc(Bo * (2^f - pow) / 2^f), integer wei, pow = (Bi/(Bi+Ai))^(wi/wo) at scale f",
    )
    Bi = c.input("Bi", W1_B_LO, W1_B_HI)
    Bo = c.input("Bo", W1_B_LO, W1_B_HI)
    Ai = c.input("Ai", W1_AI_LO, W1_AI_HI)
    # MAX_IN_RATIO: Ai <= 3/10 Bi  <=>  3 Bi - 10 Ai >= 0
    c.range_check(c.lin([(3, Bi), (-10, Ai)], 0), bitlen(3 * W1_B_HI))
    D = c.add(Bi, Ai)
    b = div_core(c, Bi, D, f)  # floor(Bi 2^f / (Bi+Ai)) in [0.769 2^f, 2^f)
    b = c.range_assert(b, _nint(mpf(3) / 4 * mpf(2) ** f), (1 << f) - 1)
    if variant == "adaptive":
        L = pwp_core(c, b, "ln", W1_LN_DOM, f, f, ln_s, ln_d, mode, g)
    elif variant == "generic_rr":
        L = ln_rr_core(c, b, f, f, inner="pwp", g=g, mode=mode, s=ln_s, d=ln_d)
    else:
        L = lut_core(c, b, "ln", W1_LN_DOM, f, f, lut_s)
    WL = _scale_by_ratio(c, L, wi, wo)
    xdom = exp_domain_for_weight(Fraction(wi, wo))
    if variant == "adaptive":
        E = pwp_core(c, WL, "exp", xdom, f, f, exp_s, exp_d, mode, g)
    elif variant == "generic_rr":
        E = exp_rr_core(c, WL, f, f, inner="pwp", g=g, mode=mode, s=exp_s, d=exp_d)
    else:
        E = lut_core(c, WL, "exp", xdom, f, f, lut_s)
    comp = c.lin([(-1, E)], 1 << f)  # 1 - pow at scale f
    Ao = c.trunc(c.mul(Bo, comp), f)
    c.output("Ao", Ao)
    return c


# ---------------------------------------------------------------------------------------------
# W2 Uniswap v3
# ---------------------------------------------------------------------------------------------

def _ln_1_0001_half_scaled(S: int) -> int:
    with mpmath.workdps(60):
        return _nint(mpmath.log(mpf("1.0001")) / 2 * mpf(2) ** S)


UNI_GUARD_BITS = 64  # fractional bits of the reported guard value (relative precision ~2^-90 for small y)


def uniswap_ours(s: int, d: int, mode: str = "naive", g: int = 8, g_out: int = 16,
                 guard_bits: int = UNI_GUARD_BITS) -> Circuit:
    """W2 'ours': exp_rr_core at f_in = 110 and f_out = 96 with a pwp inner (s, d).

    Lazy rescaling is not usable here: the reduced input has scale 118, so lazy truncation lets the
    Horner scale grow past the field (naive keeps every coefficient at scale 96 + g_out + g)."""
    c = Circuit(f"W2_uniswap_ours_s{s}_d{d}_{mode}")
    c.meta = dict(workload="W2", variant="ours", s=s, d=d, mode=mode, g=g, g_out=g_out,
                  guard_bits=guard_bits,
                  inputs={"tick": f"integer in [{UNI_TICK_MIN}, {UNI_TICK_MAX}]"},
                  output="y = ceil(sqrt(1.0001^tick) 2^96) (integer); guard = floor(sqrt(...) 2^(96+guard_bits))")
    tick = c.input("tick", UNI_TICK_MIN, UNI_TICK_MAX)
    X = c.mulc(tick, _ln_1_0001_half_scaled(UNI_F_IN))  # x = tick ln(1.0001)/2 at scale 110
    y, guard = exp_rr_core(c, X, UNI_F_IN, UNI_F_OUT, inner="pwp", s=s, d=d, mode=mode, g=g,
                           g_out=g_out, round_up=True, return_guard=True, guard_bits=guard_bits)
    c.output("y", y)
    c.output("guard", guard)
    return c


def _q96_constants() -> list[int]:
    """Q96 multipliers for bits 0..19 of |tick| (bit 0: odd start constant, bits 1..19: Q128 >> 32)."""
    consts = [dr._TICK_RATIO_START_ODD >> 32]
    for _mask, c128 in dr._TICK_BIT_CONSTANTS:
        consts.append(c128 >> 32)
    assert len(consts) == 20
    return consts


def uniswap_port() -> Circuit:
    """W2 'port': TickMath bit-product algorithm at Q96 (see module docstring)."""
    c = Circuit("W2_uniswap_port_q96")
    c.meta = dict(workload="W2", variant="port", inputs={"tick": f"integer in [{UNI_TICK_MIN}, {UNI_TICK_MAX}]"},
                  output="y = TickMath at Q96 (floor per step), integer scale 96")
    tick = c.input("tick", UNI_TICK_MIN, UNI_TICK_MAX)
    sh = c.addc(tick, 1 << 20)  # in [0, 2^21)
    hi, low = c.split(sh, 20)  # hi = [tick >= 0], low = tick (tick >= 0) or tick + 2^20 (tick < 0)
    m = c.mul(hi, c.addc(c.mulc(low, 2), -(1 << 20)))
    absT = c.range_assert(c.add(c.lin([(-1, low)], 1 << 20), m), 0, -UNI_TICK_MIN)
    ahi, alo = c.split(absT, 10)
    bitsA = c.bits(alo, 10) + c.bits(ahi, 10)  # bit i of |tick|, i = 0..19
    r = c.const(1 << 96)
    for i, ci in enumerate(_q96_constants()):
        fac = c.addc(c.mulc(bitsA[i], ci - (1 << 96)), 1 << 96)  # ci if bit set else 1 (Q96)
        r = c.trunc(c.mul(r, fac), 96)
    r = c.range_assert(r, 1 << 31, 1 << 96)  # sqrt(1.0001^-887272) 2^96 ~ 2^32
    inv = div_pow2_core(c, r, 192)  # 2^96 * 2^96 / r  (the tick > 0 reciprocal)
    y = c.add(r, c.mul(hi, c.sub(inv, r)))
    c.output("y", y)
    return c


# ---------------------------------------------------------------------------------------------
# W1 cancellation-free variants ('cancelfree', 'cancelfree_safe')
# ---------------------------------------------------------------------------------------------
#
# With u = Ai/(Bi+Ai) = 1 - b and v = -w ln b = w * ln(1 + Ai/Bi):
#     ln b = -u L(u),            L(u) = -ln(1-u)/u          (L(0) = 1, L in [1, 1.137] on [0, 3/13])
#     1 - b^w = 1 - e^{-v} = v H(v),   H(v) = (1 - e^{-v})/v  (H(0) = 1, H in [e^{-1.05}, 1] for w <= 4)
#     Ao = floor(Bo v H(v)).
# No subtraction of two nearly equal quantities appears anywhere: every operation is a product of
# values that carry their own relative precision. u is computed at scale CF_FU = 100 because the smallest
# u is about 2^-90 (Ai = 1, Bi = 1e27); at scale 64 it would be rounded to zero. The absolute error of u
# and v is then 2^-100, which moves Ao by less than 0.01 wei even at Bo = 1e27 and w = 4.

CF_FU = 100  # scale of u and v
CF_FL = 64  # scale of L(u)
CF_FH = 64  # scale of H(v)
CF_U_HI = 3.0 / 13.0  # u = 0.3 / 1.3 at MAX_IN_RATIO
CF_DOM_MARGIN = 2.0 ** -40  # slack on the fitted domains (covers the floor and the quantized L)
CF_TARGET = 2.0 ** -56  # target absolute error of L and H (both are O(1), so mixed == absolute)
CF_DELTA_BITS = 64  # safe variant: delta is stored as ceil(delta 2^64) / 2^64


def L_ref(u):
    """L(u) = -ln(1-u)/u with L(0) = 1 (mpmath, 60 digits)."""
    with mpmath.workdps(60):
        u = mpf(u)
        if u == 0:
            return mpf(1)
        return -mpmath.log1p(-u) / u


def H_ref(v):
    """H(v) = (1 - e^{-v})/v with H(0) = 1 (mpmath, 60 digits)."""
    with mpmath.workdps(60):
        v = mpf(v)
        if v == 0:
            return mpf(1)
        return -mpmath.expm1(-v) / v


def cf_L_domain() -> tuple[float, float]:
    return (0.0, CF_U_HI + CF_DOM_MARGIN)


def cf_H_domain(w: Fraction) -> tuple[float, float]:
    """v = w ln(1 + Ai/Bi) lies in [0, w ln(1.3)] when Ai <= 0.3 Bi."""
    with mpmath.workdps(60):
        hi = mpf(w.numerator) / w.denominator * mpmath.log(mpf(13) / 10)
    return (0.0, float(hi) + CF_DOM_MARGIN)


def cancelfree_core(c: Circuit, Ai, D, Bo, wi: int, wo: int, L_cfg: tuple[int, int],
                    H_cfg: tuple[int, int], mode: str = "lazy", g: int = 8,
                    delta_num: int | None = None):
    """Ao = floor(Bo v H(v)) with v = (wi/wo) u L(u), u = Ai / (Bi + Ai) (see the block comment).

    D = Bi + Ai (node). delta_num (optional) selects the safe variant: Ao_safe = Ao - ceil(delta Ao),
    delta = delta_num / 2^CF_DELTA_BITS."""
    if wo & (wo - 1):
        raise ValueError("pool weight denominator must be a power of two")
    log_wo = wo.bit_length() - 1
    U = div_core(c, Ai, D, CF_FU)  # floor(u 2^110), u in (0, 3/13]
    Ls, Ld = L_cfg
    Lnode = pwp_core(c, U, L_ref, cf_L_domain(), CF_FU, CF_FL, Ls, Ld, mode, g)  # L(u) at scale 64
    prod = c.mul(U, Lnode)  # u L(u) at scale 110 + 64
    V = c.trunc(c.mulc(prod, wi), CF_FL + log_wo)  # v = w u L(u) at scale 110
    Hs, Hd = H_cfg
    H = pwp_core(c, V, H_ref, cf_H_domain(Fraction(wi, wo)), CF_FU, CF_FH, Hs, Hd, mode, g)  # H(v) at 64
    Y = c.trunc(c.mul(V, H), CF_FH)  # v H(v) at scale 110
    Ao = c.trunc(c.mul(Bo, Y), CF_FU)  # floor(Bo v H(v)): integer wei
    if delta_num is None:
        return Ao
    t = c.lin([(delta_num, Ao)], (1 << CF_DELTA_BITS) - 1)
    m = c.trunc(t, CF_DELTA_BITS)  # ceil(delta Ao), delta = delta_num / 2^64 < 1
    return c.sub(Ao, m)


def balancer_cancelfree(wi: int, wo: int, *, L_cfg: tuple[int, int], H_cfg: tuple[int, int],
                        mode: str = "lazy", g: int = 8, delta_num: int | None = None) -> Circuit:
    """W1 'cancelfree' (delta_num None) or 'cancelfree_safe' (delta_num = ceil(delta 2^64)) circuit.

    Inputs Bi, Bo, Ai as in balancer_out_given_in; output Ao (integer wei)."""
    variant = "cancelfree" if delta_num is None else "cancelfree_safe"
    c = Circuit(f"W1_balancer_{variant}_w{wi}-{wo}")
    c.meta = dict(
        workload="W1", variant=variant, wi=wi, wo=wo, f=CF_FU, mode=mode, g=g,
        L=dict(s=L_cfg[0], d=L_cfg[1]), H=dict(s=H_cfg[0], d=H_cfg[1]),
        delta_num=delta_num, delta_bits=CF_DELTA_BITS if delta_num is not None else None,
        inputs={
            "Bi": f"input balance (wei), integer in [{W1_B_LO}, {W1_B_HI}]",
            "Bo": f"output balance (wei), integer in [{W1_B_LO}, {W1_B_HI}]",
            "Ai": f"amount in (wei), integer in [{W1_AI_LO}, {W1_AI_HI}]; Ai <= 0.3 Bi enforced in-circuit",
        },
        output="Ao = floor(Bo v H(v)), v = w ln(1 + Ai/Bi)" + (
            "; safe: Ao - ceil(delta Ao)" if delta_num is not None else ""),
    )
    Bi = c.input("Bi", W1_B_LO, W1_B_HI)
    Bo = c.input("Bo", W1_B_LO, W1_B_HI)
    Ai = c.input("Ai", W1_AI_LO, W1_AI_HI)
    c.range_check(c.lin([(3, Bi), (-10, Ai)], 0), bitlen(3 * W1_B_HI))
    D = c.add(Bi, Ai)
    Ao = cancelfree_core(c, Ai, D, Bo, wi, wo, L_cfg, H_cfg, mode, g, delta_num)
    c.output("Ao", Ao)
    return c

# Recorded configurations of the cancel-free variants (chosen by bench/workload_eval.py --only-cancelfree,
# see results/workload_cancelfree_search.csv). None until the first run has been recorded.
CF_L_CFG: tuple[int, int] | None = (6, 5)
CF_H_CFG: dict[str, tuple[int, int] | None] = {"50/50": (5, 5), "80/20": (7, 5), "20/80 (w=0.25)": (3, 5)}
CF_DELTA_NUM: int | None = 18447  # delta = 18447 / 2^64 ~ 1.00004e-15 = 4 x max rel err on validation


# ---------------------------------------------------------------------------------------------
# W3 Black-Scholes call price (scale f = 48)
# ---------------------------------------------------------------------------------------------
#
#   C = S Phi(d1) - K e^{-rT} Phi(d2),  d1 = (ln(S/K) + (r + sigma^2/2) T) / (sigma sqrt T),  d2 = d1 - sigma sqrt T.
#
# Inputs (private integers): S, K in [1, 10^6] (price units, not scaled); sigma in [0.2, 2], T in [7/365, 1],
# r in [0, 0.1] at scale W3_F. Output C (scale W3_F, price units): C_X = C 2^48, may be slightly negative
# (the approximation error); the circuit does not clamp it.
#
# In-circuit constraints: 0 <= 2S - K < 2^21 and 0 <= 2K - S < 2^21 (so 0.5 <= S/K <= 2).
#
# Bound on d (used to replace a clamp by a range check). With m = S/K, |ln m| <= ln 2, sigma sqrt T >= 0.2 sqrt(7/365)
# = 0.02770, (r + sigma^2/2) T >= 0, r/sigma <= 0.5, sqrt T <= 1:
#   d1 = ln m/(sigma sqrt T) + (r/sigma) sqrt T + (sigma sqrt T)/2 >= -ln2/0.0277 = -25.02  and
#   d1 <= ln2/0.0277 + 0.5 + 1 = 26.52, so |d1| < 27 and |d2| <= |d1| + sigma sqrt T < 29, hence |d| < 32.
# The circuit range-checks q = floor((num + 32 sT) 2^f / sT) in [0, 2^(f+6)) (d1 in [-32, 32)) and
# q - sT in [0, 2^(f+6)) (d2 in [-32, 32)); no clamp gadget is used.
#
# Sign handling. num = ln m + (r + sigma^2/2) T >= -ln2 > -0.7 and 32 sT >= 0.88, so num + 32 sT >= 0 and the
# division is by a positive divisor with a non-negative numerator (enforced by range_assert, lo = 0).
#
# Variants (differ only in the transcendental back-ends; sigma, sqrt, the division and the price assembly are shared):
#   adaptive      ln m by pwp on [0.5, 2]; exp(-rT) by pwp on [-0.1, 0]; Phi by sym_fold pwp on [0, 32)
#   generic_rr    ln by ln_rr_core (pwp inner); exp(-rT) by exp_rr_core (pwp inner); Phi as adaptive
#   lut_phi       as adaptive, Phi by a 2^10-entry lookup table inside the symmetric fold
#   logistic_phi  as adaptive, Phi(x) replaced by the logistic 1/(1 + exp(-1.702 x)) (the approximation error
#                 of this shortcut dominates; the piece itself is fitted to the logistic with the same target)
W3_F = 48
W3_S_LO, W3_S_HI = 1, 10**6
W3_RATIO_BITS = 21  # 2S - K and 2K - S are < 2^21 (both bounded by 2 * 10^6)
W3_PHI_A = 32.0
W3_ACC_TARGET = 2.0 ** -40
W3_LOGISTIC_K = 1.702
W3_VARIANTS = ("adaptive", "generic_rr", "lut_phi", "logistic_phi")


def _fq(num, den=1) -> int:
    """round((num/den) * 2^W3_F) with 60-digit arithmetic."""
    with mpmath.workdps(60):
        return _nint(mpf(num) / den * mpf(2) ** W3_F)


W3_SIG_LO, W3_SIG_HI = _fq(1, 5), _fq(2)  # 0.2, 2.0
W3_T_LO, W3_T_HI = _fq(7, 365), _fq(1)
W3_R_LO, W3_R_HI = 0, _fq(1, 10)  # 0.1
W3_LN_DOM = (0.5, 2.0 + 2.0 ** -40)  # m = S/K in [0.5, 2] (top margin so that the domain covers m = 2)
W3_EXP_DOM = (-0.1, 2.0 ** -40)  # argument -rT in [-0.1, 0]
W3_PHI_DOM = (-W3_PHI_A, W3_PHI_A)


def phi_ref(x):
    """Standard normal cdf (mpmath, 60 digits)."""
    with mpmath.workdps(60):
        x = mpf(x)
        return (1 + mpmath.erf(x / mpmath.sqrt(2))) / 2


def logistic_ref(x):
    """Logistic shortcut for Phi: 1/(1 + exp(-1.702 x))."""
    with mpmath.workdps(60):
        return 1 / (1 + mpmath.exp(-mpf(W3_LOGISTIC_K) * mpf(x)))


def bs_reference(S: int, K: int, sig: int, T: int, r: int) -> mpf:
    """Exact Black-Scholes call price on the exact real inputs (S, K integers; sig, T, r = X / 2^W3_F), dps 50."""
    with mpmath.workdps(50):
        Sm, Km = mpf(S), mpf(K)
        sg = mpf(sig) / mpf(2) ** W3_F
        Tm = mpf(T) / mpf(2) ** W3_F
        rm = mpf(r) / mpf(2) ** W3_F
        sT = sg * mpmath.sqrt(Tm)
        d1 = (mpmath.log(Sm / Km) + (rm + sg ** 2 / 2) * Tm) / sT
        d2 = d1 - sT
        Phi = lambda x: (1 + mpmath.erf(x / mpmath.sqrt(2))) / 2  # noqa: E731
        return Sm * Phi(d1) - Km * mpmath.exp(-rm * Tm) * Phi(d2)


def bs_circuit(variant: str, *, ln=(5, 5), exp=(6, 4), phi=(5, 4), lut_s: int = 10, mode: str = "lazy",
               g: int = 8) -> Circuit:
    """W3 Black-Scholes call. ln, exp, phi are (s, d) of the pwp pieces (exp: s = 0 gives a global polynomial).
    Inputs S, K (integers in [1, 10^6]), sigma, T, r (scale W3_F); output C (scale W3_F, signed)."""
    if variant not in W3_VARIANTS:
        raise ValueError(f"unknown W3 variant {variant}")
    f = W3_F
    c = Circuit(f"W3_blackscholes_{variant}")
    c.meta = dict(
        workload="W3", variant=variant, f=f, mode=mode, g=g, ln=dict(s=ln[0], d=ln[1]), exp=dict(s=exp[0], d=exp[1]),
        phi=dict(s=phi[0], d=phi[1]) if variant != "lut_phi" else dict(lut_s=lut_s),
        inputs={"S": "spot, integer in [1, 10^6]", "K": "strike, integer in [1, 10^6]",
                "sigma": f"scale {f}, in [0.2, 2]", "T": f"scale {f}, in [7/365, 1]", "r": f"scale {f}, in [0, 0.1]"},
        output=f"C = S Phi(d1) - K exp(-rT) Phi(d2), scale {f} (price units times 2^{f})",
    )
    S = c.input("S", W3_S_LO, W3_S_HI)
    K = c.input("K", W3_S_LO, W3_S_HI)
    sig = c.input("sigma", W3_SIG_LO, W3_SIG_HI)
    T = c.input("T", W3_T_LO, W3_T_HI)
    r = c.input("r", W3_R_LO, W3_R_HI)
    # 0.5 <= S/K <= 2
    c.range_check(c.lin([(2, S), (-1, K)], 0), W3_RATIO_BITS)
    c.range_check(c.lin([(2, K), (-1, S)], 0), W3_RATIO_BITS)
    # m = S/K at scale f, tight interval [0.5, 2]
    m = div_core(c, S, K, f)
    lnlo, lnhi = _xrange(W3_LN_DOM, f)
    m = c.range_assert(m, lnlo, lnhi - 1)
    if variant == "generic_rr":
        L = ln_rr_core(c, m, f, f, inner="pwp", g=g, mode=mode, s=ln[0], d=ln[1])
    else:
        L = pwp_core(c, m, "ln", W3_LN_DOM, f, f, ln[0], ln[1], mode, g)
    # exp(-rT)
    rT = c.trunc(c.mul(r, T), f)
    nrT = c.mulc(rT, -1)
    if variant == "generic_rr":
        disc = exp_rr_core(c, nrT, f, f, inner="pwp", g=g, mode=mode, s=exp[0], d=exp[1])
    else:
        disc = pwp_core(c, nrT, "exp", W3_EXP_DOM, f, f, exp[0], exp[1], mode, g)
    # sigma sqrt T, d1, d2
    sq = sqrt_core(c, T, f, f, method="hint")  # sqrt(T) at scale f (exact floor)
    sT = c.trunc(c.mul(sig, sq), f)  # sigma sqrt T
    half = c.trunc(c.mul(sig, sig), f + 1)  # sigma^2 / 2 at scale f
    drift = c.add(r, half)
    dT = c.trunc(c.mul(drift, T), f)  # (r + sigma^2/2) T
    num = c.add(L, dT)
    Nn0 = c.add(num, c.mulc(sT, 32))  # num + 32 sigma sqrt T >= 0
    Nn = c.range_assert(Nn0, 0, Nn0.hi)
    q0 = div_core(c, Nn, sT, f)  # floor((num/sT + 32) 2^f)
    qb = 1 << (f + 6)  # [0, 2^(f+6)) <=> d in [-32, 32)
    q = c.range_assert(q0, 0, qb - 1)
    H = 32 << f
    d1 = c.addc(q, -H)
    t2 = c.range_assert(c.sub(q, sT), 0, qb - 1)  # d2 + 32 in [0, 64)
    d2 = c.addc(t2, -H)
    # Phi(d1), Phi(d2)
    if variant == "lut_phi":
        P1 = sym_fold_core(c, d1, phi_ref, W3_PHI_A, f, lut_s, 0, mode, g, inner="lut")
        P2 = sym_fold_core(c, d2, phi_ref, W3_PHI_A, f, lut_s, 0, mode, g, inner="lut")
    else:
        fn = logistic_ref if variant == "logistic_phi" else phi_ref
        P1 = sym_fold_core(c, d1, fn, W3_PHI_A, f, phi[0], phi[1], mode, g)
        P2 = sym_fold_core(c, d2, fn, W3_PHI_A, f, phi[0], phi[1], mode, g)
    # price
    term1 = c.mul(S, P1)  # scale f
    term2 = c.trunc(c.mul(c.mul(K, disc), P2), f)  # K e^{-rT} Phi(d2) at scale f
    C = c.sub(term1, term2)
    c.output("C", C)
    return c


def bs_draw(rng) -> dict:
    """One random W3 input (integers): K uniform in [1, 10^6], S = K * U[0.5, 2] rounded (resampled until S in
    [1, 10^6] and 0.5 <= S/K <= 2 exactly); sigma, T, r uniform on the fixed-point grid of their ranges."""
    K = rng.randint(W3_S_LO, W3_S_HI)
    while True:
        S = round(K * rng.uniform(0.5, 2.0))
        if W3_S_LO <= S <= W3_S_HI and 2 * S - K >= 0 and 2 * K - S >= 0:
            break
    return dict(S=S, K=K, sigma=rng.randint(W3_SIG_LO, W3_SIG_HI), T=rng.randint(W3_T_LO, W3_T_HI),
                r=rng.randint(W3_R_LO, W3_R_HI))


def bs_edge_cases() -> list[dict]:
    """Corners of the domain box (feasible integer (S, K) pairs x sigma, T, r extremes), ATM points, and
    min T with min sigma (included in the corners)."""
    sk = [(2, 1), (1, 2), (500000, 1000000), (1000000, 500000), (1, 1), (10**6, 10**6)]
    out = []
    for S, K in sk:
        for sig in (W3_SIG_LO, W3_SIG_HI):
            for T in (W3_T_LO, W3_T_HI):
                for r in (W3_R_LO, W3_R_HI):
                    out.append(dict(S=S, K=K, sigma=sig, T=T, r=r))
    for S in (1, 2, 10**6):
        for sig in (W3_SIG_LO, _fq(1), W3_SIG_HI):
            for T in (W3_T_LO, W3_T_HI):
                for r in (W3_R_LO, W3_R_HI):
                    out.append(dict(S=S, K=S, sigma=sig, T=T, r=r))
    return out
