"""Section 2. Annuities and other non-contingent cash flows."""
import math
from typing import Literal, Optional

from maths_tools import _a, _ga

from .core import (CashFlow, Problem, RateType, annual, answer, express, find, find_rate, missing, present_value,
                   rate_name, tool)

Timing = Literal["immediate", "due", "continuous"]
MARK = {"immediate": "a", "due": "a-double-dot", "continuous": "a-bar"}


def _setup(rate, rate_type, m, per_year, timing):
    i = annual(rate, rate_type, m)
    j = (1 + i) ** (1 / per_year) - 1
    shift = {"immediate": 1.0, "due": 1 + j, "continuous": 1.0 if abs(j) < 1e-12 else j / math.log1p(j)}[timing]
    return i, j, shift


def _start(timing, per_year, deferred):
    return deferred + (0 if timing == "due" else 1 / per_year)


def _solve(build, items, rate_type, m, limits):
    """Find the one item left out so that build(...) gives the stated present value."""
    want = missing(**items)
    if want == "present_value":
        items[want] = build(**{k: v for k, v in items.items() if k != want})
        return want, items
    goal = items["present_value"]

    def gap(x):
        trial = {k: v for k, v in items.items() if k != "present_value"}
        trial[want] = x
        return build(**trial) - goal
    if want == "rate":
        items["rate"] = express(find_rate(lambda i: gap(express(i, rate_type, m))), rate_type, m)
    elif want == "number_of_payments":
        items[want] = find(gap, 0.01, 2000, "number of payments", 2000)
    elif want in limits:
        items[want] = find(gap, *limits[want], want.replace("_", " "))
    else:  # value is a straight line in the payment or the step
        zero, one = gap(0.0), gap(1.0)
        if zero == one:
            raise Problem("That item does not change the value.")
        items[want] = zero / (zero - one)
    return want, items


def _report(want, items, build_flow, timing, formula, per_year, rate_type, m, perpetuity):
    i, j, _ = _setup(items["rate"], rate_type, m, per_year, timing)
    pv = items["present_value"]
    result = {"found": want, **items, "rate_symbol": rate_name(rate_type, m), "effective_annual_rate": i,
              "rate_per_payment_period": j, "timing": timing}
    n = items.get("number_of_payments")
    if perpetuity:
        result["number_of_payments"] = "perpetuity"
    else:
        result["accumulated_value_at_end_of_term"] = pv * (1 + i) ** (build_flow["deferred"] + n / per_year)
    whole = perpetuity or abs(n - round(n)) < 1e-6
    if timing == "continuous" or not whole:
        if not whole:
            result["note"] = "The number of payments is not whole. See the question for how the last payment is handled."
        return answer(result, formula)
    flow = CashFlow(time=_start(timing, per_year, build_flow["deferred"]), payments_per_year=per_year,
                    count=0 if perpetuity else round(n), **build_flow["flow"])
    return answer(result, formula, pv, present_value([flow], i), "each payment discounted separately")


@tool
def level_annuity(payment: Optional[float] = None, present_value: Optional[float] = None,
                  accumulated_value: Optional[float] = None, number_of_payments: Optional[float] = None,
                  rate: Optional[float] = None, rate_type: RateType = "effective", m: float = 1,
                  payments_per_year: float = 1, timing: Timing = "immediate", deferred_years: float = 0,
                  perpetuity: bool = False) -> dict:
    """Level annuity or perpetuity. Leave out the one item to find.

    payment: each payment. For a continuous annuity, the amount paid per period.
    present_value or accumulated_value: give at most one of them. If neither is given, both are found.
    payments_per_year: 12 monthly, 0.5 every two years. The rate is converted for you.
    timing: immediate is end of period, due is start of period.
    deferred_years: years from today to the start of the first payment period.
    accumulated_value is at the end of the term: at the last payment (immediate) or one period after it (due).
    """
    if present_value is not None and accumulated_value is not None:
        raise Problem("Give present_value or accumulated_value. With both, use solve_equations.")
    if perpetuity and (accumulated_value is not None or timing == "continuous" and number_of_payments):
        raise Problem("A perpetuity has no accumulated value.")

    def pv(payment, rate, number_of_payments=None):
        i, j, shift = _setup(rate, rate_type, m, payments_per_year, timing)
        if perpetuity and j <= 0:
            raise Problem("A perpetuity needs a rate above 0.")
        factor = 1 / j if perpetuity else _a(number_of_payments, j)
        return payment * factor * shift * (1 + i) ** -deferred_years

    if accumulated_value is not None:
        def build(payment, rate, number_of_payments):
            i = annual(rate, rate_type, m)
            return pv(payment, rate, number_of_payments) * (1 + i) ** (
                deferred_years + number_of_payments / payments_per_year)
        items = {"payment": payment, "rate": rate, "number_of_payments": number_of_payments,
                 "present_value": accumulated_value}
        want, items = _solve(build, items, rate_type, m, {})
        items["present_value"] = pv(items["payment"], items["rate"], items["number_of_payments"])
    else:
        items = {"payment": payment, "rate": rate, "present_value": present_value}
        if not perpetuity:
            items["number_of_payments"] = number_of_payments
        want, items = _solve(pv, items, rate_type, m, {})
    symbol = MARK[timing]
    formula = f"PV = R / j{' x (1+j)' if timing == 'due' else ''}" if perpetuity else \
        f"PV = R {symbol}(n, j), AV = PV (1+j)^n, with j the rate per payment period"
    return _report(want, items, {"deferred": deferred_years, "flow": {"amount": items["payment"]}}, timing,
                   formula, payments_per_year, rate_type, m, perpetuity)


@tool
def arithmetic_annuity(first_payment: Optional[float] = None, step: Optional[float] = None,
                       number_of_payments: Optional[float] = None, present_value: Optional[float] = None,
                       rate: Optional[float] = None, rate_type: RateType = "effective", m: float = 1,
                       payments_per_year: float = 1, timing: Literal["immediate", "due"] = "immediate",
                       deferred_years: float = 0, perpetuity: bool = False) -> dict:
    """Payments that change by a fixed amount: P, P+Q, P+2Q, ... Leave out the one item to find.

    first_payment is P. step is Q, the change from one payment to the next (negative if decreasing).
    If P equals Q and both are unknown, use equation_of_value or solve_equations with Ia(n,i).
    """
    def pv(first_payment, step, rate, number_of_payments=None):
        i, j, shift = _setup(rate, rate_type, m, payments_per_year, timing)
        if perpetuity:
            if j <= 0:
                raise Problem("A perpetuity needs a rate above 0.")
            base = first_payment / j + step / j ** 2
        else:
            n = number_of_payments
            a = _a(n, j)
            rising = n * (n - 1) / 2 if abs(j) < 1e-9 else (a - n * (1 + j) ** -n) / j
            base = first_payment * a + step * rising
        return base * shift * (1 + i) ** -deferred_years
    items = {"first_payment": first_payment, "step": step, "rate": rate, "present_value": present_value}
    if not perpetuity:
        items["number_of_payments"] = number_of_payments
    want, items = _solve(pv, items, rate_type, m, {})
    formula = ("PV = P/j + Q/j^2" if perpetuity else "PV = P a(n,j) + Q (a(n,j) - n v^n)/j") + (
        ", times (1+j) for annuity-due" if timing == "due" else "")
    return _report(want, items, {"deferred": deferred_years, "flow": {"amount": items["first_payment"],
                                                                     "step": items["step"]}},
                   timing, formula, payments_per_year, rate_type, m, perpetuity)


@tool
def geometric_annuity(first_payment: Optional[float] = None, growth: Optional[float] = None,
                      number_of_payments: Optional[float] = None, present_value: Optional[float] = None,
                      rate: Optional[float] = None, rate_type: RateType = "effective", m: float = 1,
                      payments_per_year: float = 1, timing: Literal["immediate", "due"] = "immediate",
                      deferred_years: float = 0, perpetuity: bool = False) -> dict:
    """Payments that change by a fixed percentage: P, P(1+g), P(1+g)^2, ... Leave out the one item to find.

    growth is g for each payment, as a decimal (negative if decreasing). If payments are monthly but rise only
    once a year, first find the value of one year's payments, then use this with annual payments.
    """
    def pv(first_payment, growth, rate, number_of_payments=None):
        i, j, shift = _setup(rate, rate_type, m, payments_per_year, timing)
        if perpetuity:
            if j <= growth:
                raise Problem("The perpetuity has no finite value unless the rate is above the growth rate.")
            base = 1 / (j - growth)
        else:
            base = _ga(number_of_payments, j, growth)
        return first_payment * base * shift * (1 + i) ** -deferred_years
    items = {"first_payment": first_payment, "growth": growth, "rate": rate, "present_value": present_value}
    if not perpetuity:
        items["number_of_payments"] = number_of_payments
    want, items = _solve(pv, items, rate_type, m, {"growth": (-0.5, 0.5)})
    formula = ("PV = P/(j - g)" if perpetuity else "PV = P [1 - ((1+g)/(1+j))^n]/(j - g)") + (
        ", times (1+j) for annuity-due" if timing == "due" else "")
    return _report(want, items, {"deferred": deferred_years, "flow": {"amount": items["first_payment"],
                                                                     "growth": items["growth"]}},
                   timing, formula, payments_per_year, rate_type, m, perpetuity)


TOOLS = [level_annuity, arithmetic_annuity, geometric_annuity]
