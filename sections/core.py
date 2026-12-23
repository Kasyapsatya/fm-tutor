"""What all five sections share: interest rates, a timeline of cash flows, and a root finder.

Conventions follow the SOA's Exam FM notation note:
  i effective annual rate, i^(m) nominal rate, d discount rate, d^(m) nominal discount rate,
  delta force of interest, v = 1/(1+i). Times are in years. Rates are decimals and annual.
"""
import math
from typing import List, Literal, Optional

from pydantic import BaseModel, Field

import maths_tools

RateType = Literal["effective", "nominal", "discount", "nominal_discount", "force"]
FOREVER = 100_000


class Problem(ValueError):
    """Something the agent can fix. The message is sent back to it."""


def annual(rate: float, rate_type: str = "effective", m: float = 1) -> float:
    """The effective annual rate i that is equivalent to the rate given."""
    if rate is None:
        raise Problem("Give the rate.")
    if abs(rate) >= 1.5 and rate_type != "force":
        raise Problem("Give rates as decimals: 6% is 0.06.")
    if m <= 0:
        raise Problem("m, the number of conversion periods a year, must be above 0.")
    try:
        i = {"effective": lambda: rate,
             "nominal": lambda: (1 + rate / m) ** m - 1,
             "discount": lambda: 1 / (1 - rate) - 1,
             "nominal_discount": lambda: (1 - rate / m) ** -m - 1,
             "force": lambda: math.exp(rate) - 1}[rate_type]()
    except (ZeroDivisionError, OverflowError, KeyError):
        raise Problem(f"That is not a valid {rate_type} rate.")
    if isinstance(i, complex) or not -1 < i < 100:
        raise Problem(f"That is not a valid {rate_type} rate.")
    return i


def express(i: float, rate_type: str = "effective", m: float = 1) -> float:
    """Write the effective annual rate i as another type of rate."""
    return {"effective": lambda: i,
            "nominal": lambda: m * ((1 + i) ** (1 / m) - 1),
            "discount": lambda: i / (1 + i),
            "nominal_discount": lambda: m * (1 - (1 + i) ** (-1 / m)),
            "force": lambda: math.log1p(i)}[rate_type]()


def rate_name(rate_type: str, m: float) -> str:
    return {"effective": "i", "nominal": f"i^({m:g})", "discount": "d",
            "nominal_discount": f"d^({m:g})", "force": "delta"}[rate_type]


# ── Timeline ─────────────────────────────────────────────────────────────────
class CashFlow(BaseModel):
    """One payment, or a regular series of payments."""
    time: float = Field(description="Time of the first payment, in years from time 0. End of month 1 is 0.083333333")
    amount: float = Field(default=0, description="First payment. Use a minus sign for money going the other way")
    count: int = Field(default=1, description="Number of payments in the series. 0 means it never ends (a perpetuity)")
    payments_per_year: float = Field(default=1, description="12 monthly, 2 half-yearly, 0.5 every two years")
    step: float = Field(default=0, description="Amount added to each later payment")
    growth: float = Field(default=0, description="Rate at which each later payment grows, 0.02 for 2%")
    unknown_multiple: float = Field(default=0, description="If this payment is an unknown X, put 1. For 2X put 2. "
                                                           "A series keeps the same growth")


def flow_list(flows) -> List[CashFlow]:
    flows = [f if isinstance(f, CashFlow) else CashFlow(**f) for f in flows]
    if not flows:
        raise Problem("Give at least one cash flow.")
    for f in flows:
        if f.payments_per_year <= 0 or not 0 <= f.count <= 5000:
            raise Problem("payments_per_year must be above 0, and count from 0 to 5000.")
        if f.step and f.growth:
            raise Problem("Use step or growth in one series, not both.")
    return flows


def spread(flows, i: float, unknown: bool = False):
    """Every payment as (time, amount). A perpetuity runs until its payments are worth nothing."""
    for f in flow_list(flows):
        first = f.unknown_multiple if unknown else f.amount
        step = 0.0 if unknown else f.step
        if unknown and f.unknown_multiple and f.step:
            raise Problem("For an unknown X in a series that rises by a fixed amount, "
                          "enter the X part and the rising part as two series.")
        if not first and not step:
            continue
        ratio = (1 + f.growth) * (1 + i) ** (-1 / f.payments_per_year)
        if not f.count and ratio >= 1:
            raise Problem("This perpetuity has no finite value: it grows at least as fast as the interest rate.")
        factor = 1.0
        for k in range(f.count or FOREVER):
            yield f.time + k / f.payments_per_year, (first + step * k) * factor
            factor *= 1 + f.growth
            if not f.count and ratio ** k * (k + 1) < 1e-13:
                break
        else:
            if not f.count:
                raise Problem("The interest rate is too close to the growth rate for this perpetuity.")


class RatePeriod(BaseModel):
    """A stretch of time with one interest rate."""
    until: float = Field(description="Year in which this rate stops applying. Use 9999 for the last one")
    rate: float = Field(default=0, description="The rate, as a decimal")
    rate_type: RateType = "effective"
    m: float = Field(default=1, description="Conversion periods a year, for nominal rates")
    force: str = Field(default="", description='A force of interest that varies with time t, e.g. "0.02*t" or '
                                               '"1/(8+t)". Leave empty to use rate')


def log_growth(rates, start: float, end: float) -> float:
    """The integral of the force of interest from start to end."""
    if end < start:
        return -log_growth(rates, end, start)
    total, at = 0.0, start
    begins = -math.inf
    for p in rates:
        p = p if isinstance(p, RatePeriod) else RatePeriod(**p)
        if p.until <= begins:
            raise Problem("List the rate periods in order of time.")
        begins = p.until
        stop = min(end, p.until)
        if stop <= at:
            continue
        if p.force:
            out = maths_tools.calculus(p.force, "t", "integral", lower=at, upper=stop)
            if "error" in out:
                raise Problem(out["error"])
            total += out["result"]["value"]
        else:
            total += math.log1p(annual(p.rate, p.rate_type, p.m)) * (stop - at)
        at = stop
        if at >= end:
            return total
    if at < end - 1e-9:
        raise Problem("The rate periods stop before the last cash flow.")
    return total


def present_value(flows, i: float, unknown: bool = False) -> float:
    return math.fsum(a * (1 + i) ** -t for t, a in spread(flows, i, unknown))


# ── Finding one missing item ─────────────────────────────────────────────────
def find(f, low: float, high: float, what: str, points: int = 400) -> float:
    """The value between low and high where f is zero. Refuses to guess if there are several."""
    def g(x):
        try:
            y = f(x)
        except (Problem, ZeroDivisionError, OverflowError, ValueError):
            return None
        return y if isinstance(y, (int, float)) and math.isfinite(y) else None
    found, x0, y0 = [], low, g(low)
    if y0 == 0:
        found.append(low)
    for k in range(1, points + 1):
        x1 = low + (high - low) * k / points
        y1 = g(x1)
        if y1 == 0:
            found.append(x1)
        elif y0 is not None and y1 is not None and y0 * y1 < 0:
            a, b, ya = x0, x1, y0
            for _ in range(80):
                mid = (a + b) / 2
                ym = g(mid)
                if ym is None:
                    break
                if ya * ym <= 0:
                    b = mid
                else:
                    a, ya = mid, ym
            found.append((a + b) / 2)
        x0, y0 = x1, y1
    if not found:
        raise Problem(f"No {what} fits those numbers. Check the timing, the signs and the rate type.")
    if len(found) > 1:
        raise Problem(f"More than one {what} fits: {', '.join(f'{x:.6g}' for x in found)}. "
                      "Use the question to choose, and check it with evaluate.")
    return found[0]


def find_rate(f) -> float:
    """An effective annual rate. The usual range is searched first, then a wider one."""
    try:
        return find(f, 0.0001, 0.6, "interest rate")
    except Problem as problem:
        if "More than one" in str(problem):
            raise
    return find(f, -0.5, 3, "interest rate", 3000)


def missing(**items) -> str:
    """The name of the one item left out."""
    names = [k for k, v in items.items() if v is None]
    if len(names) != 1:
        raise Problem(f"Leave out exactly one of {', '.join(items)}: the one to find. "
                      f"You left out {', '.join(names) or 'none'}.")
    return names[0]


def tidy(x, places: int = 8):
    if isinstance(x, dict):
        return {k: tidy(v, places) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [tidy(v, places) for v in x]
    return round(x, places) if isinstance(x, float) else x


def answer(result: dict, formula: str, first: Optional[float] = None, second: Optional[float] = None,
           how: str = "") -> dict:
    """What every tool returns: the result, the SOA formula, and the same number by a second route."""
    out = {"result": tidy(result), "formula": formula}
    if second is not None:
        ok = abs(first - second) <= 1e-6 * max(1.0, abs(first))
        out["check"] = {"passed": ok, "how": how, "second_route": tidy(second)}
    return out


def tool(function):
    """Turn a Problem into an error message the agent can read, and act on."""
    from functools import wraps

    @wraps(function)
    def safe(*args, **kwargs):
        try:
            return function(*args, **kwargs)
        except Problem as problem:
            return {"error": str(problem)}
        except (ZeroDivisionError, OverflowError, ValueError, TypeError) as problem:
            return {"error": f"Those inputs do not work: {problem}"}
    return safe
