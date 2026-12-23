"""Section 4. Bonds. Settlement is always on a coupon date, as in the syllabus."""
from typing import List, Optional

from pydantic import BaseModel, Field

from maths_tools import _a

from .core import (CashFlow, Problem, RateType, annual, answer, express, find, find_rate, present_value, rate_name,
                   tool)


def _price(face, coupon_rate, per_year, redemption, n, j):
    return face * coupon_rate / per_year * _a(n, j) + redemption * (1 + j) ** -n


def _yield_per_coupon(yield_rate, rate_type, m, per_year):
    return (1 + annual(yield_rate, rate_type, m or per_year)) ** (1 / per_year) - 1


def _spread_out(face, coupon_rate, per_year, redemption, n, j):
    flows = [CashFlow(time=n, amount=redemption)]
    if coupon_rate and n >= 1:
        flows.append(CashFlow(time=1, amount=face * coupon_rate / per_year, count=round(n)))
    return present_value(flows, j)


@tool
def bond(face: float = 1000, coupon_rate: Optional[float] = None, redemption: Optional[float] = None,
         years: Optional[float] = None, price: Optional[float] = None, yield_rate: Optional[float] = None,
         yield_type: RateType = "nominal", yield_m: float = 0, coupons_per_year: float = 2,
         find_item: str = "price", coupon_number: Optional[int] = None) -> dict:
    """A bond bought on a coupon date. Give everything except the item to find.

    coupon_rate: annual rate, e.g. 0.08 with coupons_per_year 2 pays 4% of face each half-year.
    redemption: leave out if redeemable at par (face).
    yield_rate: annual. yield_type "nominal" is convertible yield_m times a year. yield_m 0 means the same as
        coupons_per_year. Use "effective" for an annual effective yield.
    find_item: price, yield_rate, coupon_rate, redemption or years.
    coupon_number: also give the book value just after this coupon, and the premium amortized or
        discount accumulated in it.
    """
    per_year = coupons_per_year
    items = {"price": price, "yield_rate": yield_rate, "coupon_rate": coupon_rate, "years": years}
    if find_item != "redemption" and redemption is None:
        redemption = face
    items["redemption"] = redemption
    if find_item not in items:
        raise Problem(f"find_item must be one of {', '.join(items)}.")
    absent = [k for k, v in items.items() if v is None and k != find_item]
    if absent:
        raise Problem(f"Also give {', '.join(absent)}. With two unknowns, use solve_equations.")
    m = yield_m or per_year

    def value(**change):
        x = {**items, **change}
        j = _yield_per_coupon(x["yield_rate"], yield_type, m, per_year)
        return _price(face, x["coupon_rate"], per_year, x["redemption"], x["years"] * per_year, j)
    if find_item == "price":
        items["price"] = value()
    elif find_item == "yield_rate":
        i = find_rate(lambda r: value(yield_rate=express(r, yield_type, m)) - price)
        items["yield_rate"] = express(i, yield_type, m)
    elif find_item == "years":
        items["years"] = find(lambda t: value(years=t) - price, 0.01, 200, "term", 2000)
    else:
        zero, one = value(**{find_item: 0.0}), value(**{find_item: 1.0})
        items[find_item] = (price - zero) / (one - zero)
    j = _yield_per_coupon(items["yield_rate"], yield_type, m, per_year)
    n, coupon = items["years"] * per_year, face * items["coupon_rate"] / per_year
    gap = items["price"] - items["redemption"]
    result = {"found": find_item, **items, "face": face, "yield_symbol": rate_name(yield_type, m),
              "coupon": coupon, "number_of_coupons": n, "yield_per_coupon_period": j,
              "premium" if gap >= 0 else "discount": abs(gap)}
    if coupon_number is not None:
        if not 1 <= coupon_number <= n + 1e-9:
            raise Problem("coupon_number is outside the term of the bond.")
        before = _price(face, items["coupon_rate"], per_year, items["redemption"], n - coupon_number + 1, j)
        after = _price(face, items["coupon_rate"], per_year, items["redemption"], n - coupon_number, j)
        result["at_coupon"] = {"coupon_number": coupon_number, "book_value_before": before, "book_value_after": after,
                               "interest_earned": before * j,
                               "premium_amortized" if before >= after else "discount_accumulated": abs(before - after)}
    formula = "P = Fr a(n,j) + C v^n = C + (Fr - Cj) a(n,j); BV_k = Fr a(n-k,j) + C v^(n-k); I_k = j BV_(k-1)"
    if abs(n - round(n)) > 1e-6:
        result["note"] = "The term is not a whole number of coupon periods. Check the inputs."
        return answer(result, formula)
    return answer(result, formula, items["price"],
                  _spread_out(face, items["coupon_rate"], per_year, items["redemption"], round(n), j),
                  "each coupon and the redemption discounted separately")


class CallPeriod(BaseModel):
    """Coupon dates on which the bond can end, all with the same amount paid."""
    first_coupon: int = Field(description="First coupon number at which it can end")
    last_coupon: int = Field(description="Last coupon number at which it can end")
    redemption: float = Field(description="Amount paid if it ends then, without the coupon")
    every: int = Field(default=1, description="2 if only every other coupon date")


@tool
def callable_bond(face: float, coupon_rate: float, call_periods: List[CallPeriod],
                  yield_rate: Optional[float] = None, price: Optional[float] = None,
                  yield_type: RateType = "nominal", yield_m: float = 0, coupons_per_year: float = 2) -> dict:
    """A callable bond. Every possible end date is tried, and the worst one for the investor is used.

    call_periods: include maturity as its own period, e.g. a 20-year half-yearly bond callable at 1200 from year 15
        to just before maturity: [{"first_coupon": 30, "last_coupon": 39, "redemption": 1200},
        {"first_coupon": 40, "last_coupon": 40, "redemption": 1100}].
    Give yield_rate to find the highest price that guarantees at least that yield (the lowest of the prices).
    Give price to find the lowest yield the investor can earn (the lowest of the yields).
    """
    if (yield_rate is None) == (price is None):
        raise Problem("Give either yield_rate or price, not both.")
    dates = []
    for c in call_periods:
        c = c if isinstance(c, CallPeriod) else CallPeriod(**c)
        if not 1 <= c.first_coupon <= c.last_coupon <= 1000 or c.every < 1:
            raise Problem("Check the coupon numbers in call_periods.")
        dates += [(n, c.redemption) for n in range(c.first_coupon, c.last_coupon + 1, c.every)]
    m = yield_m or coupons_per_year
    rows = []
    for n, c in dates:
        if yield_rate is not None:
            j = _yield_per_coupon(yield_rate, yield_type, m, coupons_per_year)
            value = _price(face, coupon_rate, coupons_per_year, c, n, j)
        else:
            j = find(lambda r: _price(face, coupon_rate, coupons_per_year, c, n, r) - price, -0.2, 1, "yield")
            value = express((1 + j) ** coupons_per_year - 1, yield_type, m)
        rows.append((value, n, c, j))
    worst, n, c, j = min(rows)
    what = "price" if yield_rate is not None else "yield_rate"
    ends = {row[1]: row for row in (rows[0], rows[-1], min(rows), max(rows))}
    result = {"found": what, what: worst, "worst_case_coupon_number": n, "worst_case_redemption": c,
              "yield_symbol": rate_name(yield_type, m), "end_dates_tried": len(rows),
              "compare": [{"coupon_number": r[1], "redemption": r[2], what: r[0]} for r in ends.values()]}
    return answer(result, "P = min over the possible call dates of Fr a(n,j) + C_n v^n",
                  worst if what == "price" else price,
                  _spread_out(face, coupon_rate, coupons_per_year, c, n, j), "worst case discounted payment by payment")


@tool
def bond_with_reinvestment(price: float, face: float, coupon_rate: float, years: float,
                           redemption: Optional[float] = None, coupons_per_year: float = 2,
                           reinvestment_rate: Optional[float] = None, overall_yield: Optional[float] = None,
                           rate_type: RateType = "effective", m: float = 1) -> dict:
    """Coupons reinvested at another rate. Give reinvestment_rate or overall_yield to find the other.

    Both rates use the same rate_type and m. overall_yield compares the price paid with the total at the end.
    """
    if (reinvestment_rate is None) == (overall_yield is None):
        raise Problem("Give either reinvestment_rate or overall_yield, not both.")
    redemption = face if redemption is None else redemption
    n, coupon = years * coupons_per_year, face * coupon_rate / coupons_per_year

    def total(i):
        j = (1 + i) ** (1 / coupons_per_year) - 1
        return coupon * _a(n, j) * (1 + j) ** n + redemption
    if reinvestment_rate is not None:
        i = annual(reinvestment_rate, rate_type, m)
        overall_yield = express((total(i) / price) ** (1 / years) - 1, rate_type, m)
        found = "overall_yield"
    else:
        goal = price * (1 + annual(overall_yield, rate_type, m)) ** years
        i = find_rate(lambda r: total(r) - goal)
        reinvestment_rate, found = express(i, rate_type, m), "reinvestment_rate"
    by_coupon = sum(coupon * (1 + i) ** (years - k / coupons_per_year) for k in range(1, round(n) + 1)) + redemption
    return answer({"found": found, "accumulated_value": total(i), "reinvestment_rate": reinvestment_rate,
                   "overall_yield": overall_yield, "rate_symbol": rate_name(rate_type, m)},
                  "P(1 + i)^n = Fr s(n, j) + C", total(i), by_coupon, "each coupon accumulated separately")


TOOLS = [bond, callable_bond, bond_with_reinvestment]
