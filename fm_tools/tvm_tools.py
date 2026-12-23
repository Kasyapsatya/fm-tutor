"""
tvm_tools.py — Deterministic FM Backend: Time Value of Money
=============================================================
All functions use closed-form algebraic formulas.
Numerical methods (Newton-Raphson etc.) are NOT used — every
variable in a pure TVM problem (no annuity) has an exact solution.

Sign Convention (BA II Plus / SOA standard):
  Inflows  → POSITIVE (+)
  Outflows → NEGATIVE (−)
  The fundamental equation: PV·(1+i)^n + FV = 0
  i.e. FV = −PV·(1+i)^n

All functions return:
  {"result": {...}}   on success
  {"error": str}      on invalid inputs — never raises an exception
"""

import math
from typing import Optional, List, Dict, Any

try:
    from sympy import symbols, integrate, exp, sympify, N as sym_N, ln as sym_ln, simplify
    SYMPY_AVAILABLE = True
except ImportError:
    SYMPY_AVAILABLE = False

_t = symbols("t") if SYMPY_AVAILABLE else None


# ─── helpers ──────────────────────────────────────────────────────────────────

def _chk_rate(i: float) -> Optional[dict]:
    if i > 1:
        return {"error": f"i={i} looks like a percentage. Pass as decimal (e.g. 0.06 for 6%)."}
    if i <= -1:
        return {"error": f"i={i} is invalid: effective rate must be > −1 (i.e. > −100%)."}
    return None

def _chk_pos(val: float, name: str) -> Optional[dict]:
    if val <= 0:
        return {"error": f"{name}={val} must be positive."}
    return None


# ─── Function 1: TVM Solver ───────────────────────────────────────────────────

def solve_tvm(pv: Optional[float] = None,
               fv: Optional[float] = None,
               i:  Optional[float] = None,
               n:  Optional[float] = None,
               compounding: str = "compound") -> dict:
    """
    Solve for the missing TVM variable given any three of PV, FV, i, n.

    Sign convention: PV·(1+i)^n + FV = 0
      PV negative  → you are paying (investing, lending out)
      PV positive  → you are receiving (borrowing)
      FV has the opposite sign to PV in a standard transaction.

    compounding: "compound" (default) or "simple"

    Algebraic formulas used (no numerical methods):
      Compound:  FV = −PV·(1+i)^n
                 PV = −FV·(1+i)^{−n}
                 i  = (−FV/PV)^{1/n} − 1
                 n  = ln(−FV/PV) / ln(1+i)
      Simple:    FV = −PV·(1+i·n)
                 PV = −FV / (1+i·n)
                 i  = (−FV/PV − 1) / n
                 n  = (−FV/PV − 1) / i

    Returns {"result": {"solved_for", "value", "pv", "fv", "i", "n",
                         "accumulation_factor", "discount_factor",
                         "compounding", "formula_used"}}
    """
    none_count = sum(x is None for x in [pv, fv, i, n])
    if none_count == 0:
        return {"error": "All four variables provided. Leave exactly one as None to solve for it."}
    if none_count > 1:
        return {"error": "More than one variable is unknown. Provide exactly three to solve for the fourth."}

    if compounding not in ("compound", "simple"):
        return {"error": "compounding must be 'compound' or 'simple'."}

    # Validate known inputs
    if i is not None:
        err = _chk_rate(i)
        if err: return err
    if n is not None and n < 0:
        return {"error": f"n={n} cannot be negative."}

    comp = compounding == "compound"

    # ── Solve for FV ──────────────────────────────────────────────────────────
    if fv is None:
        if i is None or n is None or pv is None:
            return {"error": "Need PV, i, and n to solve for FV."}
        if comp:
            factor = (1 + i) ** n
            fv_val = -pv * factor
            formula = f"FV = −PV·(1+i)^n = −({pv})·(1+{i})^{n}"
        else:
            factor = 1 + i * n
            fv_val = -pv * factor
            formula = f"FV = −PV·(1+i·n) = −({pv})·(1+{i}·{n})"
        return {"result": {
            "solved_for": "FV",
            "value": round(fv_val, 6),
            "pv": pv, "fv": round(fv_val, 6), "i": i, "n": n,
            "accumulation_factor": round(factor, 6),
            "discount_factor": round(1 / factor, 6),
            "compounding": compounding,
            "formula_used": formula,
        }}

    # ── Solve for PV ──────────────────────────────────────────────────────────
    if pv is None:
        if i is None or n is None or fv is None:
            return {"error": "Need FV, i, and n to solve for PV."}
        if comp:
            factor = (1 + i) ** n
            pv_val = -fv / factor
            formula = f"PV = −FV·(1+i)^{{−n}} = −({fv})·(1+{i})^{{−{n}}}"
        else:
            factor = 1 + i * n
            pv_val = -fv / factor
            formula = f"PV = −FV / (1+i·n) = −({fv}) / (1+{i}·{n})"
        return {"result": {
            "solved_for": "PV",
            "value": round(pv_val, 6),
            "pv": round(pv_val, 6), "fv": fv, "i": i, "n": n,
            "accumulation_factor": round(factor, 6),
            "discount_factor": round(1 / factor, 6),
            "compounding": compounding,
            "formula_used": formula,
        }}

    # ── Solve for i ───────────────────────────────────────────────────────────
    if i is None:
        if pv is None or fv is None or n is None:
            return {"error": "Need PV, FV, and n to solve for i."}
        if n == 0:
            return {"error": "n=0: cannot solve for i when there are no periods."}
        ratio = -fv / pv
        if ratio <= 0:
            return {"error": (
                f"−FV/PV = {ratio:.4f} ≤ 0. "
                "Check sign convention: PV and FV must have opposite signs "
                "(one is an inflow, the other an outflow)."
            )}
        if comp:
            i_val = ratio ** (1 / n) - 1
            formula = f"i = (−FV/PV)^{{1/n}} − 1 = ({ratio:.6f})^{{1/{n}}} − 1"
        else:
            i_val = (ratio - 1) / n
            formula = f"i = (−FV/PV − 1) / n = ({ratio:.6f} − 1) / {n}"
        return {"result": {
            "solved_for": "i",
            "value": round(i_val, 8),
            "value_pct": round(i_val * 100, 6),
            "pv": pv, "fv": fv, "i": round(i_val, 8), "n": n,
            "compounding": compounding,
            "formula_used": formula,
        }}

    # ── Solve for n ───────────────────────────────────────────────────────────
    if n is None:
        if pv is None or fv is None or i is None:
            return {"error": "Need PV, FV, and i to solve for n."}
        ratio = -fv / pv
        if ratio <= 0:
            return {"error": (
                f"−FV/PV = {ratio:.4f} ≤ 0. "
                "Check sign convention: PV and FV must have opposite signs."
            )}
        if comp:
            if i == 0:
                return {"error": "i=0 with compound interest: money never grows, n is infinite."}
            n_val = math.log(ratio) / math.log(1 + i)
            formula = f"n = ln(−FV/PV) / ln(1+i) = ln({ratio:.6f}) / ln({1+i:.6f})"
        else:
            if i == 0:
                return {"error": "i=0 with simple interest: cannot solve for n."}
            n_val = (ratio - 1) / i
            formula = f"n = (−FV/PV − 1) / i = ({ratio:.6f} − 1) / {i}"
        return {"result": {
            "solved_for": "n",
            "value": round(n_val, 6),
            "pv": pv, "fv": fv, "i": i, "n": round(n_val, 6),
            "compounding": compounding,
            "formula_used": formula,
        }}


# ─── Function 2: Rate Converter ───────────────────────────────────────────────

_RATE_TYPES = {"i", "d", "i_m", "d_p", "delta"}

def convert_rate(source_rate: float,
                  source_type: str,
                  target_type: str,
                  m: Optional[int] = None,
                  p: Optional[int] = None) -> dict:
    """
    Convert between all five fundamental interest rate types.

    Types:
      "i"     — effective annual interest rate
      "d"     — effective annual discount rate
      "i_m"   — nominal interest rate convertible m-thly  (i^(m))
      "d_p"   — nominal discount rate convertible p-thly  (d^(p))
      "delta" — force of interest (continuous)

    Equivalence chain (exact algebraic formulas):
      (1 + i^(m)/m)^m = 1+i = (1−d)^{−1} = (1−d^(p)/p)^{−p} = e^δ

    m: required when source_type="i_m" or target_type="i_m"
    p: required when source_type="d_p" or target_type="d_p"

    Returns {"result": {"effective_annual_i", "target_rate",
                         "source_type", "target_type",
                         "conversion_steps": [...]}}
    """
    if source_type not in _RATE_TYPES:
        return {"error": f"Unknown source_type '{source_type}'. Options: {_RATE_TYPES}"}
    if target_type not in _RATE_TYPES:
        return {"error": f"Unknown target_type '{target_type}'. Options: {_RATE_TYPES}"}
    if source_rate < 0:
        return {"error": f"source_rate={source_rate} must be ≥ 0."}
    if source_type == target_type and m is None and p is None:
        return {"result": {
            "effective_annual_i": None,
            "target_rate": source_rate,
            "source_type": source_type,
            "target_type": target_type,
            "conversion_steps": ["Source and target types are the same — no conversion needed."],
        }}

    steps = []

    # ── Step 1: convert source → effective annual i ───────────────────────────
    if source_type == "i":
        i = source_rate
        steps.append(f"Source is effective annual i = {source_rate:.8f}")

    elif source_type == "d":
        if source_rate >= 1:
            return {"error": "Effective discount rate d must be < 1."}
        i = source_rate / (1 - source_rate)
        steps.append(
            f"d → i:  i = d/(1−d) = {source_rate}/{1-source_rate:.8f} = {i:.8f}"
        )

    elif source_type == "i_m":
        if m is None or m <= 0:
            return {"error": "m must be a positive integer for i_m conversions."}
        i = (1 + source_rate / m) ** m - 1
        steps.append(
            f"i^({m}) → i:  i = (1 + i^({m})/{m})^{m} − 1 "
            f"= (1 + {source_rate}/{m})^{m} − 1 = {i:.8f}"
        )

    elif source_type == "d_p":
        if p is None or p <= 0:
            return {"error": "p must be a positive integer for d_p conversions."}
        if source_rate >= p:
            return {"error": f"d^({p}) = {source_rate} must be < {p}."}
        i = (1 - source_rate / p) ** (-p) - 1
        steps.append(
            f"d^({p}) → i:  i = (1 − d^({p})/{p})^{{−{p}}} − 1 "
            f"= (1 − {source_rate}/{p})^{{−{p}}} − 1 = {i:.8f}"
        )

    elif source_type == "delta":
        i = math.exp(source_rate) - 1
        steps.append(
            f"δ → i:  i = e^δ − 1 = e^{source_rate} − 1 = {i:.8f}"
        )

    steps.append(f"Effective annual interest rate i = {i:.8f} ({i*100:.6f}%)")

    # ── Step 2: convert effective annual i → target ───────────────────────────
    if target_type == "i":
        target = i
        steps.append("Target is effective annual i — already computed above.")

    elif target_type == "d":
        target = i / (1 + i)
        steps.append(
            f"i → d:  d = i/(1+i) = {i:.8f}/{1+i:.8f} = {target:.8f}"
        )

    elif target_type == "i_m":
        if m is None or m <= 0:
            return {"error": "m must be a positive integer for i_m target."}
        target = m * ((1 + i) ** (1 / m) - 1)
        steps.append(
            f"i → i^({m}):  i^({m}) = {m}·[(1+i)^{{1/{m}}} − 1] "
            f"= {m}·[(1+{i:.8f})^{{1/{m}}} − 1] = {target:.8f}"
        )

    elif target_type == "d_p":
        if p is None or p <= 0:
            return {"error": "p must be a positive integer for d_p target."}
        target = p * (1 - (1 + i) ** (-1 / p))
        steps.append(
            f"i → d^({p}):  d^({p}) = {p}·[1 − (1+i)^{{−1/{p}}}] "
            f"= {p}·[1 − (1+{i:.8f})^{{−1/{p}}}] = {target:.8f}"
        )

    elif target_type == "delta":
        target = math.log(1 + i)
        steps.append(
            f"i → δ:  δ = ln(1+i) = ln({1+i:.8f}) = {target:.8f}"
        )

    return {"result": {
        "effective_annual_i": round(i, 8),
        "effective_annual_i_pct": round(i * 100, 6),
        "target_rate": round(target, 8),
        "target_rate_pct": round(target * 100, 6),
        "source_type": source_type,
        "target_type": target_type,
        "conversion_steps": steps,
    }}


# ─── Function 3: Variable Force of Interest ───────────────────────────────────

def variable_force_of_interest(force_expr: str,
                                 lower_bound: float,
                                 upper_bound: float,
                                 amount: float,
                                 direction: str = "accumulate") -> dict:
    """
    Evaluate a variable force of interest δ(t) over [lower_bound, upper_bound].

    Uses SymPy for exact symbolic integration where possible.

    Accumulation factor: A(t1→t2) = exp(∫_{t1}^{t2} δ(t) dt)
    Discount factor:     1/A       = exp(−∫_{t1}^{t2} δ(t) dt)

    force_expr: expression in t, e.g. "0.04 + 0.01*t", "0.02*t**2", "0.05"
    direction:  "accumulate" (FV from PV) or "discount" (PV from FV)
    amount:     the starting amount

    Returns {"result": {"result_amount", "factor", "integral_value",
                         "symbolic_integral", "direction", "force_expr"}}
    """
    if not SYMPY_AVAILABLE:
        return {"error": "SymPy is not installed. Run: pip install sympy"}
    if direction not in ("accumulate", "discount"):
        return {"error": "direction must be 'accumulate' or 'discount'."}
    if lower_bound >= upper_bound:
        return {"error": f"lower_bound={lower_bound} must be < upper_bound={upper_bound}."}

    try:
        delta_t = sympify(force_expr)
        integral_sym = integrate(delta_t, (_t, lower_bound, upper_bound))
        integral_val = float(sym_N(integral_sym))

        if direction == "accumulate":
            factor = math.exp(integral_val)
            formula = f"A = exp(∫_{{{lower_bound}}}^{{{upper_bound}}} {force_expr} dt) = exp({integral_val:.8f})"
        else:
            factor = math.exp(-integral_val)
            formula = f"v = exp(−∫_{{{lower_bound}}}^{{{upper_bound}}} {force_expr} dt) = exp({-integral_val:.8f})"

        result_amount = amount * factor

        return {"result": {
            "result_amount":      round(result_amount, 6),
            "factor":             round(factor, 8),
            "integral_value":     round(integral_val, 8),
            "symbolic_integral":  str(integral_sym),
            "formula_used":       formula,
            "direction":          direction,
            "force_expr":         force_expr,
            "bounds":             [lower_bound, upper_bound],
            "starting_amount":    amount,
        }}

    except Exception as e:
        return {"error": f"Could not evaluate '{force_expr}': {e}"}


# ─── Function 4: Equation of Value ────────────────────────────────────────────

def equation_of_value(cash_flows: List[Dict[str, float]],
                       valuation_date: float,
                       i: float,
                       rate_type: str = "i") -> dict:
    """
    Compute the net value of a set of cash flows at a given valuation date.

    Mandate: all cash flows are discounted/accumulated to a SINGLE comparison
    date t_0 = valuation_date. This is the Comparison Date Mandate (Rule 3).

    Sign convention: positive cash flows = inflows, negative = outflows.

    cash_flows: [{"amount": float, "time": float}, ...]
    valuation_date: t_0, the comparison date
    i: interest rate (effective annual, as decimal)
    rate_type: "i" only for now (pass through convert_rate first for others)

    For each cash flow at time t:
      If t < valuation_date (past):  value = CF × (1+i)^(t_0 − t)   (accumulate)
      If t > valuation_date (future): value = CF × (1+i)^(t_0 − t)  (discount, since exponent is negative)
      Both cases: value = CF × (1+i)^(t_0 − t)

    Returns {"result": {"net_value", "valuation_date", "interest_rate",
                         "components": [...], "interpretation"}}
    """
    err = _chk_rate(i)
    if err: return err
    if not cash_flows:
        return {"error": "cash_flows list is empty."}

    components = []
    net = 0.0

    for cf in cash_flows:
        amt  = cf.get("amount")
        time = cf.get("time")
        if amt is None or time is None:
            return {"error": f"Each cash flow needs 'amount' and 'time'. Got: {cf}"}
        t_diff  = valuation_date - time
        factor  = (1 + i) ** t_diff
        val_at_t0 = amt * factor
        net += val_at_t0
        direction = "accumulated" if t_diff >= 0 else "discounted"
        components.append({
            "amount":          amt,
            "time":            time,
            "periods_to_t0":   round(t_diff, 6),
            "factor":          round(factor, 8),
            "value_at_t0":     round(val_at_t0, 6),
            "direction":       direction,
        })

    interpretation = (
        "Net value > 0: the inflows exceed the outflows at this interest rate."
        if net > 1e-8 else
        "Net value < 0: the outflows exceed the inflows at this interest rate."
        if net < -1e-8 else
        "Net value ≈ 0: the equation of value is satisfied — the cash flows balance."
    )

    return {"result": {
        "net_value":      round(net, 6),
        "valuation_date": valuation_date,
        "interest_rate":  i,
        "components":     components,
        "interpretation": interpretation,
    }}


# ─── Function 5: Fisher Equation ──────────────────────────────────────────────

def fisher_equation(nominal:   Optional[float] = None,
                     real:      Optional[float] = None,
                     inflation: Optional[float] = None) -> dict:
    """
    Solve for the missing rate using the exact Fisher Equation.

    Rule: never add/subtract rates linearly (e.g., 6% − 2% ≠ 4%).
    Always use the multiplicative relationship:

      (1 + nominal) = (1 + real) × (1 + inflation)

    Exactly one of nominal, real, inflation must be None.

    Returns {"result": {"nominal", "real", "inflation",
                         "linear_approximation", "approximation_error",
                         "formula_used"}}
    """
    none_count = sum(x is None for x in [nominal, real, inflation])
    if none_count == 0:
        return {"error": "All three rates provided. Leave exactly one as None."}
    if none_count > 1:
        return {"error": "More than one rate is unknown. Provide exactly two."}

    if nominal is None:
        if real is None or inflation is None:
            return {"error": "Need real and inflation to solve for nominal."}
        nom = (1 + real) * (1 + inflation) - 1
        formula = f"nominal = (1+real)·(1+inflation) − 1 = (1+{real})·(1+{inflation}) − 1"
        lin_approx = real + inflation
        return {"result": {
            "nominal":             round(nom, 8),
            "nominal_pct":         round(nom * 100, 6),
            "real":                real,
            "inflation":           inflation,
            "linear_approximation": round(lin_approx, 8),
            "approximation_error":  round(abs(nom - lin_approx), 8),
            "formula_used":        formula,
        }}

    if real is None:
        if nominal is None or inflation is None:
            return {"error": "Need nominal and inflation to solve for real."}
        if inflation == -1:
            return {"error": "inflation = −1 (−100%) causes division by zero."}
        r = (1 + nominal) / (1 + inflation) - 1
        formula = f"real = (1+nominal)/(1+inflation) − 1 = (1+{nominal})/(1+{inflation}) − 1"
        lin_approx = nominal - inflation
        return {"result": {
            "real":                round(r, 8),
            "real_pct":            round(r * 100, 6),
            "nominal":             nominal,
            "inflation":           inflation,
            "linear_approximation": round(lin_approx, 8),
            "approximation_error":  round(abs(r - lin_approx), 8),
            "formula_used":        formula,
        }}

    if inflation is None:
        if nominal is None or real is None:
            return {"error": "Need nominal and real to solve for inflation."}
        if real == -1:
            return {"error": "real = −1 (−100%) causes division by zero."}
        inf = (1 + nominal) / (1 + real) - 1
        formula = f"inflation = (1+nominal)/(1+real) − 1 = (1+{nominal})/(1+{real}) − 1"
        lin_approx = nominal - real
        return {"result": {
            "inflation":           round(inf, 8),
            "inflation_pct":       round(inf * 100, 6),
            "nominal":             nominal,
            "real":                real,
            "linear_approximation": round(lin_approx, 8),
            "approximation_error":  round(abs(inf - lin_approx), 8),
            "formula_used":        formula,
        }}


# ─── Golden set (for audit / testing) ────────────────────────────────────────

def run_golden_set() -> None:
    """
    Verify all functions against known correct answers.
    Run with: python tvm_tools.py
    """
    checks = []

    # TVM
    r = solve_tvm(pv=-1000, i=0.08, n=5)
    checks.append(("FV at 8% for 5yr", r["result"]["value"], 1469.328077))

    r = solve_tvm(fv=1469.328077, i=0.08, n=5)
    checks.append(("PV of FV", r["result"]["value"], -1000.0))

    r = solve_tvm(pv=-1000, fv=1469.328077, n=5)
    checks.append(("Solve i", r["result"]["value"], 0.08))

    r = solve_tvm(pv=-1000, fv=1469.328077, i=0.08)
    checks.append(("Solve n", r["result"]["value"], 5.0))

    # Simple interest
    r = solve_tvm(pv=-1000, i=0.08, n=5, compounding="simple")
    checks.append(("Simple FV", r["result"]["value"], 1400.0))

    # Rate conversion
    r = convert_rate(0.06, "i_m", "i", m=12)
    checks.append(("i^(12)=6% → i", r["result"]["target_rate"], 0.061677812))

    r = convert_rate(0.06, "i", "delta")
    checks.append(("i=6% → δ", r["result"]["target_rate"], 0.058268908))

    # Variable force
    r = variable_force_of_interest("0.04", 0, 5, 1000, "accumulate")
    checks.append(("Const δ=0.04 over 5yr", r["result"]["result_amount"], 1221.402758))

    # Equation of value
    r = equation_of_value(
        [{"amount": -1000, "time": 0}, {"amount": 1469.328077, "time": 5}],
        valuation_date=0, i=0.08
    )
    checks.append(("EoV net≈0", abs(r["result"]["net_value"]), 0.0))

    # Fisher
    r = fisher_equation(nominal=0.06, inflation=0.02)
    checks.append(("Fisher real rate", r["result"]["real_pct"], 3.921569))

    tol = 1e-4
    passed, failed = 0, 0
    for label, got, expected in checks:
        ok = abs(got - expected) < tol
        status = "✅" if ok else "❌"
        print(f"{status}  {label}: got {got:.6f}  expected {expected:.6f}")
        if ok: passed += 1
        else:  failed += 1

    print(f"\n{passed}/{passed+failed} passed")


if __name__ == "__main__":
    run_golden_set()
