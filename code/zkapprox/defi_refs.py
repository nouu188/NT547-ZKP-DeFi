"""Bit-exact Python reference ports of two on-chain DeFi math libraries, plus mpmath oracles.

Ported sources (pinned commits, fetched with curl on 2026-12-03):

1. Uniswap v3 core, TickMath.sol
   https://raw.githubusercontent.com/Uniswap/v3-core/5ea68a77cb541c6b3812df783be71ba8c081e25f/contracts/libraries/TickMath.sol
   (commit 5ea68a77cb541c6b3812df783be71ba8c081e25f, pragma >=0.5.0 <0.8.0)
   Ported: getSqrtRatioAtTick, getTickAtSqrtRatio, and the MIN/MAX constants.

2. Balancer v2 monorepo, commit e91a2b643a49856f51a648d175667c1b48cf3377
   - pkg/solidity-utils/contracts/math/LogExpMath.sol   (pragma ^0.7.0)
     https://raw.githubusercontent.com/balancer/balancer-v2-monorepo/e91a2b643a49856f51a648d175667c1b48cf3377/pkg/solidity-utils/contracts/math/LogExpMath.sol
   - pkg/solidity-utils/contracts/math/FixedPoint.sol
     https://raw.githubusercontent.com/balancer/balancer-v2-monorepo/e91a2b643a49856f51a648d175667c1b48cf3377/pkg/solidity-utils/contracts/math/FixedPoint.sol
   - pkg/pool-weighted/contracts/WeightedMath.sol
     https://raw.githubusercontent.com/balancer/balancer-v2-monorepo/e91a2b643a49856f51a648d175667c1b48cf3377/pkg/pool-weighted/contracts/WeightedMath.sol
   Ported: LogExpMath.{pow, exp, ln, log}, FixedPoint.{add, sub, mulDown, mulUp,
   divDown, divUp, powDown, powUp, complement}, WeightedMath._calcOutGivenIn.

Semantics notes:
- Solidity 0.7 has no checked arithmetic. TickMath's uint256 products are bounded
  (both factors < 2^128), so they never wrap. Balancer FixedPoint raises on uint256
  overflow because its source checks with explicit _require.
- Signed int256 `/` and `%` truncate toward zero (not Python floor semantics). All
  signed divisions in the LogExpMath port go through _sdiv / _smod.
- Signed int256 products are wrapped to 256 bits with _wrap256 before the division
  that follows them, matching the 0.7 compiler.
- Out-of-range inputs raise ValueError (Solidity `require` reverts).

Exact oracles (mpmath, 80 decimal digits):
- sqrt_price_x96_exact(tick)           = sqrt(1.0001^tick) * 2^96
- calc_out_given_in_exact(Bi,wi,Bo,wo,Ai) = Bo * (1 - (Bi/(Bi+Ai))^(wi/wo))
"""

from __future__ import annotations

import mpmath

mpmath.mp.dps = 80

# ---------------------------------------------------------------------------
# Common integer helpers
# ---------------------------------------------------------------------------

_U256 = (1 << 256) - 1
_U256_MOD = 1 << 256
_I256_MOD = 1 << 256
_I256_HALF = 1 << 255


def _wrap256(v: int) -> int:
    """Two's-complement wrap of v into the int256 range (Solidity 0.7 unchecked)."""
    return ((v + _I256_HALF) % _I256_MOD) - _I256_HALF


def _sdiv(a: int, b: int) -> int:
    """Solidity int256 division: truncates toward zero."""
    if b == 0:
        raise ZeroDivisionError("int256 division by zero")
    q = abs(a) // abs(b)
    return q if (a >= 0) == (b > 0) else -q


def _smod(a: int, b: int) -> int:
    """Solidity int256 modulo: result has the sign of the dividend."""
    return a - b * _sdiv(a, b)


def _u256_checked(v: int) -> int:
    """Revert (raise) when a uint256 operation would overflow, as FixedPoint's _require does."""
    if v < 0 or v > _U256:
        raise OverflowError("uint256 overflow")
    return v


# ---------------------------------------------------------------------------
# 1. Uniswap v3 TickMath
# ---------------------------------------------------------------------------

MIN_TICK = -887272
MAX_TICK = -MIN_TICK
MIN_SQRT_RATIO = 4295128739
MAX_SQRT_RATIO = 1461446703485210103287273052203988822378723970342

_TICK_RATIO_START_ODD = 0xFFFCB933BD6FAD37AA2D162D1A594001
_TICK_RATIO_START_EVEN = 0x100000000000000000000000000000000  # 2^128

# (bit mask, Q128 constant) for each bit of |tick|, in source order.
_TICK_BIT_CONSTANTS = (
    (0x2, 0xFFF97272373D413259A46990580E213A),
    (0x4, 0xFFF2E50F5F656932EF12357CF3C7FDCC),
    (0x8, 0xFFE5CACA7E10E4E61C3624EAA0941CD0),
    (0x10, 0xFFCB9843D60F6159C9DB58835C926644),
    (0x20, 0xFF973B41FA98C081472E6896DFB254C0),
    (0x40, 0xFF2EA16466C96A3843EC78B326B52861),
    (0x80, 0xFE5DEE046A99A2A811C461F1969C3053),
    (0x100, 0xFCBE86C7900A88AEDCFFC83B479AA3A4),
    (0x200, 0xF987A7253AC413176F2B074CF7815E54),
    (0x400, 0xF3392B0822B70005940C7A398E4B70F3),
    (0x800, 0xE7159475A2C29B7443B29C7FA6E889D9),
    (0x1000, 0xD097F3BDFD2022B8845AD8F792AA5825),
    (0x2000, 0xA9F746462D870FDF8A65DC1F90E061E5),
    (0x4000, 0x70D869A156D2A1B890BB3DF62BAF32F7),
    (0x8000, 0x31BE135F97D08FD981231505542FCFA6),
    (0x10000, 0x9AA508B5B7A84E1C677DE54F3E99BC9),
    (0x20000, 0x5D6AF8DEDB81196699C329225EE604),
    (0x40000, 0x2216E584F5FA1EA926041BEDFE98),
    (0x80000, 0x48A170391F7DC42444E8FA2),
)

_TICK_LOG_CONST_1 = 255738958999603826347141
_TICK_LOG_OFFSET_LOW = 3402992956809132418596140100660247210
_TICK_LOG_OFFSET_HI = 291339464771989622907027621153398088495


def _int24(v: int) -> int:
    """Solidity int24 cast (truncating, two's complement)."""
    v &= (1 << 24) - 1
    return v - (1 << 24) if v >= (1 << 23) else v


def get_sqrt_ratio_at_tick(tick: int) -> int:
    """TickMath.getSqrtRatioAtTick: returns sqrt(1.0001^tick) * 2^96 as a uint160 (Q64.96)."""
    if not (-(1 << 23) <= tick < (1 << 23)):
        raise ValueError("tick does not fit int24")
    abs_tick = -tick if tick < 0 else tick
    if abs_tick > MAX_TICK:
        raise ValueError("T")  # require(absTick <= uint256(MAX_TICK), 'T')

    ratio = _TICK_RATIO_START_ODD if (abs_tick & 0x1) else _TICK_RATIO_START_EVEN
    for mask, const in _TICK_BIT_CONSTANTS:
        if abs_tick & mask:
            # ratio < 2^128 and const < 2^128, so the product fits in uint256: no wrap.
            ratio = (ratio * const) >> 128

    if tick > 0:
        ratio = _U256 // ratio

    # Q128.128 -> Q128.96, rounding up. The source notes the result always fits uint160.
    out = (ratio >> 32) + (0 if ratio % (1 << 32) == 0 else 1)
    return out & ((1 << 160) - 1)


def get_tick_at_sqrt_ratio(sqrt_price_x96: int) -> int:
    """TickMath.getTickAtSqrtRatio: greatest tick t with getSqrtRatioAtTick(t) <= sqrt_price_x96."""
    if not (MIN_SQRT_RATIO <= sqrt_price_x96 < MAX_SQRT_RATIO):
        raise ValueError("R")  # require(sqrtPriceX96 >= MIN && < MAX, 'R')

    ratio = sqrt_price_x96 << 32
    r = ratio
    msb = 0

    # Binary search for the most significant bit (the assembly blocks, in order).
    for threshold_bits, shift in ((128, 7), (64, 6), (32, 5), (16, 4), (8, 3), (4, 2), (2, 1)):
        f = (1 << shift) if r > ((1 << threshold_bits) - 1) else 0
        msb |= f
        r >>= f
    f = 1 if r > 0x1 else 0
    msb |= f

    if msb >= 128:
        r = ratio >> (msb - 127)
    else:
        r = ratio << (127 - msb)

    log_2 = (msb - 128) << 64
    # 14 fractional bits of log2, from bit 63 down to bit 50.
    for bit in range(63, 49, -1):
        r = (r * r) >> 127
        f = r >> 128
        log_2 |= f << bit
        r >>= f

    log_sqrt10001 = log_2 * _TICK_LOG_CONST_1  # 128.128 number
    tick_low = _int24((log_sqrt10001 - _TICK_LOG_OFFSET_LOW) >> 128)
    tick_hi = _int24((log_sqrt10001 + _TICK_LOG_OFFSET_HI) >> 128)

    if tick_low == tick_hi:
        return tick_low
    return tick_hi if get_sqrt_ratio_at_tick(tick_hi) <= sqrt_price_x96 else tick_low


def sqrt_price_x96_exact(tick: int) -> mpmath.mpf:
    """Exact (mpmath, 80 digits) value of sqrt(1.0001^tick) * 2^96."""
    t = mpmath.mpf(tick)
    return mpmath.sqrt(mpmath.power(mpmath.mpf("1.0001"), t)) * mpmath.power(2, 96)


# ---------------------------------------------------------------------------
# 2. Balancer v2 LogExpMath (18-decimal fixed point, internal 20/36 decimals)
# ---------------------------------------------------------------------------

ONE_18 = 10**18
ONE_20 = 10**20
ONE_36 = 10**36
MAX_NATURAL_EXPONENT = 130 * 10**18
MIN_NATURAL_EXPONENT = -41 * 10**18
LN_36_LOWER_BOUND = ONE_18 - 10**17
LN_36_UPPER_BOUND = ONE_18 + 10**17
MILD_EXPONENT_BOUND = (1 << 254) // ONE_20

X0 = 128000000000000000000  # 2^7
A0 = 38877084059945950922200000000000000000000000000000000000  # e^(x0), no decimals
X1 = 64000000000000000000  # 2^6
A1 = 6235149080811616882910000000  # e^(x1), no decimals
X2 = 3200000000000000000000  # 2^5
A2 = 7896296018268069516100000000000000  # e^(x2)
X3 = 1600000000000000000000  # 2^4
A3 = 888611052050787263676000000  # e^(x3)
X4 = 800000000000000000000  # 2^3
A4 = 298095798704172827474000  # e^(x4)
X5 = 400000000000000000000  # 2^2
A5 = 5459815003314423907810  # e^(x5)
X6 = 200000000000000000000  # 2^1
A6 = 738905609893065022723  # e^(x6)
X7 = 100000000000000000000  # 2^0
A7 = 271828182845904523536  # e^(x7)
X8 = 50000000000000000000  # 2^-1
A8 = 164872127070012814685  # e^(x8)
X9 = 25000000000000000000  # 2^-2
A9 = 128402541668774148407  # e^(x9)
X10 = 12500000000000000000  # 2^-3
A10 = 113314845306682631683  # e^(x10)
X11 = 6250000000000000000  # 2^-4
A11 = 106449445891785942956  # e^(x11)


def _ln_36(x: int) -> int:
    x = _wrap256(x * ONE_18)
    z = _sdiv(_wrap256((x - ONE_36) * ONE_36), x + ONE_36)
    z_squared = _sdiv(_wrap256(z * z), ONE_36)
    num = z
    series = num
    for divisor in (3, 5, 7, 9, 11, 13, 15):
        num = _sdiv(_wrap256(num * z_squared), ONE_36)
        series += _sdiv(num, divisor)
    return series * 2


def _ln(a: int) -> int:
    if a < ONE_18:
        return -_ln(_sdiv(ONE_18 * ONE_18, a))

    total = 0
    if a >= A0 * ONE_18:
        a = _sdiv(a, A0)  # integer, not fixed point division
        total += X0
    if a >= A1 * ONE_18:
        a = _sdiv(a, A1)
        total += X1

    total *= 100
    a *= 100

    for ai, xi in (
        (A2, X2), (A3, X3), (A4, X4), (A5, X5), (A6, X6), (A7, X7),
        (A8, X8), (A9, X9), (A10, X10), (A11, X11),
    ):
        if a >= ai:
            a = _sdiv(_wrap256(a * ONE_20), ai)
            total += xi

    z = _sdiv(_wrap256((a - ONE_20) * ONE_20), a + ONE_20)
    z_squared = _sdiv(_wrap256(z * z), ONE_20)
    num = z
    series = num
    for divisor in (3, 5, 7, 9, 11):
        num = _sdiv(_wrap256(num * z_squared), ONE_20)
        series += _sdiv(num, divisor)
    series *= 2
    return _sdiv(total + series, 100)


def ln(a: int) -> int:
    """LogExpMath.ln(int256 a): natural log, 18-decimal fixed point."""
    if not a > 0:
        raise ValueError("OUT_OF_BOUNDS")
    if LN_36_LOWER_BOUND < a < LN_36_UPPER_BOUND:
        return _sdiv(_ln_36(a), ONE_18)
    return _ln(a)


def log(arg: int, base: int) -> int:
    """LogExpMath.log(arg, base): logarithm in an arbitrary base, 18-decimal fixed point."""
    if LN_36_LOWER_BOUND < base < LN_36_UPPER_BOUND:
        log_base = _ln_36(base)
    else:
        log_base = _ln(base) * ONE_18
    if LN_36_LOWER_BOUND < arg < LN_36_UPPER_BOUND:
        log_arg = _ln_36(arg)
    else:
        log_arg = _ln(arg) * ONE_18
    return _sdiv(_wrap256(log_arg * ONE_18), log_base)


def exp(x: int) -> int:
    """LogExpMath.exp(int256 x): e^x, 18-decimal fixed point."""
    if not (MIN_NATURAL_EXPONENT <= x <= MAX_NATURAL_EXPONENT):
        raise ValueError("INVALID_EXPONENT")
    if x < 0:
        return _sdiv(ONE_18 * ONE_18, exp(-x))

    if x >= X0:
        x -= X0
        first_an = A0
    elif x >= X1:
        x -= X1
        first_an = A1
    else:
        first_an = 1  # one with no decimal places

    x *= 100

    product = ONE_20
    for xi, ai in ((X2, A2), (X3, A3), (X4, A4), (X5, A5), (X6, A6), (X7, A7), (X8, A8), (X9, A9)):
        if x >= xi:
            x -= xi
            product = _sdiv(_wrap256(product * ai), ONE_20)

    series = ONE_20
    term = x
    series += term
    for n in range(2, 13):  # terms x^n / n!, n = 2..12
        term = _sdiv(_wrap256(term * x), ONE_20)
        term = _sdiv(term, n)
        series += term

    return _sdiv(_sdiv(_wrap256(product * series), ONE_20) * first_an, 100)


def pow_(x: int, y: int) -> int:
    """LogExpMath.pow(uint256 x, uint256 y): x^y, 18-decimal fixed point (uint256 result)."""
    if y == 0:
        return ONE_18
    if x == 0:
        return 0
    if x >> 255 != 0:
        raise ValueError("X_OUT_OF_BOUNDS")
    if not y < MILD_EXPONENT_BOUND:
        raise ValueError("Y_OUT_OF_BOUNDS")

    x_i = x
    y_i = y
    if LN_36_LOWER_BOUND < x_i < LN_36_UPPER_BOUND:
        ln36 = _ln_36(x_i)
        logx_times_y = _wrap256(_sdiv(ln36, ONE_18) * y_i) + _sdiv(_wrap256(_smod(ln36, ONE_18) * y_i), ONE_18)
    else:
        logx_times_y = _wrap256(_ln(x_i) * y_i)
    logx_times_y = _sdiv(logx_times_y, ONE_18)

    if not (MIN_NATURAL_EXPONENT <= logx_times_y <= MAX_NATURAL_EXPONENT):
        raise ValueError("PRODUCT_OUT_OF_BOUNDS")
    return exp(logx_times_y)


# ---------------------------------------------------------------------------
# FixedPoint (18 decimals, uint256)
# ---------------------------------------------------------------------------

FP_ONE = 10**18
FP_TWO = 2 * FP_ONE
FP_FOUR = 4 * FP_ONE
MAX_POW_RELATIVE_ERROR = 10000  # 10^(-14)


def fp_add(a: int, b: int) -> int:
    return _u256_checked(a + b)


def fp_sub(a: int, b: int) -> int:
    if not b <= a:
        raise ValueError("SUB_OVERFLOW")
    return a - b


def mul_down(a: int, b: int) -> int:
    return _u256_checked(a * b) // FP_ONE


def mul_up(a: int, b: int) -> int:
    product = _u256_checked(a * b)
    if product == 0:
        return 0
    return (product - 1) // FP_ONE + 1


def div_down(a: int, b: int) -> int:
    if b == 0:
        raise ZeroDivisionError("ZERO_DIVISION")
    return _u256_checked(a * FP_ONE) // b


def div_up(a: int, b: int) -> int:
    if b == 0:
        raise ZeroDivisionError("ZERO_DIVISION")
    inflated = _u256_checked(a * FP_ONE)
    if inflated == 0:
        return 0
    return (inflated - 1) // b + 1


def pow_down(x: int, y: int) -> int:
    if y == FP_ONE:
        return x
    if y == FP_TWO:
        return mul_down(x, x)
    if y == FP_FOUR:
        square = mul_down(x, x)
        return mul_down(square, square)
    raw = pow_(x, y)
    max_error = fp_add(mul_up(raw, MAX_POW_RELATIVE_ERROR), 1)
    if raw < max_error:
        return 0
    return fp_sub(raw, max_error)


def pow_up(x: int, y: int) -> int:
    if y == FP_ONE:
        return x
    if y == FP_TWO:
        return mul_up(x, x)
    if y == FP_FOUR:
        square = mul_up(x, x)
        return mul_up(square, square)
    raw = pow_(x, y)
    max_error = fp_add(mul_up(raw, MAX_POW_RELATIVE_ERROR), 1)
    return fp_add(raw, max_error)


def complement(x: int) -> int:
    return (FP_ONE - x) if x < FP_ONE else 0


# ---------------------------------------------------------------------------
# WeightedMath
# ---------------------------------------------------------------------------

_WM_MAX_IN_RATIO = 3 * 10**17  # 0.3e18


def calc_out_given_in(balance_in: int, weight_in: int, balance_out: int, weight_out: int, amount_in: int) -> int:
    """WeightedMath._calcOutGivenIn (pkg/pool-weighted/contracts/WeightedMath.sol @ e91a2b64)."""
    if not amount_in <= mul_down(balance_in, _WM_MAX_IN_RATIO):
        raise ValueError("MAX_IN_RATIO")
    denominator = fp_add(balance_in, amount_in)
    base = div_up(balance_in, denominator)
    exponent = div_down(weight_in, weight_out)
    power = pow_up(base, exponent)
    return mul_down(balance_out, complement(power))


def calc_out_given_in_exact(Bi, wi, Bo, wo, Ai):
    """Exact out-given-in: Bo * (1 - (Bi/(Bi+Ai))^(wi/wo)), mpmath with 80 digits.

    Balances and weights are raw integers (18-decimal scaled); the result is in the same units
    as Bo (wei) and is returned as an mpmath mpf.
    """
    Bi = mpmath.mpf(Bi)
    Bo = mpmath.mpf(Bo)
    Ai = mpmath.mpf(Ai)
    base = Bi / (Bi + Ai)
    exponent = mpmath.mpf(wi) / mpmath.mpf(wo)
    return Bo * (1 - mpmath.power(base, exponent))


# ---------------------------------------------------------------------------
# Measurement report (python defi_refs.py prints it; results file is generated from this)
# ---------------------------------------------------------------------------


def tick_error_report(n_evenly: int = 20001):
    """Max relative error of TickMath vs exact sqrt(1.0001^t)*2^96.

    Returns (max_rel_err_evenly_spaced, tick_at_max, max_rel_err_abs_tick_lt_1000, tick_at_max_small).
    """
    span = MAX_TICK - MIN_TICK
    ticks = sorted({MIN_TICK + (i * span) // (n_evenly - 1) for i in range(n_evenly)} | {MIN_TICK, MAX_TICK})
    worst, worst_t = mpmath.mpf(0), None
    for t in ticks:
        exact = sqrt_price_x96_exact(t)
        err = abs(mpmath.mpf(get_sqrt_ratio_at_tick(t)) - exact) / exact
        if err > worst:
            worst, worst_t = err, t
    worst_s, worst_s_t = mpmath.mpf(0), None
    for t in range(-999, 1000):
        exact = sqrt_price_x96_exact(t)
        err = abs(mpmath.mpf(get_sqrt_ratio_at_tick(t)) - exact) / exact
        if err > worst_s:
            worst_s, worst_s_t = err, t
    return {
        "n_ticks_evenly": len(ticks),
        "max_rel_err_evenly": worst,
        "tick_at_max_evenly": worst_t,
        "n_ticks_small": 1999,
        "max_rel_err_small": worst_s,
        "tick_at_max_small": worst_s_t,
    }


def balancer_error_report(n_trades: int = 2000, seed: int = 20261203):
    """Relative error of calc_out_given_in vs exact for random trades, per weight configuration."""
    import random

    rng = random.Random(seed)
    out = {}
    for label, wi, wo in (("50/50", 5 * 10**17, 5 * 10**17), ("80/20", 8 * 10**17, 2 * 10**17)):
        max_rel, max_abs, max_rel_big = mpmath.mpf(0), 0, mpmath.mpf(0)
        worst_trade = None
        for _ in range(n_trades):
            Bi = rng.randint(10**18, 10**27)
            Bo = rng.randint(10**18, 10**27)
            Ai = rng.randint(1, mul_down(Bi, _WM_MAX_IN_RATIO))
            port = calc_out_given_in(Bi, wi, Bo, wo, Ai)
            exact = calc_out_given_in_exact(Bi, wi, Bo, wo, Ai)
            abs_err = abs(mpmath.mpf(port) - exact)
            rel = abs_err / exact
            if rel > max_rel:
                max_rel, worst_trade = rel, (Bi, Bo, Ai)
            max_abs = max(max_abs, int(mpmath.ceil(abs_err)))
            if exact >= 10**15:  # output of at least 0.001 token, to avoid wei-scale outputs
                max_rel_big = max(max_rel_big, rel)
        out[label] = {
            "n_trades": n_trades,
            "max_rel_err_all": max_rel,
            "max_abs_err_wei": max_abs,
            "max_rel_err_out_ge_1e15_wei": max_rel_big,
            "worst_trade_Bi_Bo_Ai": worst_trade,
        }
    return out


def _format_report() -> str:
    lines = []
    tr = tick_error_report()
    lines.append("== Uniswap v3 TickMath.getSqrtRatioAtTick vs exact sqrt(1.0001^t)*2^96 (mpmath dps=80) ==")
    lines.append(f"evenly spaced ticks: {tr['n_ticks_evenly']} (MIN_TICK..MAX_TICK inclusive)")
    lines.append(f"  max relative error: {mpmath.nstr(tr['max_rel_err_evenly'], 6)} at tick {tr['tick_at_max_evenly']}")
    lines.append(f"all |tick| < 1000: {tr['n_ticks_small']} ticks (-999..999)")
    lines.append(f"  max relative error: {mpmath.nstr(tr['max_rel_err_small'], 6)} at tick {tr['tick_at_max_small']}")
    lines.append("")
    br = balancer_error_report()
    lines.append("== Balancer v2 WeightedMath._calcOutGivenIn vs exact Bo*(1-(Bi/(Bi+Ai))^(wi/wo)) ==")
    lines.append("balances uniform integers in [1e18, 1e27]; Ai uniform in [1, 0.3*Bi] (MAX_IN_RATIO); seed 20261203")
    for label, r in br.items():
        lines.append(f"weights {label}: {r['n_trades']} random trades")
        lines.append(f"  max relative error (all trades):          {mpmath.nstr(r['max_rel_err_all'], 6)}")
        lines.append(f"  max relative error (exact out >= 1e15 wei): {mpmath.nstr(r['max_rel_err_out_ge_1e15_wei'], 6)}")
        lines.append(f"  max absolute error: {r['max_abs_err_wei']} wei")
        lines.append(f"  worst-relative-error trade (Bi, Bo, Ai): {r['worst_trade_Bi_Bo_Ai']}")
    return "\n".join(lines)


if __name__ == "__main__":
    print(_format_report())
