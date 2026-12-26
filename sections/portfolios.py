"""Section 5. General cash flows, portfolios, and asset liability management."""
import math
from itertools import combinations
from typing import List, Optional

from pydantic import BaseModel, Field

from maths_tools import _linear_solve

from .core import (CashFlow, Problem, RateType, annual, answer, express, find_rate, flow_list, present_value,
                   rate_name, spread, tool)


def _measures(flows, i):
    v, d, c = [], [], []
    for t, a in spread(flows, i):
        pv = a * (1 + i) ** -t
        v.append(pv)
        d.append(t * pv)
        c.append(t * t * pv)
    p = math.fsum(v)
    if abs(p) < 1e-12:
        raise Problem("The present value is zero, so duration has no meaning.")
    mac, square = math.fsum(d) / p, math.fsum(c) / p
    return {"present_value": p, "macaulay_duration": mac, "modified_duration": mac / (1 + i),
            "macaulay_convexity": square, "modified_convexity": (square + mac) / (1 + i) ** 2}


@tool
def npv_and_yield(cash_flows: List[CashFlow], rate: Optional[float] = None, rate_type: RateType = "effective",
                  m: float = 1, reinvestment_rate: Optional[float] = None, horizon: Optional[float] = None) -> dict:
    """Net present value and yield rate (internal rate of return) of a project or investment.

    Money paid out is negative, money received is positive.
    rate: the rate for the net present value. Leave out if only the yield is wanted.
    reinvestment_rate: if receipts are reinvested at another rate until horizon (years), the yield then compares
        the money paid in with the total held at horizon. Annual effective.
    """
    flows = flow_list(cash_flows)
    result = {}
    if reinvestment_rate is not None:
        if horizon is None:
            raise Problem("Give horizon, the time until which receipts are reinvested.")
        pays = [f for f in flows if f.amount < 0]
        gets = [f for f in flows if f.amount >= 0]
        total = present_value(gets, reinvestment_rate) * (1 + reinvestment_rate) ** horizon
        flows = pays + [CashFlow(time=horizon, amount=total)]
        result["total_held_at_horizon"] = total
    if rate is not None:
        result["net_present_value"] = present_value(flows, annual(rate, rate_type, m))
    try:
        i = find_rate(lambda r: present_value(flows, r))
        result.update(yield_rate=express(i, rate_type, m), rate_symbol=rate_name(rate_type, m),
                      effective_annual_yield=i)
    except Problem as problem:
        if rate is None:
            raise
        result["yield_rate"] = str(problem)
    return answer(result, "NPV = sum of C_t v^t; the yield rate makes NPV = 0")


@tool
def duration_and_convexity(cash_flows: List[CashFlow], rate: float, rate_type: RateType = "effective",
                           m: float = 1) -> dict:
    """Present value, duration and convexity of any cash flows, including perpetuities.

    For a coupon bond give two entries: the coupons as a series, and the redemption.
    Here "duration" means Macaulay and "convexity" means modified, unless the question says otherwise.
    """
    i = annual(rate, rate_type, m)
    x = _measures(cash_flows, i)
    h = 1e-5
    slope = (present_value(cash_flows, i + h) - present_value(cash_flows, i - h)) / (2 * h)
    out = answer({**x, "effective_annual_rate": i},
                 "D_mac = sum t C_t v^t / P; D_mod = D_mac/(1+i) = -P'/P; C_mod = P''/P = (C_mac + D_mac)/(1+i)^2")
    second = -slope / x["present_value"]
    out["check"] = {"passed": abs(second - x["modified_duration"]) <= 1e-4 * max(1, abs(second)),
                    "how": "-P'(i)/P(i) found numerically", "second_route": round(second, 6)}
    return out


@tool
def approximate_price_change(present_value_now: float, rate_now: float, new_rate: float,
                             macaulay_duration: Optional[float] = None,
                             modified_duration: Optional[float] = None) -> dict:
    """Both first-order approximations of a price after a change in yield. Give either duration. Rates are annual effective."""
    if (macaulay_duration is None) == (modified_duration is None):
        raise Problem("Give either macaulay_duration or modified_duration, not both.")
    if macaulay_duration is None:
        macaulay_duration = modified_duration * (1 + rate_now)
    modified_duration = macaulay_duration / (1 + rate_now)
    by_mod = present_value_now * (1 - (new_rate - rate_now) * modified_duration)
    by_mac = present_value_now * ((1 + rate_now) / (1 + new_rate)) ** macaulay_duration
    return answer({"first_order_modified": by_mod, "first_order_macaulay": by_mac,
                   "percent_change_modified": 100 * (by_mod / present_value_now - 1),
                   "percent_change_macaulay": 100 * (by_mac / present_value_now - 1),
                   "macaulay_duration": macaulay_duration, "modified_duration": modified_duration},
                  "modified: P(i) = P(i0)[1 - (i - i0) D_mod]; Macaulay: P(i) = P(i0) [(1+i0)/(1+i)]^D_mac")


@tool
def yield_curve(spot_rates: Optional[List[float]] = None, forward_rates: Optional[List[float]] = None,
                zero_coupon_prices: Optional[List[float]] = None, cash_flows: Optional[List[CashFlow]] = None) -> dict:
    """Spot rates, one-year forward rates and present values on a yield curve.

    Give one list, for years 1, 2, 3, ... in order: spot_rates, or forward_rates (the first is the one-year rate now),
    or zero_coupon_prices per 1 of redemption. All annual effective.
    forward_rate_deferred[k] in the result is the one-year forward rate deferred k years.
    cash_flows: also value these at the spot rates, with payments at whole years.
    """
    given = [x for x in (spot_rates, forward_rates, zero_coupon_prices) if x]
    if len(given) != 1:
        raise Problem("Give exactly one of spot_rates, forward_rates and zero_coupon_prices.")
    if zero_coupon_prices:
        prices = list(zero_coupon_prices)
        if prices[0] > 2:
            raise Problem("Give zero_coupon_prices per 1 of redemption, e.g. 0.95.")
    elif spot_rates:
        prices = [(1 + s) ** -(k + 1) for k, s in enumerate(spot_rates)]
    else:
        prices, p = [], 1.0
        for f in forward_rates:
            p /= 1 + f
            prices.append(p)
    spots = [p ** (-1 / (k + 1)) - 1 for k, p in enumerate(prices)]
    forwards = [a / b - 1 for a, b in zip([1.0] + prices, prices)]
    result = {"spot_rates": spots, "forward_rate_deferred": dict(enumerate(forwards)), "zero_coupon_prices": prices}
    if not cash_flows:
        return answer(result, "(1+s_n)^n = (1+f_0)(1+f_1)...(1+f_(n-1)); f_k = (1+s_(k+1))^(k+1)/(1+s_k)^k - 1")
    by_spot = by_forward = 0.0
    for t, a in spread(cash_flows, 0.05):
        if abs(t - round(t)) > 1e-9 or not 0 <= round(t) <= len(prices):
            raise Problem("Payments must fall at whole years that the yield curve covers.")
        t = round(t)
        by_spot += a if t == 0 else a * (1 + spots[t - 1]) ** -t
        by_forward += a / math.prod(1 + f for f in forwards[:t])
    result["present_value"] = by_spot
    return answer(result, "PV = sum of C_t (1 + s_t)^-t", by_spot, by_forward, "discounted year by year at forward rates")


@tool
def immunization_check(assets: List[CashFlow], liabilities: List[CashFlow], rate: float,
                       rate_type: RateType = "effective", m: float = 1) -> dict:
    """Test the conditions for Redington and full immunization, and exact matching. Give all amounts as positive."""
    i = annual(rate, rate_type, m)
    a, b = _measures(assets, i), _measures(liabilities, i)

    def close(x, y):
        return abs(x - y) <= 5e-4 * max(1, abs(y))
    pv, d = close(a["present_value"], b["present_value"]), close(a["macaulay_duration"], b["macaulay_duration"])
    c = a["macaulay_convexity"] > b["macaulay_convexity"] * (1 + 1e-9)
    at, owed = {}, {}
    for book, flows in ((at, assets), (owed, liabilities)):
        for t, x in spread(flows, i):
            book[round(t, 6)] = book.get(round(t, 6), 0) + x
    due = [t for t, x in owed.items() if x]
    full = pv and d and len(due) == 1 and all(x >= 0 for x in at.values()) and min(at) < due[0] < max(at)
    full = full and any(x for t, x in at.items() if t < due[0]) and any(x for t, x in at.items() if t > due[0])
    exact = all(close(at.get(t, 0), owed.get(t, 0)) for t in set(at) | set(owed))
    return answer({"assets": a, "liabilities": b, "present_values_equal": pv, "durations_equal": d,
                   "asset_convexity_greater": c, "redington_immunized": pv and d and c, "fully_immunized": bool(full),
                   "exactly_matched": exact},
                  "Redington: PV_A = PV_L, D_A = D_L, C_A > C_L. Full: PV and duration equal, with one asset flow "
                  "before and one after each liability")


@tool
def immunize(liabilities: List[CashFlow], rate: float, time_1: float, time_2: Optional[float] = None,
             amount_1: Optional[float] = None, rate_type: RateType = "effective", m: float = 1) -> dict:
    """Find two asset cash flows (zero-coupon bonds) whose present value and duration match the liabilities.

    time_1, time_2: maturities in years. Both amounts are found.
    Or give time_1 and amount_1, and leave out time_2: the second amount and its time are found.
    maturity_amount is what the asset pays. price is what is invested in it today.
    """
    i = annual(rate, rate_type, m)
    x = _measures(liabilities, i)
    p, d = x["present_value"], x["macaulay_duration"]
    if time_2 is None:
        if amount_1 is None:
            raise Problem("Give time_2, or amount_1.")
        p1 = amount_1 * (1 + i) ** -time_1
        p2 = p - p1
        if p2 <= 0:
            raise Problem("The first asset is already worth more than the liabilities.")
        time_2 = (p * d - p1 * time_1) / p2
    else:
        if time_1 == time_2:
            raise Problem("The two assets need different times.")
        p2 = p * (d - time_1) / (time_2 - time_1)
        p1 = p - p2
    assets = [CashFlow(time=time_1, amount=p1 * (1 + i) ** time_1), CashFlow(time=time_2, amount=p2 * (1 + i) ** time_2)]
    got = _measures(assets, i)
    more = got["macaulay_convexity"] > x["macaulay_convexity"]
    return answer({"asset_1": {"time": time_1, "maturity_amount": assets[0].amount, "price": p1},
                   "asset_2": {"time": time_2, "maturity_amount": assets[1].amount, "price": p2},
                   "liability_present_value": p, "liability_duration": d, "asset_convexity_greater": more,
                   "redington_immunized": more and p1 >= 0 and p2 >= 0},
                  "A1 v^t1 + A2 v^t2 = PV_L and t1 A1 v^t1 + t2 A2 v^t2 = D_L PV_L",
                  p * d, got["present_value"] * got["macaulay_duration"], "duration of the two assets worked out again")


class MatchingBond(BaseModel):
    """A bond that can be bought in any amount."""
    name: str
    years: float
    coupon_rate: float = Field(default=0, description="Annual coupon rate. 0 for a zero-coupon bond")
    coupons_per_year: float = 1
    yield_rate: float = Field(description="Annual yield. If the bond sells at par, the same as coupon_rate")
    yield_type: RateType = "effective"
    yield_m: float = Field(default=1, description="Conversion periods a year, for nominal yields")


@tool
def exact_matching(liabilities: List[CashFlow], bonds: List[MatchingBond]) -> dict:
    """Match each liability exactly with bond payments (dedication), at the lowest cost.

    Every set of bonds that matches with no negative holding is compared, and the cheapest is returned.
    face_amount is the total face (par) value to buy.
    """
    bonds = [b if isinstance(b, MatchingBond) else MatchingBond(**b) for b in bonds]
    owed = {}
    for t, x in spread(liabilities, 0.05):
        owed[round(t, 6)] = owed.get(round(t, 6), 0) + x
    pays, price = [], []
    for b in bonds:
        n, flows = round(b.years * b.coupons_per_year), {}
        for k in range(1, n + 1):
            flows[round(b.years - (n - k) / b.coupons_per_year, 6)] = b.coupon_rate / b.coupons_per_year
        flows[round(b.years, 6)] = flows.get(round(b.years, 6), 0) + 1
        i = annual(b.yield_rate, b.yield_type, b.yield_m)
        pays.append(flows)
        price.append(math.fsum(a * (1 + i) ** -t for t, a in flows.items()))
    times = sorted(set(owed) | {t for f in pays for t in f})
    if len(bonds) > 12 or len(times) > 30:
        raise Problem("Use at most 12 bonds and 30 payment dates.")
    best = None
    for size in range(1, min(len(bonds), len(times)) + 1):
        for pick in combinations(range(len(bonds)), size):
            rows = [[pays[k].get(t, 0.0) for k in pick] for t in times]
            goal = [owed.get(t, 0.0) for t in times]
            normal = [[sum(r[a] * r[b] for r in rows) for b in range(size)] for a in range(size)]
            held = _linear_solve(normal, [sum(r[a] * g for r, g in zip(rows, goal)) for a in range(size)])
            if held is None or min(held) < -1e-7 or any(
                    abs(sum(x * h for x, h in zip(r, held)) - g) > 1e-6 * max(1, abs(g)) for r, g in zip(rows, goal)):
                continue
            cost = sum(h * price[k] for h, k in zip(held, pick))
            if best is None or cost < best[0] - 1e-9:
                best = cost, dict(zip(pick, held))
    if best is None:
        raise Problem("These bonds cannot match the liabilities exactly.")
    cost, held = best
    return answer({"total_cost": cost, "buy": [{"name": bonds[k].name, "face_amount": h, "cost": h * price[k]}
                                               for k, h in held.items()]},
                  "Work back from the last liability: each bond's coupon plus redemption meets what is due")


TOOLS = [npv_and_yield, duration_and_convexity, approximate_price_change, yield_curve, immunization_check, immunize,
         exact_matching]
