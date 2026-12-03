# Design spec: ZK circuits for non-polynomial functions in DeFi

Author of design: Opus (lead). Implementers: Haiku agents. This file is the single source of truth for
the implementation. Do not deviate without recording why in `notes/experiments.md`.

## 0. Research question and positioning

RQ: For fixed-point non-polynomial functions used in DeFi (exp, ln, sqrt, sigmoid, and the composite
formulas of Balancer weighted pools and Uniswap v3 tick pricing), how do lookup tables, piecewise
polynomials, global polynomial approximation, and the paper-direction techniques (Padé, Gauss-Legendre
(GL) quadrature, Sridhar et al. USENIX Sec 2026) trade numerical error against constraint count,
multiplicative depth, and prover/verifier time, and does the best choice depend on the proof backend?

Contribution (ours): a backend-aware *adaptive hybrid* method: (i) range reduction (RR), (ii) a
lookup-indexed piecewise polynomial on the reduced interval (hybrid lookup-polynomial), (iii) an optimizer
that picks segment bits s and degree d per (function, error target, backend cost model), (iv) lazy
rescaling (deferred truncation) that exploits the 254-bit field to avoid per-multiplication truncation.

Sridhar et al. use Noir/Barretenberg only, do not benchmark sqrt/ln, and report error in bits.
We report error in bits too, for comparability (definition in Section 6).

## 1. Fixed-point encoding

- Field: BN254 scalar field, p ~ 2^254. Signed integer v is encoded as v mod p. All true integer
  intermediate values must satisfy |v| < 2^250 (enforced by interval analysis; abort otherwise).
- A real x at scale f is the integer X = round(x * 2^f). Default f = 32. Workloads may use other f.
- Truncation semantics everywhere (Python model and circuits): floor division by 2^s
  (Python `a >> s` on signed ints).

## 2. The IR (code/zkapprox/ir.py)

One Python IR drives three things: (a) a bit-exact Python interpreter (reference model and error
evaluation), (b) a Circom emitter, (c) a Noir emitter. This guarantees that the circuits compute exactly
what the model computes. Every node carries an integer interval [lo, hi] (Python ints) used for bit widths
and overflow checks, and a multiplicative depth.

```python
class Circuit:
    def __init__(self, name: str)
    # sources
    def input(self, name: str, lo: int, hi: int) -> Node      # private input; circuit range-checks (X-lo) in [0, 2^bitlen(hi-lo))
    def const(self, v: int) -> Node
    # linear (0 R1CS constraints)
    def add(self, a, b) -> Node;  def sub(self, a, b) -> Node
    def addc(self, a, c: int) -> Node;  def mulc(self, a, c: int) -> Node
    def lin(self, terms: list[tuple[int, Node]], c0: int = 0) -> Node   # sum c_i*a_i + c0
    # non-linear
    def mul(self, a, b) -> Node                                # 1 constraint; depth = max+1
    def trunc(self, a, s: int) -> Node                         # floor(a / 2^s)
    def split(self, a, w: int) -> tuple[Node, Node]            # a in [0, 2^n): returns (hi = a >> w, lo = a mod 2^w)
    def range_check(self, a, n: int) -> None                   # assert 0 <= a < 2^n
    def bits(self, a, n: int) -> list[Node]                    # a in [0,2^n), little-endian boolean nodes (use only for n <= 16)
    def lut(self, idx: Node, s: int, columns: list[list[int]]) -> list[Node]  # idx in [0,2^s); returns columns[j][idx]
    def hint(self, kind: str, args: list[Node], lo: int, hi: int, **params) -> Node
        # unconstrained witness; ALWAYS followed automatically by range_check(h - lo, bitlen(hi-lo))
    def assert_eq(self, a, b) -> None
    def output(self, name: str, a: Node) -> None               # public output
    # analysis
    def evaluate(self, inputs: dict[str,int]) -> dict[str,int] # bit-exact; also checks every constraint, raises on violation
    def stats(self) -> dict    # counts per op, predicted R1CS constraints, max depth, max bit width
```

Interval rules: add/sub/lin/mul exact interval arithmetic; trunc floors both ends; split gives
[0, (hi>>w)] and [0, 2^w - 1]; lut gives [min col, max col]; hint gives [lo, hi].

Predicted R1CS cost (must match circom output closely; we verify): mul 1; trunc n where
n = bitlen(a.hi + OFF), OFF = smallest multiple of 2^s with a.lo + OFF >= 0; split n; range_check n;
bits n; lut 2^s - 2 (one-hot product tree) + s (index bits); hint 0 (+ its range check);
assert_eq 0 (linear) unless both sides non-linear; input range check bitlen(hi-lo).

### Hint kinds (identical integer algorithms in Python, Circom function, Noir unconstrained fn)
All hint arguments are non-negative integers < 2^126 (assert in builder) so Noir can use u128.
- `floordiv(n, d)`: floor(n / d), d > 0 (d node or const param).
- `isqrt(n)`: floor(sqrt(n)) (Newton / bitwise; any exact algorithm).
- `ilog2(n)`: floor(log2(n)), n > 0.
- `exp_pos(rpos, S, G=20)`: approximately round(exp(rpos/2^S - 1/2) * 2^S) with rpos in [0, 2^S]:
  integer Taylor series of exp(rpos/2^S) with 2^(S+G) internal scale and 40 terms
  (term_{k} = term_{k-1} * rpos / (k * 2^S), all floor), multiply by C = round(exp(-1/2) * 2^(S+G)),
  then shift right by (S+G)+G... (implementer: document the exact formula and keep it identical in all
  three languages). Used only by the GL method (Section 4.7).

## 3. Polynomial evaluation in fixed point (code/zkapprox/poly.py)

`horner(c, T, ft, coeffs, fo, g=8, mode='lazy'|'naive', budget=240) -> Node`
- T: node holding t at scale ft. coeffs: real coefficients c_0..c_d of p(t) (mpmath mpf).
- Start acc = const(round(c_d * 2^S)) with S = fo + g. Track current scale sc = S.
- For k = d-1 .. 0: acc = mul(acc, T) (sc += ft);
  naive: acc = trunc(acc, ft) (sc -= ft) after every mul;
  lazy: truncate only when the next product's bit width would exceed `budget`, then truncate by the
  minimum amount keeping sc >= S; then acc = addc(acc, round(c_k * 2^sc)).
- End: acc = trunc(acc, sc - fo). Result at scale fo.
- Coefficients are quantized at the current scale, so precision rises automatically in lazy mode.

Estrin evaluation is NOT needed (SNARK cost depends on size, not depth); we report depth only.

## 4. Methods (code/zkapprox/methods.py). Each returns a built Circuit with input `x` and output `y`.

Common: f = input/output scale; domain [a, b] real; inputs X in [round(a 2^f), round(b 2^f)].
Let U = X - Xlo in [0, 2^n) (n = bitlen(Xhi - Xlo)).

4.1 `lut(func, dom, f, s)`: split(U, n - s) -> idx, low. y = lut(idx)[value at segment midpoint].
    No interpolation. Table size 2^s.
4.2 `pwp(func, dom, f, s, d, mode)`: split(U, w = n - s) -> idx, low; centered t = low - 2^(w-1)
    (scale f). Per-segment coefficients of p_i(t) fitted on segment i (Section 5); lut(idx) returns all
    d+1 integer coefficient columns. Horner with *witness* coefficients:
    acc = C_d; acc = mul(acc,T) ... + C_k, coefficients pre-quantized at the scale they enter
    (compute the scale schedule statically, same as Section 3, using bounds over all segments).
    s = 0 means a global polynomial (`gpoly`), then use constant coefficients and `horner` directly.
4.3 `exp_rr(dom, f, inner, g=8)`: k chosen by hint so that r = x - k ln2 in [-1/2, 1/2):
    k_off = hint floordiv(X*C1 + C2, 2^(f+30)) with C1 = round(2^30/ln2), C2 = 2^(f+29) + K*2^(f+30),
    K = ceil(max|x|/ln2) + 1; k = k_off - K.
    R = X*2^g - k*LN2G with LN2G = round(ln2 * 2^(f+g)) (linear). range_check(R + 2^(f+g-1), f+g).
    Soundness note: any k passing the check gives a correct identity e^x = 2^k e^r; the hint only has to
    satisfy the range check.
    P = 2^(k_off) via bits(k_off, nb): P = prod (1 + b_i (2^(2^i) - 1)) (nb-1 muls).
    e = inner(R at scale f+g on [-1/2,1/2)) at scale f+g2 (inner in {poly(d), pwp(s,d), pade(m), gl(n)}).
    y = trunc(mul(e, P), g2 + K). Output scale f.
4.4 `ln_rr(dom, f, inner, g=8)`, dom subset of (0, inf): h = hint ilog2(X) in [f+emin, f+emax];
    v = (f+emax) - h in [0, E]; S = 2^v via bits; T = mul(X, S) = m * 2^(f+emax), m in [1,2);
    range_check(T - 2^(f+emax), f+emax). Tm = T - 3*2^(f+emax-1) (centered m-1.5), rescale to scale f+g
    by trunc if emax > g. lnm = inner(Tm) at scale f+g. y = trunc(lnm + (h - f)*LN2G, g).
    Inner for ln: poly(d), pwp(s,d), gl(n) (direct quadrature: ln m = sum_i w_i (m-1)/((m-1) xi_i + m+1),
    each term by floordiv hint + remainder checks).
4.5 `sqrt_hint(dom, f)`: Y = hint isqrt(X * 2^f); Q = mul(Y,Y); range_check(X*2^f - Q, nb);
    range_check(Q + 2Y - X*2^f, nb). Exact floor(sqrt). Also `lut`, `pwp`, `gpoly` baselines for sqrt.
4.6 `sigmoid_sym(dom=[-A,A), f, inner)`: split(X + 2^(n-1), n-1) -> sgn (1 iff x >= 0), low;
    a = |x| = 2^(n-1) - low + mul(sgn, 2*low - 2^(n-1)); p = inner(a) for sigma on [0, A);
    y = (2^f - p) + mul(sgn, 2p - 2^f). inner in {pwp(s,d)}.
    `sigmoid_expdiv(dom, f)`: E = exp_rr(-a) (inner pwp), D = 2^f + E, y0 = hint floordiv(2^(2f), D)
    with remainder checks; then the same symmetric fold.
    Baselines: `lut`, `gpoly(d)` on the full domain.
4.7 Paper-direction methods (Sridhar et al.):
    `pade(m)`: inner for exp on [-1/2,1/2): (m,m) Padé P/Q from mpmath.pade of the Taylor series;
    evaluate P, Q with horner (lazy), y = hint floordiv(P*2^fo', Q) + remainder checks.
    `gl(n)` for exp: inverse check. Prover supplies y ~ e^r via hint exp_pos; the circuit computes
    L = ln(y) by n-point GL quadrature of int_1^y dt/t (n division hints with remainder checks) and checks
    |L - r| <= tau (range check), tau = 2^-(f-4) (document the chosen tau). Output y.

## 5. Coefficient fitting (code/zkapprox/fit.py)

- mpmath with mp.dps = 60. Near-minimax fit = interpolation at the d+1 Chebyshev nodes of the
  (segment) interval, in the centered variable t. Return mpf coefficients.
- Padé via mpmath.pade(taylor(exp, 0, 2m), m, m). GL nodes/weights via mpmath (gauss-legendre)
  or numpy.polynomial.legendre.leggauss then refined in mpmath.
- For relative-accuracy targets (exp over wide domain) optionally fit exp only on the reduced interval
  (relative = absolute there up to e^0.5).

## 6. Error evaluation (code/zkapprox/errors.py)

- Reference: mpmath at 60 digits on the exact real value X/2^f.
- Grid: all segment boundaries +/- 1 ulp, plus N_dense = 4096 evenly spaced, plus 4096 uniform random
  points (seed 547). Interpreter evaluates the circuit bit-exactly.
- Metrics: max_abs_err (real units), mean_abs_err, max_rel_err (only where |f(x)| >= 2^-(f/2)),
  err_bits = log2(max(1, max_abs_err * 2^f)) (= ulps of error in bits, like Sridhar et al.),
  rel_err_bits analogously with the relative error times 2^f.

## 7. Optimizer (code/zkapprox/optimize.py), our "adaptive degree" contribution

Input: function, domain, f, target eps (absolute), backend cost model. Enumerate s in 0..8,
d in 1..12, mode in {naive, lazy}, family in {pwp, rr+pwp (exp/ln), sym+pwp (sigmoid)}. For each:
fast float-only error estimate first (fit error + quantization estimate); if within 2*eps, build IR,
evaluate exactly on the grid; keep if max_abs_err <= eps. Cost = backend cost model on IR stats.
Return the cheapest config and the full Pareto frontier.
Cost models: `r1cs` = predicted constraints (Section 2). `ultrahonk` = linear model in IR op features
calibrated by least squares on measured `bb gates` of ~30 calibration circuits (record the fit and R^2).

## 8. Experiments (record every run in notes/experiments.md; raw CSV in code/results/)

E1 Main comparison at f = 32: functions exp [-16,16), ln [2^-8, 2^16), sqrt [0, 2^16), sigmoid [-16,16);
   targets eps in {2^-12, 2^-20}; for each method family the optimizer's cheapest config.
   Metrics: err_bits, max_abs_err, R1CS constraints, Groth16 prove/verify ms, ACIR opcodes,
   UltraHonk gates, bb prove/verify ms, proof size, depth. 5 repetitions, report median.
E2 Pareto: exp hybrid, sweep (s,d) -> constraints and UH gates vs err_bits; show optimum differs by backend.
E3 Batch amortization: B in {1, 4, 16, 64} independent sigmoid/exp evaluations; LUT vs pwp vs gpoly.
E4 Ablation: naive vs lazy rescaling; RR on/off.
E5 DeFi workloads:
   W1 Balancer weighted out-given-in Ao = Bo (1 - (Bi/(Bi+Ai))^(wi/wo)), Ai <= 0.3 Bi (Balancer
      MAX_IN_RATIO), weight ratio constant per circuit (50/50 and 80/20 pools). Compare against mpmath truth
      and against a bit-exact Python port of Balancer's LogExpMath/WeightedMath.
   W2 Uniswap v3 sqrtPriceX96 = sqrt(1.0001^tick) * 2^96, tick in [-887272, 887272]: (a) port of the
      TickMath bit-product algorithm at Q96 with truncation per step (Q128 products overflow BN254, which is
      itself a finding), (b) ours exp_rr with output scale 96. Compare against the exact TickMath output
      (Python port) and mpmath truth.
Correctness gate: for every circuit, 8 random inputs: circuit output (Circom witness and Noir execute)
must equal the interpreter output exactly. Any mismatch is a bug; do not report numbers from it.

## 9. Layout

code/zkapprox/{ir,poly,fit,methods,errors,optimize,emit_circom,emit_noir,refs}.py
code/zkapprox/tests/ (pytest)
code/bench/{run.py, configs/*.json} ; code/build/<config_id>/{circom,noir}/ ; code/results/*.csv
code/plots/make_figures.py -> paper/figures/*.pdf
