"""Section 1. Time value of money."""
import math
from typing import List, Literal, Optional

from .core import (CashFlow, Problem, RatePeriod, RateType, annual, answer, express, find_rate, flow_list,
                   log_growth, missing, present_value, rate_name, spread, tool)


@tool
def convert_interest(rate: float, rate_type: RateType, m: float = 1, wanted_m: float = 12) -> dict:
    """Convert any interest or discount rate to all its equivalents.

    rate: decimal and annual, e.g. 0.06.
    rate_type: effective i, nominal i^(m), discount d, nominal_discount d^(m), force delta.
    m: conversion periods a year of the rate given (nominal types only). 0.5 is every two years.
    wanted_m: m for the nominal rates and the rate per period you want back.
    """
    i = annual(rate, rate_type, m)
    per = (1 + i) ** (1 / wanted_m) - 1
    return answer({"i": i, f"i^({wanted_m:g})": express(i, "nominal", wanted_m), "d": express(i, "discount"),
                   f"d^({wanted_m:g})": express(i, "nominal_discount", wanted_m), "delta": express(i, "force"),
                   "v": 1 / (1 + i), "effective_rate_per_period": per},
                  "1 + i = (1 + i^(m)/m)^m = (1 - d)^-1 = (1 - d^(m)/m)^-m = e^delta",
                  rate, express(i, rate_type, m), "converted back to the rate given")


@tool
def single_payment(present: Optional[float] = None, future: Optional[float] = None, years: Optional[float] = None,
                   rate: Optional[float] = None, rate_type: RateType = "effective", m: float = 1,
                   method: Literal["compound", "simple_interest", "simple_discount"] = "compound") -> dict:
    """One amount moved through time. Leave out the one item to find: present, future, years or rate.

    method: simple_interest uses 1 + i t. simple_discount uses 1 - d t. For both, rate is the simple annual rate.
    """
    want = missing(present=present, future=future, years=years, rate=rate)

    def factor(r, t):
        if method == "compound":
            return (1 + annual(r, rate_type, m)) ** t
        return 1 + r * t if method == "simple_interest" else 1 / (1 - r * t)
    if want == "future":
        future = present * factor(rate, years)
    elif want == "present":
        present = future / factor(rate, years)
    else:
        ratio = future / present
        if ratio <= 0:
            raise Problem("present and future need the same sign.")
        if method == "compound":
            if want == "years":
                years = math.log(ratio) / math.log1p(annual(rate, rate_type, m))
            else:
                rate = express(ratio ** (1 / years) - 1, rate_type, m)
        else:
            product = ratio - 1 if method == "simple_interest" else 1 - 1 / ratio
            if want == "years":
                years = product / rate
            else:
                rate = product / years
    formula = {"compound": "FV = PV (1 + i)^t", "simple_interest": "FV = PV (1 + i t)",
               "simple_discount": "PV = FV (1 - d t)"}[method]
    return answer({"found": want, "present": present, "future": future, "years": years, "rate": rate,
                   "rate_symbol": rate_name(rate_type, m), "interest": future - present}, formula,
                  future, present * factor(rate, years), "all four items put back into the formula")


@tool
def equation_of_value(cash_flows: List[CashFlow], rate: Optional[float] = None, rate_type: RateType = "effective",
                      m: float = 1, value_at: float = 0, target: float = 0) -> dict:
    """Put any set of cash flows on a timeline and value it, at one constant rate.

    Three uses. No unknown and a rate: gives the value at time value_at. A payment with unknown_multiple and a
    rate: finds X so that the total value at value_at equals target. No rate: finds the rate that makes the value
    at value_at equal target.
    Use signs: money received plus, money paid minus. Series, growing series and perpetuities are allowed.
    """
    flows = flow_list(cash_flows)
    has_x = any(f.unknown_multiple for f in flows)
    if rate is None:
        if has_x:
            raise Problem("Two unknowns, the rate and X. Give one, or write two equations for solve_equations.")
        i = find_rate(lambda r: present_value(flows, r) * (1 + r) ** value_at - target)
        value = present_value(flows, i) * (1 + i) ** value_at
        return answer({"found": "rate", "rate": express(i, rate_type, m), "rate_symbol": rate_name(rate_type, m),
                       "effective_annual_rate": i},
                      "sum of C_t (1 + i)^(T - t) = target", target, value, "rate put back into the timeline")
    i = annual(rate, rate_type, m)
    up = (1 + i) ** value_at
    known = present_value(flows, i) * up
    if not has_x:
        by_flow = math.fsum(a * (1 + i) ** (value_at - t) for t, a in spread(flows, i))
        return answer({"found": "value", "value": known, "value_at": value_at, "effective_annual_rate": i},
                      "value at T = sum of C_t (1 + i)^(T - t)", known, by_flow, "each payment moved to T separately")
    per_x = present_value(flows, i, unknown=True) * up
    if abs(per_x) < 1e-12:
        raise Problem("The X payments cancel out, so X cannot be found.")
    x = (target - known) / per_x
    solved = [f.model_copy(update={"amount": f.unknown_multiple * x, "unknown_multiple": 0, "step": 0})
              for f in flows if f.unknown_multiple] + [f.model_copy(update={"unknown_multiple": 0}) for f in flows]
    return answer({"found": "X", "X": x, "value_of_known_payments": known, "value_of_payments_per_X": per_x,
                   "effective_annual_rate": i}, "sum of C_t (1 + i)^(T - t) = target",
                  target, present_value(solved, i) * up, "X put back into the timeline")


@tool
def changing_rates(cash_flows: List[CashFlow], rates: List[RatePeriod], value_at: float = 0, target: float = 0,
                   continuous_payment: str = "", continuous_from: float = 0, continuous_to: float = 0) -> dict:
    """Value cash flows when the interest rate changes over time, or the force of interest is a function of t.

    rates: in order of time, e.g. 6% until year 5 then a force 1/(1+t): [{"until": 5, "rate": 0.06},
        {"until": 9999, "force": "1/(1+t)"}]. t is always counted from time 0.
    value_at: the time at which to value. target: with an unknown X, the total value the payments must reach.
    continuous_payment: rate of continuous payment as a formula in t, e.g. "100*exp(0.5*t)",
        paid from continuous_from to continuous_to.
    """
    flows = flow_list(cash_flows) if cash_flows else []
    known = per_x = 0.0
    low = min((annual(p.rate, p.rate_type, p.m) for p in
               [q if isinstance(q, RatePeriod) else RatePeriod(**q) for q in rates][-1:] if not p.force), default=0.0)
    if any(not f.count for f in flows) and low <= 0:
        raise Problem("A perpetuity needs a constant rate in the last period.")
    for unknown in (False, True):
        if not flows:
            break
        total = math.fsum(a * math.exp(log_growth(rates, t, value_at)) for t, a in spread(flows, low, unknown))
        known, per_x = (known, total) if unknown else (total, per_x)
    if continuous_payment:
        import maths_tools
        try:
            pay = maths_tools._parse(continuous_payment, {"t"})
        except SyntaxError:
            raise Problem("Could not read continuous_payment.")
        n, h = 400, (continuous_to - continuous_from) / 400
        points = [(continuous_from + k * h, 1 if k in (0, n) else 4 if k % 2 else 2) for k in range(n + 1)]
        known += h / 3 * math.fsum(w * pay({"t": t}) * math.exp(log_growth(rates, t, value_at)) for t, w in points)
    growth = math.exp(log_growth(rates, 0, value_at)) if value_at else 1.0
    result = {"value": known, "value_at": value_at, "accumulation_0_to_value_at": growth}
    if per_x:
        result.update(found="X", X=(target - known) / per_x, value_of_payments_per_X=per_x)
    return answer(result, "a(t2)/a(t1) = exp(integral of delta_t from t1 to t2)")


@tool
def real_interest(nominal: Optional[float] = None, inflation: Optional[float] = None,
                  real: Optional[float] = None) -> dict:
    """Interest, inflation and the real rate of interest. Leave out the one to find. Annual effective decimals."""
    want = missing(nominal=nominal, inflation=inflation, real=real)
    if want == "real":
        real = (1 + nominal) / (1 + inflation) - 1
    elif want == "nominal":
        nominal = (1 + real) * (1 + inflation) - 1
    else:
        inflation = (1 + nominal) / (1 + real) - 1
    return answer({"found": want, "nominal": nominal, "inflation": inflation, "real": real},
                  "1 + i = (1 + i_real)(1 + inflation)", 1 + nominal, (1 + real) * (1 + inflation), "put back")


TOOLS = [convert_interest, single_payment, equation_of_value, changing_rates, real_interest]
