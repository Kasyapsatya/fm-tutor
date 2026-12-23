"""Can the tools reach the SOA's published answers?

  python soa_checks.py          run every check
  python soa_checks.py 25 187   run some of them

Each entry holds a sample question's number, the letter in the SOA's published solutions, the five choices, and
the tool calls that answer it. The questions themselves are the SOA's: read them on soa.org.
A person wrote these tool calls. So this shows that the tools are enough, not that a model will choose them.
"""
import sys

from maths_tools import evaluate, scan, solve_equations
from sections.annuities import arithmetic_annuity, geometric_annuity, level_annuity
from sections.bonds import bond, bond_with_reinvestment, callable_bond
from sections.loans import level_loan, refinance_loan, varying_loan
from sections.portfolios import (approximate_price_change, duration_and_convexity, exact_matching, immunization_check,
                                 immunize, npv_and_yield, yield_curve)
from sections.time_value import changing_rates, equation_of_value, single_payment


def use(tool, **inputs):
    """Call a tool the way the agent does, and refuse an error or a failed check."""
    out = tool(**inputs)
    if "error" in out:
        raise AssertionError(f"{tool.__name__}: {out['error']}")
    if isinstance(out.get("check"), dict) and not out["check"]["passed"]:
        raise AssertionError(f"{tool.__name__}: its own check failed")
    return out["result"]


def ev(expression, **values):
    return use(evaluate, expression=expression, values=values)["value"]


def solve(equation, name, low, high):
    found = use(solve_equations, equations=[equation], unknowns=[name], lower=[low], upper=[high])
    assert found["how_many"] == 1, found
    return found["solutions"][0][name]


def solve2(equations, names, low, high):
    return use(solve_equations, equations=equations, unknowns=names, lower=low, upper=high)["solutions"][0]


def pay(time, amount=0, count=1, per=1, step=0, growth=0, x=0):
    return dict(time=time, amount=amount, count=count, payments_per_year=per, step=step, growth=growth,
                unknown_multiple=x)


SEMI, MONTHLY, QUARTERLY = (dict(rate_type="nominal", m=m) for m in (2, 12, 4))
CASES = {}


def case(number, letter, choices, call):
    CASES[number] = letter, choices, call


# ── 1 to 50 ──────────────────────────────────────────────────────────────────
case(1, "C", (.0388, .0392, .0396, .0404, .0414), lambda: use(
    single_payment, present=100, future=use(single_payment, present=100, years=7.25, rate=.04, **SEMI)["future"],
    years=7.25, rate_type="force")["rate"])
case(2, "E", (4695, 5070, 5445, 5820, 6195), lambda: ev(
    "100*sdue(10,j)", j=solve("sdue(10,j) = 5*sdue(5,j)", "j", .001, 2)))
case(3, "C", (.0906, .0926, .0946, .0966, .0986), lambda: solve("100*(1+i/2)**15*i/2 = 200*i/2", "i", .001, 1))
case(4, "C", (17, 18, 19, 20, 21), lambda: solve(
    "Ia(n,0.105)/1.105 + n/0.105*1.105**(-(n+1)) = 77.1", "n", 1, 60))
case(5, "C", (1519, 1819, 2085, 2273, 2431), lambda: use(
    equation_of_value, cash_flows=[pay(1, 160, 10, step=-6)], rate=.09, value_at=10)["value"])
case(6, "D", (32, 57, 70, 97, 117), lambda: use(varying_loan, loan=1000, rate=.1, blocks=[
    dict(count=10, interest_multiple=1.5), dict(count=10, unknown=True)])["X"])
case(7, "B", (632, 642, 651, 660, 667), lambda: use(
    bond, face=10000, coupon_rate=.08, years=10, yield_rate=.06, coupons_per_year=1, coupon_number=7
)["at_coupon"]["interest_earned"])
case(8, "A", (54, 64, 74, 84, 94), lambda: use(
    geometric_annuity, present_value=use(level_annuity, payment=100, rate=.08, perpetuity=True)["present_value"],
    growth=.08, rate=.08, number_of_payments=25)["first_payment"])
case(9, "C", (.0433, .0443, .0453, .0463, .0473), lambda: solve(
    "10*(1-d/4)**(-40)*1.03**40 + 20*1.03**30 = 100", "d", .001, .5))
case(10, "E", (385, 485, 585, 685, 785), lambda: (lambda a3, a6: solve(
    f"(100*{a3} + X)*({a6}/{a3} - 1) = X", "X", 1, 5000))(*[use(
        changing_rates, cash_flows=[pay(0, 1)], rates=[dict(until=99, force="t**2/100")], value_at=t)["value"]
        for t in (3, 6)]))
case(11, "A", (4.0, 4.2, 4.4, 4.6, 4.8), lambda: 100 * solve(
    "10*a(5,0.092) + 10*(1+k)/(0.092-k)*1.092**(-5) = 167.5", "k", 0, .09))
case(12, "B", (.0875, .09, .0925, .095, .0975), lambda: solve(
    f"{use(level_loan, loan=2000, number_of_payments=10, rate=.0807)['payment'] * 10} = 2000 + 200*55*i",
    "i", .01, .5))
case(13, "B", (6750, 6890, 6940, 7030, 7340), lambda: use(
    varying_loan, rate=.09, **MONTHLY, payments_per_year=12, payment_numbers=[40],
    blocks=[dict(count=60, amount=1000, growth=-.02)])["schedule"][0]["balance_after"])
case(14, "C", (.1125, .1175, .1225, .1275, .1325), lambda: solve("98*(2**3-1)/i + 98*(2**2-1)/i = 8000", "i", .01, 1))
case(15, "B", (2680, 2730, 2780, 2830, 2880), lambda: use(
    arithmetic_annuity, first_payment=2, step=2, number_of_payments=60, rate=.09, **QUARTERLY,
    payments_per_year=12)["present_value"])
case(16, "A", (.035, .04, .045, .05, .055), lambda: solve(
    "100 + 200*0.76 + 300*0.76**2 = 600*(1+i)**(-10)", "i", .001, 1))
case(17, "A", (111, 116, 121, 126, 131), lambda: 20000 / use(
    changing_rates, cash_flows=[], rates=[dict(until=99, force="1/(8+t)")], value_at=10, continuous_payment="8+t",
    continuous_to=10)["value"])
case(18, "D", (1019, 1029, 1050, 1055, 1072), lambda: ev("1031.25*(1-0.5889**2) + 381.5"))
case(19, "D", (5400, 5420, 5440, 5460, 5480), lambda: use(equation_of_value, rate=.1, cash_flows=[
    pay(0, -4000), pay(1, 2000), pay(2, 4000), pay(0, -2000), pay(1, -4000), pay(2, x=1)])["X"])
case(20, "D", (.24, .28, .32, .36, .40), lambda: ev("w**2", w=solve("1 - w = 0.4", "w", 0, 1)))
case(21, "D", (8718, 8728, 8738, 8748, 8758), lambda: ev("5000*(1.06**10-1) + 5000*0.06*10") + use(
    level_loan, loan=5000, number_of_payments=10, rate=.12, **SEMI, payments_per_year=2)["total_interest"])
case(22, "E", (28, 31.3, 34.6, 36.7, 38.9), lambda: ev(
    "100*(1+i)**10*i", i=solve("100*(1+i)**10 = 50*(1+i)**16", "i", .01, 1)))
case(24, "B", (31.6, 32.6, 33.6, 34.6, 35.6), lambda: use(
    level_annuity, payment=1, payments_per_year=3, perpetuity=True, rate=use(
        level_annuity, payment=10, payments_per_year=1 / 3, present_value=32, perpetuity=True)["rate"])["present_value"])
case(25, "D", (6610, -14760, -18910, -1310, 0), lambda: ev("822703*0.05*s(4,0.045) + 822703 - 1000000"))
case(26, "D", (87900, 102500, 114600, 122600), lambda: use(
    geometric_annuity, first_payment=5350, growth=.07, number_of_payments=20, rate=.05)["present_value"])
case(27, "C", (-1398, -699, 699, 1398, 2629), lambda: ev(
    "T*1.05**(-4) - 100000", T=use(npv_and_yield, cash_flows=[pay(0, -100000), pay(3, 60000, 2)],
                                   reinvestment_rate=.04, horizon=4)["total_held_at_horizon"]))
BOND_28 = [pay(1, 60, 3), pay(3, 1000)]
case(28, "B", (906, 926, 930, 950, 1000), lambda: use(
    yield_curve, spot_rates=[.07, .08, .09], cash_flows=BOND_28)["present_value"])
case(29, "E", (.081, .083, .085, .087, .089), lambda: use(
    npv_and_yield, cash_flows=BOND_28 + [pay(0, -CASES[28][2]())])["yield_rate"])
case(30, "C", (7, 7.49, 7.56, 7.69, 8), lambda: ev("700/100*1.08"))
case(31, "C", (7, 9, 11, 19, 27), lambda: use(
    duration_and_convexity, cash_flows=[pay(1, 1, 0)], rate=.1)["macaulay_duration"])
case(32, "B", (27, 35, 44, 52, 58), lambda: use(
    duration_and_convexity, cash_flows=[pay(1, 1, 0, growth=.02)], rate=.05)["macaulay_duration"])
case(33, "A", (444, 454, 464, 474, 484), lambda: use(
    level_loan, payment=559.12 * 1.08, number_of_payments=4, rate=.08, payment_number=1)["split"]["principal"])
case(34, "B", (.095, .0975, .1, .1025, .105), lambda: use(
    bond_with_reinvestment, price=1000, face=1000, coupon_rate=.06, years=10, overall_yield=.07)["reinvestment_rate"])
case(35, "A", (324.7, 326.9, 328.1, 355.5, 450.7), lambda: use(
    level_annuity, accumulated_value=3000 / 9.65 * 1000, number_of_payments=300, rate=.08, **MONTHLY,
    payments_per_year=12, timing="due")["payment"])
# 37, 192: one number that tells the choices apart is made from the amounts asked for.
case(37, "D", (1 + .97561, 1.93809, .97561 + .94293, .93809 + .97561, .98345 + .97561), lambda: sum(b["face_amount"] for b in use(exact_matching, liabilities=[pay(.5, 1), pay(1, 1)], bonds=[
    dict(name="I", years=.5, coupon_rate=.08, coupons_per_year=2, yield_rate=.06, yield_type="nominal", yield_m=2),
    dict(name="II", years=1, coupon_rate=.05, coupons_per_year=2, yield_rate=.07, yield_type="nominal", yield_m=2),
])["buy"]))
case(38, "C", (2600, 2682, 2751, 2825, 3000), lambda: ev("1000/1.06 + 1000*a(2,0.07)"))
case(39, "A", (2584, 2697, 2801, 2907, 3000), lambda: ev("1000/1.06 + 2000/1.065/1.07**2"))
case(40, "C", (1400, 1420, 1440, 1460, 1480), lambda: solve(
    "0.04*X*a(30,0.03) + X*1.03**(-30) = 1722.25", "X", 100, 5000))
case(41, "B", (1251, 1262, 1278, 1286, 1295), lambda: use(
    callable_bond, face=1000, coupon_rate=.08, yield_rate=.06, call_periods=[
        dict(first_coupon=30, last_coupon=39, redemption=1200),
        dict(first_coupon=40, last_coupon=40, redemption=1100)])["price"])
case(42, "E", (1120, 1140, 1160, 1180, 1200), lambda: solve(
    "0.02*X*a(20,0.03) + X*1.03**(-20) = 1021.5", "X", 100, 5000))
case(43, "B", (.047, .049, .051, .053, .055), lambda: use(
    callable_bond, face=1100, coupon_rate=.04, price=1021.5, call_periods=[
        dict(first_coupon=10, last_coupon=19, redemption=1200),
        dict(first_coupon=20, last_coupon=20, redemption=1100)])["yield_rate"])
case(44, "C", (127000, 167800, 208600, 247900, 292800), lambda: use(
    immunize, liabilities=[pay(1, 35000, 15)], rate=.062, time_1=5, time_2=10)["asset_1"]["price"])
case(45, "A", (20689, 20716, 20775, 21147, 22137), lambda: use(varying_loan, rate=.07, blocks=[
    dict(count=8, amount=2000, growth=.03),
    dict(count=8, amount=2000 * 1.03 ** 7 * .97, growth=-.03)])["loan"])
case(47, "E", (13635, 13834, 16098, 19301, 21135), lambda: ev(
    "194.82*(1+i)**(-14)*s(40,i)", i=solve("194.82*(1+i)**5 = 306.69", "i", .01, 1)))
case(48, "A", (1239, 1647, 1820, 2319, 2924), lambda: use(
    level_loan, payment=699.68 * 1.0475 ** 4, number_of_payments=8, rate=.0475)["total_interest"])
case(49, "D", (668, 693, 702, 715, 742), lambda: use(
    refinance_loan, loan=22000, payment=450.30, rate=.084, **MONTHLY, payments_per_year=12, payments_made=18,
    new_rate=.048, new_number_of_payments=24)["new_payment"])
case(50, "C", (5.16, 5.35, 5.56, 5.77, 5.99), lambda: use(
    duration_and_convexity, cash_flows=[pay(.5, 190, 14, 2), pay(7, 5000)], rate=.076, **SEMI)["macaulay_duration"])

# ── 51 to 100 ────────────────────────────────────────────────────────────────
KRISHNA = dict(present_value_now=1000, rate_now=.072, new_rate=.08, macaulay_duration=7.959)
case(51, "A", (940.60, 942.88, 944.56, 947.03, 948.47), lambda: use(
    approximate_price_change, **KRISHNA)["first_order_modified"])
case(52, "E", (.048, .05, .052, .054, .056), lambda: use(
    yield_curve, zero_coupon_prices=[.9542, .90703, .85892])["forward_rate_deferred"][2])
case(53, "C", (.91, .93, .95, .97, 1), lambda: use(
    duration_and_convexity, cash_flows=[pay(0, 250, 8), pay(7, 5000)], rate=.05)["macaulay_duration"] / use(
    duration_and_convexity, cash_flows=[pay(1, 250, 7), pay(7, 5000)], rate=.05)["macaulay_duration"])
case(54, "A", (.8807, .8901, .8975, .9524, .9724), lambda: use(
    exact_matching, liabilities=[pay(1, 99), pay(2, 102), pay(3, 100)], bonds=[
        dict(name="A", years=1, coupon_rate=.07, yield_rate=.06), dict(name="B", years=2, yield_rate=.07),
        dict(name="C", years=3, coupon_rate=.05, yield_rate=.09)])["buy"][0]["face_amount"] / 100)
case(56, "D", (0, 146, 293, 586, 881), lambda: abs((lambda r: r["asset_1"]["maturity_amount"] - r["asset_2"][
    "maturity_amount"])(use(immunize, liabilities=[pay(4, 6000)], rate=.05, time_1=2, time_2=6))))
case(57, "A", (2807, 2873, 2902, 2976, 3019), lambda: (lambda r: r["asset_2"]["maturity_amount"] / (
    r["asset_2"]["time"] - 8))(use(
        immunize, liabilities=[pay(8, 12000)], rate=.03, time_1=5, amount_1=5000)))
case(58, "D", (.7307, .9670, 1, 1.0132, 1.3686), lambda: (lambda r: r["asset_1"]["maturity_amount"] / r["asset_2"][
    "maturity_amount"])(use(immunize, liabilities=[pay(5, 95000)], rate=.04, time_1=2, time_2=9)))
case(59, "D", (.042, .043, .081, .084, .086), lambda: solve("400*a(20,i/2) = 5341.12", "i", .001, 1))
case(60, "D", (.0472, .0575, .0635, .069, .0914), lambda: use(
    refinance_loan, loan=400000, number_of_payments=180, rate=.09, **MONTHLY, payments_per_year=12, payments_made=36,
    new_number_of_payments=144, new_payment=use(level_loan, loan=400000, number_of_payments=180, rate=.09, **MONTHLY,
                                                payments_per_year=12)["payment"] - 409.88)["new_rate"])
case(61, "D", (.022, .0234, .0353, .044, .0469), lambda: use(
    bond, coupon_rate=.05, years=30, redemption=800, find_item="yield_rate", price=use(
        bond, coupon_rate=.05, years=30, redemption=1200, yield_rate=.05)["price"])["yield_rate"])
case(62, "E", (276, 282, 285, 286, 288), lambda: 6 * use(
    scan, expression="1.03**k - 2*1.0025**(6*k)", variable="k", start=1, stop=200, find="first_at_least", target=0)["k"])
case(63, "A", (20.7, 21.7, 22.7, 23.7, 24.7), lambda: ev(
    "10*(1+K/25)**4", K=solve("(1+K/25)**4 = ((K+1)/K)**4", "K", .5, 50)))
case(65, "C", (561, 1226, 1430, 1488, 2240), lambda: use(
    level_loan, payment=3000, rate=.0816, payments_per_year=2, loan=use(
        level_annuity, payment=1000, number_of_payments=20, rate=.0816, timing="due"
    )["accumulated_value_at_end_of_term"] - 3000)["drop_payment"])
case(66, "D", (1.23, 1.56, 1.60, 1.74, 1.94), lambda: use(
    equation_of_value, cash_flows=[pay(1, x=1, count=0, per=1 / 3)], target=7.21, rate=.01 + use(
        level_annuity, payment=1, payments_per_year=.5, timing="due", present_value=7.21, perpetuity=True)["rate"])["X"])
case(67, "E", (842, 977, 1017, 1029, 1075), lambda: use(varying_loan, loan=10000, rate=.05, blocks=[
    dict(count=5, amount=100, step=100), dict(count=15, unknown=True)])["X"])
case(68, "C", (224, 284, 297, 312, 379), lambda: use(
    changing_rates, cash_flows=[pay(1, x=1, count=10)], value_at=15, target=5000,
    rates=[dict(until=10, rate=.06), dict(until=99, rate=.05)])["X"])
case(69, "E", (528, 534, 540, 546, 552), lambda: use(
    refinance_loan, loan=65000, number_of_payments=180, rate=.08, **MONTHLY, payments_per_year=12, payments_made=12,
    new_rate=.06, new_number_of_payments=168)["new_payment"])
case(70, "E", (1439, 1545, 1664, 1785, 1870), lambda: ev(
    "6000*1.05**18 - (750*s(18,0.07) - 6000*1.05**17)*1.07"))
case(71, "B", (914, 943, 1013, 1034, 1097), lambda: use(
    bond, coupon_rate=.09, years=20, redemption=1200, yield_rate=.1)["price"])
case(72, "A", (885, 892, 926, 965, 982), lambda: use(callable_bond, face=1000, coupon_rate=.1, yield_rate=.12, call_periods=[
    dict(first_coupon=2, last_coupon=20, redemption=1000, every=2)])["price"])
case(73, "C", (.095, .1, .115, .12, .125), lambda: use(
    yield_curve, spot_rates=[.075, .08, .085, .09, .095, .1])["forward_rate_deferred"][4])
case(74, "D", (-323440, -107170, 0, 60, 64090), lambda: 374500 - use(
    geometric_annuity, first_payment=ev("2000*a(12,0.005)"), growth=.02, number_of_payments=25, rate=.06, **MONTHLY,
    timing="due")["present_value"])
case(75, "A", (11, 12, 18, 24, 25), lambda: int(solve(
    "1700*1.006**(60-n) + 3400*1.006**(60-2*n) = 6500", "n", 0, 30)))
case(78, "D", (.0418, .044, .045, .0458, .0478), lambda: use(
    equation_of_value, cash_flows=[pay(0, 100, 5, .5)], value_at=10, target=use(
        changing_rates, cash_flows=[pay(0, 100, 5, .5)], value_at=10,
        rates=[dict(until=6, rate=.04), dict(until=99, rate=.05)])["value"])["rate"])
case(79, "C", (207, 223, 240, 245, 260), lambda: use(equation_of_value, rate=.08, cash_flows=[
    pay(0, x=1, count=216, per=12), pay(15, -25000, 4)])["X"])
TWO_RATES = [dict(until=10, rate=.1), dict(until=9999, rate=.08)]
case(80, "B", (16942, 17384, 17434, 17520, 18989), lambda: use(
    changing_rates, cash_flows=[pay(0, x=1, count=25)], rates=TWO_RATES, target=use(
        changing_rates, cash_flows=[pay(0, 15000, 0)], rates=TWO_RATES)["value"])["X"])
case(81, "A", (7.54, 10.04, 22.37, 34.49, 43.98), lambda: solve(
    "300*1.03**(-14) + 22.5*a(14,0.03) + X*Ia(14,0.03) = 1050.5", "X", 0, 100))
case(82, "D", (58283, 61197, 64021, 64257, 69211), lambda: use(
    arithmetic_annuity, first_payment=1000, step=500, number_of_payments=30, rate=.05, deferred_years=9)["present_value"])
case(83, "C", (760694, 783948, 797837, 805541, 821379), lambda: ev("50000*ga(30,i,0.03)*(1+i)", i=solve(
    "5000*(1+i)**30 = 50000*(1+i)", "i", .04, .5)))
case(84, "D", (.1, .102, .104, .106, .108), lambda: use(
    geometric_annuity, first_payment=2000, growth=.005, present_value=100000, payments_per_year=4, timing="due",
    perpetuity=True)["rate"])
case(85, "A", (27.03, 30.29, 34.83, 38.64, 42.41), lambda: ev("abar(10,0.06) + 1.06**(-10)/(ln(1.06)-ln(1.03))"))
case(86, "C", (23500, 24000, 24500, 25000, 25500), lambda: use(
    changing_rates, cash_flows=[pay(0, 10000), pay(3, x=1)], value_at=10, target=75000,
    rates=[dict(until=5, rate=.06), dict(until=99, force="1/(1+t)")])["X"])
case(87, "D", (79100, 176000, 321300, 959500, 1180300), lambda: use(
    level_loan, loan=15e6 * (1 - .055) ** -2, payment=1.2e6, rate=.055, rate_type="discount")["drop_payment"])
case(88, "C", (18, 20, 22, 24, 26), lambda: solve(
    "1 - w**2 = 0.1427*(1 - w**n)".replace("w", str(solve("1 - w**2 = 0.525*(1 - w**4)", "w", .5, .9999))), "n", 5, 60))
case(89, "C", (127, 215, 216, 228, 229), lambda: 60 + use(
    level_loan, rate=.06, **MONTHLY, payments_per_year=12, payment=ev("200000/a(360,0.005)"),
    loan=ev("200000*1.005**60 - 200000/a(360,0.005)*s(60,0.005) - 10000*s(60,0.005)/s(12,0.005)"))["number_of_payments"])
case(90, "D", (103500, 111700, 115200, 125200, 127500), lambda: use(
    varying_loan, loan=500000, rate=.08, rate_type="discount", blocks=[
        dict(count=4, amount=1000 * use(scan, expression="1000*k", variable="k", start=1, stop=500, find="first_at_least",
                                        target=use(level_loan, loan=500000, number_of_payments=5, rate=.08,
                                                   rate_type="discount")["payment"])["k"]),
        dict(count=1, unknown=True)])["X"])
case(91, "B", (15667, 16078, 16245, 16667, 17271), lambda: ev("100000/total(100/(100-k), k, 1, 6)"))
case(92, "D", (44000, 45250, 46500, 48000, 50000), lambda: 3600 / solve(
    "(3600/i/a(10,i) - 3600)*(1+i)**5 = 4871", "i", .01, .5))
case(93, "A", (9918, 9942, 9981, 10059, 10083), lambda: solve(
    "F*(0.035*a(50,j) + (1+j)**(-50)) = 10000".replace("j", str(ev("1.0705**0.5 - 1"))), "F", 1000, 50000))
case(94, "B", (.093, .0965, .1, .1035, .107), lambda: use(npv_and_yield, cash_flows=[
    pay(0, -8000), pay(1 / 12, 75 - 2000 * .08 / 12, 120, 12), pay(10, 8000)])["yield_rate"])
case(95, "B", (.0246, .0293, .0352, .0367, .04), lambda: solve(
    "1000*w + 52.8 = 1320*w + 1320*r".replace("w", str(solve("1000*w + 52.8 = 1100*w + 48.4", "w", 0, 1))), "r", 0, .2))
case(96, "A", (32.04, 32.68, 40.22, 48.48, 49.45), lambda: use(equation_of_value, rate=.04, target=582.53, cash_flows=[
    pay(.5, x=1.02, count=12, per=2, growth=.02), pay(6, 250)])["X"])
case(97, "E", (16, 17, 18, 19, 20), lambda: 4 + solve(
    "(1254.87*1.06 - 1277.38)*a(k,0.06) + 1890*1.06**(-k) = 1277.38", "k", 1, 60))
case(98, "A", (6.5, 7, 9.5, 12, 14), lambda: solve("(2500*0.04 - 87.5)*1.04**(-(n-3)) = 8.44", "n", 1, 80) / 2)
case(99, "C", (.04, .05, .06, .07, .08), lambda: use(
    yield_curve, forward_rates=[.04, .06, .08, .1, .12])["spot_rates"][2])
case(100, "B", (1.240, 1.369, 1.5, 1.93, 1.965), lambda: use(
    duration_and_convexity, cash_flows=[pay(0, 1, 4)], rate=solve(
        "total(k*(1+i)**(-k), k, 0, 2) = 0.93*adue(3,i)", "i", .001, 1))["macaulay_duration"])

# ── 101 to 150 ───────────────────────────────────────────────────────────────
case(101, "D", (2.2, 2.3, 3.1, 3.3, 3.4), lambda: use(duration_and_convexity, rate=.07, cash_flows=[
    pay(2, 40000), pay(3, 25000), pay(4, 100000)])["macaulay_duration"])
case(102, "C", (28.97, 29, 29.03, 29.07, 29.10), lambda: use(
    duration_and_convexity, cash_flows=[pay(0, 1, 0)], rate=solve("1/i = 30", "i", .01, 1))["modified_duration"])
case(104, "A", (75, 75.0001, 1138, 1138.0001, 1414), lambda: round(use(
    immunize, liabilities=[pay(1, 500), pay(4, 1000)], rate=.1, time_1=0, time_2=3)["asset_1"]["price"]))
case(105, "D", (697100, 698600, 700000, 701500, 702900), lambda: use(
    immunize, liabilities=[pay(8, 1e6)], rate=.04, time_1=6, amount_1=300000)["asset_2"]["maturity_amount"])
case(106, "A", (0, 1, 2, 3, 4), lambda: [use(
    immunization_check, rate=.07, liabilities=[pay(2, 573), pay(5, 701)],
    assets=[pay(t, p * 1.07 ** t) for t, p in book])["redington_immunized"] for book in (
        [(1, 500), (6, 500)], [(1, 572), (6, 428)], [(3, 182), (4, 1092)], [(3, 637), (4, 637)], [(3.5, 1000)])
].index(True))
case(108, "A", (3077, 6620, 465, 4156, 9232), lambda: use(
    immunize, liabilities=[pay(15.24, 9697 * 1.075 ** 15.24)], rate=.075, time_1=5, time_2=20)["asset_1"]["price"])
case(109, "E", (2145, 0, 1, 10000, 10804), lambda: {b["name"]: b["face_amount"] for b in use(
    exact_matching, liabilities=[pay(1, 11000), pay(2, 12100)], bonds=[
        dict(name="H", years=1, yield_rate=.1), dict(name="I", years=2, yield_rate=.11),
        dict(name="J", years=2, coupon_rate=.12, yield_rate=.12)])["buy"]}["J"])
case(110, "C", (41220, 41390, 41560, 41660, 41750), lambda: use(
    exact_matching, liabilities=[pay(1, 25000), pay(2, 20000)], bonds=[
        dict(name="1-year", years=1, coupon_rate=.0675, yield_rate=.0675),
        dict(name="2-year", years=2, coupon_rate=.045, yield_rate=.045),
        dict(name="zero", years=2, yield_rate=.05)])["total_cost"])
case(111, "E", (6, 7, 8, 9, 10), lambda: solve("1/0.05 - a(X,0.05) = 1.59*a(X,0.05)", "X", 1, 50))
case(112, "A", (1160, 1200, 1390, 1400, 1510), lambda: ev("1000*(1+2*y)", y=solve("ln(1.07) = y/(1+2*y)", "y", 0, 1)))
case(114, "B", (137.9, 142.8, 146.4, 150.6, 154.3), lambda: use(equation_of_value, rate=.08, cash_flows=[
    pay(0, x=1, count=252, per=12), pay(18, -20000, 4)])["X"])
case(115, "D", (5.36, 5.55, 8.7, 9.01, 9.33), lambda: ev(
    "sbar(7,i)", i=solve("abar(20,i) = 1.5*abar(10,i)", "i", .01, .5)))
case(117, "C", (1555, 1750, 1960, 2174), lambda: ev("21.8*s(n,0.109)", n=solve(
    "21.8*s(n,0.109) = 19208/(1.109**n - 1)", "n", 1, 100)))
case(118, "C", (2015, 2386, 2475, 2500, 2524), lambda: use(
    arithmetic_annuity, first_payment=2, step=2, number_of_payments=60, rate=.12, **MONTHLY,
    payments_per_year=12)["present_value"])
case(119, "E", (.0405, .0409, .0413, .0417, .0421), lambda: use(equation_of_value, target=475000, cash_flows=[
    pay(0, 300), pay(.5, 300, 0, 2, step=200)])["rate"])
case(120, "B", (100, 656, 695, 1767, 2222), lambda: use(
    arithmetic_annuity, first_payment=6, step=2, rate=.06, perpetuity=True)["present_value"])
case(121, "A", (183, 192, 205, 215, 225), lambda: use(equation_of_value, rate=.1025, cash_flows=[
    pay(0, x=-1, count=6, growth=.05), pay(1, 100, 0)])["X"])
case(122, "A", (1679, 1696, 1737, 1763, 1781), lambda: use(equation_of_value, rate=.05, target=45000, cash_flows=[
    pay(0, x=1, count=10), pay(10, x=1.015, count=0, growth=.015)])["X"])
case(123, "D", (604, 620, 640, 658, 678), lambda: use(
    geometric_annuity, growth=-.004, present_value=10000, rate=.06, rate_type="force", perpetuity=True)["first_payment"])
case(125, "D", (3204, 5675, 7073, 9744, 11746), lambda: use(varying_loan, loan=100000, rate=.1, blocks=[
    dict(count=10, interest_multiple=1), dict(count=10, interest_multiple=1.5), dict(count=10, unknown=True)])["X"])
case(126, "B", (616, 639, 642, 688, 696), lambda: use(
    level_loan, loan=4000 * 1.06 ** 4, payment=600, rate=.06)["balloon_payment"])
case(127, "C", (2739.5, 3078.5, 3427.5, 3467.5, 3484.5), lambda: use(varying_loan, loan=20000, rate=.11, blocks=[
    dict(count=5, unknown=True), dict(count=5, unknown=True, rate=.12)])["X"])
case(128, "A", (1660, 1760, 1870, 1970, 2080), lambda: ev("300*a(8,i)", i=solve(
    "(100*a(8,i) + 300*a(8,i)*(1+i)**(-8))*i = 125", "i", .01, ev("0.3**(-1/8) - 1"))))
case(129, "E", (780, 788, 1183, 1676, 1692), lambda: use(
    level_loan, loan=60000, payment=1400 + 600, rate=.12, **MONTHLY, payments_per_year=12)["drop_payment"])
case(130, "C", (54098, 55224, 55762, 56134, 56350), lambda: use(
    changing_rates, cash_flows=[pay(1 / 12, 1000, 48, 12)], value_at=4,
    rates=[dict(until=2, rate=.06, **MONTHLY), dict(until=99, rate=.08, **MONTHLY)])["value"])
case(131, "C", (500, 555, 605, 705, 805), lambda: use(single_payment, present=500, years=2, rate=.1)["future"])
case(132, "C", (250, 275, 300, 325), lambda: ev("900*(1-w)", w=solve(
    "1200*(1-w) + 900*w*(1-w) = 2*900*(1-w)", "w", .1, .95)))
case(133, "C", (157, 250, 251, 262, 263), lambda: use(
    refinance_loan, loan=85000, number_of_payments=240, rate=.06, **MONTHLY, payments_per_year=12, payments_made=48,
    new_rate=.054, new_payment=500)["total_number_with_drop"])
case(134, "B", (1054.58, 1226.65, 1300, 1369.38, 1512.12), lambda: use(
    refinance_loan, loan=ev("1300*a(25,0.07)"), number_of_payments=25, rate=.07, payments_made=5, extra_payment=2600,
    new_number_of_payments=15)["new_payment"])
case(135, "C", (20, 39, 40, 59, 60), lambda: use(callable_bond, face=1000, coupon_rate=.07, yield_rate=.05, call_periods=[
    dict(first_coupon=20, last_coupon=39, redemption=1250), dict(first_coupon=40, last_coupon=59, redemption=1125),
    dict(first_coupon=60, last_coupon=60, redemption=1000)])["worst_case_coupon_number"])
case(136, "B", (1519, 1542, 1570, 1596, 1623), lambda: use(
    callable_bond, face=1000, coupon_rate=.1, yield_rate=.05, coupons_per_year=1,
    call_periods=[dict(first_coupon=16, last_coupon=20, redemption=1000)])["price"])
case(137, "A", (23, 29, 32, 34, 42), lambda: ev("2*1.08**10*1.12**10 + 4*1.08**30*1.1**(-10) - 6"))
case(138, "A", (7660, 7733, 7795, 7879, 7953), lambda: solve(
    "(277.5 - C*0.0265)*1.0265**(-37) = 28.31", "C", 1000, 10000))
case(139, "C", (.098, .101, .108, .111, .118), lambda: ev("((150+2960)/P)**2 - 1", P=use(
    bond, face=3000, coupon_rate=.1, years=4, redemption=2900, yield_rate=.1, yield_type="effective")["price"]))
case(140, "C", (.021, .04, .043, .06, .069), lambda: solve("(36 - 500*r)*1.036**(-34) = 4.36", "r", 0, .2))
case(141, "B", (.0585, .0685, .0785, .0885, .0985), lambda: solve(
    "1.2*(10000*r*a(5,0.04) + 9000*1.04**(-5)) = 10000*(r+0.01)*a(5,0.04) + 11000*1.04**(-5)", "r", 0, .3))
case(142, "C", (11, 15, 19, 22, 26), lambda: solve(
    f"{use(callable_bond, face=1000, coupon_rate=.08, yield_rate=.068, call_periods=[dict(first_coupon=10, last_coupon=10, redemption=1000), dict(first_coupon=20, last_coupon=20, redemption=1000)])['price']}"  # noqa: E501
    " - (40*a(2*n,0.044) + 1000*1.044**(-2*n)) = 123.36", "n", 10, 60))
case(143, "B", (.09, .24, .39, .54, .69), lambda: use(npv_and_yield, cash_flows=[
    pay(0, -100), pay(2, 125), pay(4, .25 * ev("500*1.05**4 - 100*s(4,0.05)"))])["yield_rate"])
case(144, "B", (8.8, 9.3, 9.8, 34.2, 35.2), lambda: use(
    duration_and_convexity, cash_flows=[pay(1, 1, 0)], rate=2 * solve("(1+i)/i = 17.6", "i", .01, 1))["macaulay_duration"])
BOND_146 = dict(present_value_now=100, rate_now=.1, new_rate=.1025, macaulay_duration=11)
case(146, "B", (-2.22, -2.47, -2.50, -2.62, -2.75), lambda: use(
    approximate_price_change, **BOND_146)["percent_change_macaulay"])
case(149, "B", (2.73, 3.04, 3.34, 3.40, 3.65), lambda: solve("15*1.8 + 45*D = 60*3/1.1", "D", 0, 20))
case(150, "C", (784, 831, 871, 915, 935), lambda: solve2(
    ["z/1.05 + F*(0.1*a(2,0.06) + 1.06**(-2)) = 1783.76", "z + 0.1*F = 1000"], ["z", "F"], [0, 0], [2000, 2000])["z"] / 1.05)

# ── 151 to 210 ───────────────────────────────────────────────────────────────
case(151, "B", (8473, 8573, 8848, 9109, 10000), lambda: use(
    exact_matching, liabilities=[pay(1, 4000), pay(2, 6000)], bonds=[
        dict(name="1", years=1, yield_rate=.08), dict(name="2", years=2, yield_rate=.11)])["total_cost"])
case(152, "C", (-2.22, -2.47, -2.50, -2.62, -2.75), lambda: use(
    approximate_price_change, **BOND_146)["percent_change_modified"])
case(153, "B", (940.60, 942.54, 944.56, 947.03, 948.47), lambda: use(
    approximate_price_change, **KRISHNA)["first_order_macaulay"])
case(154, "E", (91, 102, 116, 127, 143), lambda: (lambda r: r["first_order_macaulay"] - r["first_order_modified"])(use(
    approximate_price_change, present_value_now=112955, rate_now=.064, new_rate=.07, modified_duration=8)))
case(155, "C", (.0349, .0362, .0385, .0392, .0403), lambda: solve(
    "100*(1.0432/(1+i))**(0.35*7.28 + 0.65*12.74) = 105", "i", .001, .2))
case(156, "A", (3.67, 3.75, 3.85, 3.95, 4.04), lambda: solve(
    "123000*(1.05/1.054)**(1.05*D) = 121212", "D", .1, 30))
case(158, "D", (.063, .074, .088, .1, .114), lambda: ev("400/F", F=2 * (3490.78 - 2695.39) * ev(
    "(1+i)**15", i=solve("200*a(15,i) = 2*2695.39 - 3490.78", "i", .001, 1))))
case(159, "D", (.043, .044, .045, .046, .047), lambda: use(
    single_payment, present=1, future=1.04 ** 3 + .02, years=3)["rate"])
case(160, "D", (667026, 668707, 750000, 779336, 782712), lambda: ev(
    "600000/Ia(20,i)*Ia(25,i)", i=use(single_payment, present=1, years=1, rate=.06, rate_type="force")["interest"]))
case(161, "B", (7521, 8151, 9467, 10030, 11601), lambda: ev("10030.27*1.03**26*(1 - 1.03**(-16))"))
case(163, "B", (.0646, .0715, .0729, .0802, .0890), lambda: solve(
    "1000*r*a(20,0.1) + 1000*(r+0.01)*a(20,0.1) + 2000*1.1**(-20) = 1600", "r", 0, .3))
case(164, "E", (.074, .085, .154, .17, .177), lambda: ev("(1+j)**2 - 1", j=solve2(
    ["1000*s(n,j) = 19549.25", "1000*adue(n,j) = 7968.89"], ["n", "j"], [2, .001], [60, .3])["j"]))
case(165, "B", (27.32, 27.87, 28.30, 33.53, 35.41), lambda: use(
    duration_and_convexity, cash_flows=[pay(0, 1, 20), pay(20, 4, 30)], rate=.02)["macaulay_duration"])
case(166, "A", (.1015, .1024, .1032, .1041, .1048), lambda: solve("(1+i/2)**14 = 2", "i", .001, 1))
case(167, "D", (.0845, .0865, .0885, .0905, .0925), lambda: use(
    bond, years=5, yield_rate=.07, find_item="coupon_rate",
    price=use(bond, coupon_rate=.08, years=5, yield_rate=.06)["price"])["coupon_rate"])
case(169, "A", (442031, 443525, 445578, 447287, 448547), lambda: use(
    arithmetic_annuity, first_payment=1102, step=5, number_of_payments=180, rate=.065,
    payments_per_year=12)["accumulated_value_at_end_of_term"])
case(170, "D", (39332, 54818, 84593, 86902, 97631), lambda: use(
    arithmetic_annuity, first_payment=2300, step=-65, number_of_payments=20,
    rate=.0825)["accumulated_value_at_end_of_term"])
case(171, "D", (91.22, 91.93, 92.67, 93.41, 94.03), lambda: ev(
    "(2500 + total(9*(k-1)*1.08**(25-k), k, 1, 25))/s(25,0.09)"))
case(172, "E", (1820, 1970, 2100, 2240, 2370), lambda: ev("1000*(1+k/2)**10", k=solve(
    "1000*(1+k/2)**10 = 921.9*(1-k/2)**(-10)", "k", .001, 1)))
case(173, "A", (135, 138, 141, 144, 147), lambda: use(
    level_annuity, present_value=735, rate=.07, payments_per_year=1 / 3, timing="due", perpetuity=True)["payment"])
case(174, "B", (5.5, 6, 6.5, 7, 7.5), lambda: use(
    arithmetic_annuity, step=9, rate=.06, present_value=2600, perpetuity=True)["first_payment"])
case(175, "B", (.1065, .1075, .1085, .1095, .1105), lambda: solve(
    "475*a(10,i) = 400*a(5,i) + 400/i*(1+i)**(-10)", "i", .01, .5))
case(176, "E", (.128, .129, .13, .131, .132), lambda: solve(
    f"(108 - {(X := ev('100/(1/1.1 + 2/1.21)'))})*(1+i) = 2*{X}", "i", .01, 1))
case(177, "D", (2418, 2646, 2978, 4083, 4249), lambda: sum(r["interest"] for r in use(
    varying_loan, rate=.1, payment_numbers=[1, 2, 3, 4, 5],
    blocks=[dict(count=5, amount=1000), dict(count=5, amount=2000)])["schedule"]))
case(178, "B", (508.79, 541.47, 569.84, 597.73, 608.42), lambda: solve(
    "10*X + total(0.12*X*k*1.08**(10-k), k, 1, 10) = 10000", "X", 1, 5000))
case(179, "C", (685, 695, 705, 715, 725), lambda: use(
    arithmetic_annuity, step=-5, number_of_payments=30, present_value=10000, rate=.05)["first_payment"])
case(180, "A", (-222, -134, 0, 134, 222), lambda: use(npv_and_yield, rate=.15, cash_flows=[
    pay(0, -600), pay(1, -100), pay(2, -50), pay(1, 150, 5)])["net_present_value"])
case(182, "D", (70, 71, 73, 74), lambda: use(
    scan, expression="1000*s(n,0.005)*1.005**6", variable="n", start=1, stop=200, find="first_at_least",
    target=ev("25000*adue(4,1.005**12-1)"))["n"])
case(183, "E", (3.15, 3.29, 3.40, 3.50, 3.62), lambda: use(
    duration_and_convexity, cash_flows=[pay(1, 1, 7)], rate=.1)["macaulay_duration"])
case(184, "E", (366, 402, 442, 500, 532), lambda: use(
    immunize, liabilities=[pay(1, 402.11, 3)], rate=.1, time_1=1, time_2=3)["asset_1"]["price"])
case(187, "E", (198, 199, 200, 201, 202), lambda: use(level_loan, loan=125000, rate=12 * solve(
    "250*(1+j) = 252", "j", .001, .1), **MONTHLY, payments_per_year=12, payment=1250)["number_of_payments"])
case(188, "C", (211631, 217699, 223852, 229857, 248293), lambda: use(
    immunize, liabilities=[pay(10, 500000), pay(15, 500000)], rate=.07, rate_type="force", time_1=5,
    time_2=20)["asset_1"]["price"])
case(189, "C", (911, 923, 956, 974, 984), lambda: ev("40*a(n,0.05) + 601", n=solve(
    "1080*1.05**(-n) = 601", "n", 1, 100)))
case(190, "B", (112, 146, 179, 233, 281), lambda: use(
    level_loan, loan=10000, payment=1000, rate=.16, **QUARTERLY, payments_per_year=4, payment_number=10)["split"]["interest"])
case(191, "C", (1070, 1075, 1080, 1150, 1160), lambda: use(
    varying_loan, loan=ev("500*a(60,0.025)"), rate=.3, **MONTHLY, payments_per_year=12, blocks=[
        dict(count=12, amount=500), dict(count=6), dict(count=6, unknown=True), dict(count=36, amount=500)])["X"])
case(192, "A", (2931.46, 2970.68, 2921.75, 2960.78, 3000), lambda: (lambda b: b[0]["face_amount"] + 2 * b[1]["face_amount"])(use(
    exact_matching, liabilities=[pay(1, 1000, 3)], bonds=[
        dict(name="I", years=1, coupon_rate=.01, yield_rate=.14), dict(name="II", years=2, coupon_rate=.02, yield_rate=.15),
        dict(name="III", years=3, yield_rate=.18)])["buy"]))
case(193, "A", (42015, 50000, 41588, 50001, 55451), lambda: use(
    bond, face=50000, coupon_rate=.04, years=5, coupons_per_year=1, yield_rate=.08)["price"])
case(194, "C", (12.40, 13.07, 13.71, 14.41, 15.15), lambda: ev("14.41/(1+y)", y=solve(
    "4000*y*a(30,y) + 2250*(1+y)**(-30) = 3609.29", "y", .001, .5)))
case(195, "A", (13.64, 14.55, 15, 16, 16.5), lambda: use(
    duration_and_convexity, cash_flows=[pay(5, 1, 0)], rate=.1)["modified_duration"])
case(196, "A", (37, 46, 54, 63, 74), lambda: solve("(50 - c)*(a(12,0.05) - a(6,0.05)) = 49", "c", 0, 50))
case(198, "E", (.0441, .0746, .0836, .1056, .1432), lambda: solve(
    "i/0.96*1000*a(6,i) + 1000*(1+i)**(-6) = 1023", "i", .001, .5))
case(200, "E", (313, 432, 477, 606, 657), lambda: use(
    changing_rates, cash_flows=[], rates=[dict(until=99, rate=.08, rate_type="force")], value_at=4,
    continuous_payment="100*exp(0.5*t)", continuous_from=1, continuous_to=3)["value"])
case(201, "E", (1.66, 1.74, 1.78, 1.83, 1.89), lambda: 100 * solve(
    "(2500*a(15,0.035) + 2500*(1+k)/(0.035-k)*1.035**(-15))*1.035**(-2) = 115000", "k", 0, .034))
case(202, "B", (11282, 16436, 16765, 19784, 24162), lambda: ev("P*1.02**19", P=use(
    geometric_annuity, growth=.02, number_of_payments=20, rate=.03, present_value=200000)["first_payment"]))
case(203, "E", (7434, 7442, 7885, 8310, 8319), lambda: 1.05 * use(
    level_loan, loan=10000, number_of_payments=10, rate=.1, payments_already_made=3)["outstanding_balance"])
case(205, "E", (6640, 8630, 11075, 13308, 14240), lambda: solve2(
    ["A + 3*B = 190000*1.07**(-20.5)", "10*A + 15*B + 60*B = 20.5*190000*1.07**(-20.5)"], ["A", "B"],
    [0, 0], [50000, 50000])["A"])
case(206, "B", (14, 17, 23, 34, 46), lambda: solve("50*a(2*n,0.035) - 50*1.035**(-2*n) = 969.52", "n", 1, 100))
case(207, "B", (.36, 2.14, 20, 56.36, 56.93), lambda: abs(ev("1000*(1.0125**32 - 1.0125**28) - 70")))
case(208, "E", (16000, 16589, 16889, 17134, 17200), lambda: use(equation_of_value, rate=.075, cash_flows=[
    pay(.5, 500, 0, step=10), pay(1, 500, 0, step=10)])["value"])
case(209, "B", (.116, .156, .191, .232, .276), lambda: solve(
    "50000 + total(5000*i*k*1.05**(10-k), k, 1, 10) = 100000", "i", .001, 1))
case(210, "C", (11589, 13576, 13751, 14191, 14903), lambda: ev("10000/a(10,0.08)*s(10,0.1) - 10000"))

# ── 211 to 267 ───────────────────────────────────────────────────────────────
case(211, "D", (3270, 3572, 3758, 3796, 3834), lambda: use(
    level_annuity, present_value=ev("500*sdue(120,0.01)*1.01**120"), rate=.12, **MONTHLY, payments_per_year=12,
    timing="due", perpetuity=True)["payment"])
case(212, "D", (909, 10909, 12853, 16277, 20043), lambda: use(
    varying_loan, loan=12000, rate=.1, blocks=[dict(count=12, amount=1000)])["balance_at_end"])
case(213, "E", (.0729, .08, .0972, .1, .1025), lambda: use(
    bond, coupon_rate=.08, years=6, price=911.37, yield_type="effective", find_item="yield_rate")["yield_rate"])
case(214, "B", (14.5, 16.6, 17.6, 18.1, 18.6), lambda: solve("100*0.97**(-4*n) = 200*exp(0.08*n)", "n", 1, 60))
case(215, "D", (255, 260, 270, 279, 293), lambda: use(equation_of_value, rate=.04, value_at=10, target=5000, cash_flows=[
    pay(1, x=1, count=10, growth=.092)])["X"])
case(216, "E", (117, 122, 127, 132, 137), lambda: solve("0.04*F*a(20,0.05) + F*1.05**(-20) = 962.92", "F", 100, 5000) - 962.92)
case(217, "D", (68, 72.4, 76.2, 81.3, 91.3), lambda: ev("10/i", i=solve("sdue(10,i) - 10 = 10", "i", .01, 1)))
case(218, "C", (893, 1300, 1306, 1500, 1902), lambda: use(
    refinance_loan, loan=ev("1300*a(25,0.08)"), payment=1300, rate=.08, payments_made=5, extra_payment=4000,
    new_number_of_payments=10)["new_payment"])
case(219, "C", (.018, .02, .022, .024, .026), lambda: (lambda r: abs(
    r["assets"]["macaulay_duration"] - r["liabilities"]["macaulay_duration"]))(use(
        immunization_check, assets=[pay(1, 1), pay(5, 1)], liabilities=[pay(2, 100), pay(3, 200)], rate=.1)))
case(220, "D", (.04, .041, .042, .044, .045), lambda: use(
    single_payment, present=100000, future=ev("100000/a(30,0.05)*s(30,0.04)"), years=30)["rate"])
case(221, "E", (.06, .066, .07, .073, .077), lambda: solve(
    "(999.35*1.06 - 1000)*(1+x) = 1000 - 817.65*1.07**2", "x", 0, 1))
case(222, "E", (.09, .095, .1, .105, .115), lambda: use(
    yield_curve, spot_rates=[.075, .08, .085, .09, .095])["forward_rate_deferred"][4])
case(224, "E", (0, 84, 132, 158, 175), lambda: (lambda b: b["1"] - b["3"])({b["name"]: b["cost"] for b in use(
    exact_matching, liabilities=[pay(1, 1000, 3)], bonds=[
        dict(name=str(n), years=n, yield_rate=y) for n, y in ((1, .08), (2, .09), (3, .1))])["buy"]}))
case(225, "B", (47.33, 48.64, 49.50, 50.04, 51.14), lambda: use(
    yield_curve, spot_rates=[.04, .045, .055, .07], cash_flows=[pay(1, 10), pay(2, 12), pay(3, 15), pay(4, 20)])["present_value"])
case(226, "D", (45, 54, 63, 72, 81), lambda: solve("4/9*(1 - 0.8**(n/36)) + 0.8**(n/36) = 0.8", "n", 1, 200))
case(227, "B", (3.33, 3.82, 3.86, 4, 4.19), lambda: ev("4/(1+i)", i=solve("1000*(1+i)**4 = 1200", "i", .001, 1)))
case(228, "C", (3.1, 3.2, 3.4, 3.5, 3.6), lambda: use(duration_and_convexity, rate=.08, cash_flows=[
    pay(1, 10), pay(2, 12), pay(3, 15), pay(4, 20), pay(5, 30)])["macaulay_duration"])
case(230, "D", (.079, .082, .0833, .0867, .091), lambda: use(single_payment, years=10, present=ev("a(10,0.1)"), future=use(
    changing_rates, cash_flows=[pay(1, 1, 10)], value_at=10,
    rates=[dict(until=4, rate=.1), dict(until=99, rate=.07)])["value"])["rate"])
case(232, "B", (3593, 3660, 3790, 3856, 3910), lambda: use(varying_loan, loan=4000, rate=.05, payment_numbers=[6], blocks=[
    dict(count=10, amount=250), dict(count=1, unknown=True)])["schedule"][0]["balance_after"])
case(234, "A", (.056, .059, .061, .067, .072), lambda: use(
    bond, face=7500, years=20, yield_rate=.065, coupons_per_year=1, find_item="coupon_rate", price=use(
        bond, face=6000, coupon_rate=.076, years=20, yield_rate=.065, coupons_per_year=1)["price"])["coupon_rate"])
case(235, "E", (-380, -88, 0, 235, 250), lambda: solve("15*a(40,0.035) - K*1.035**(-40) = 257.18", "K", -1000, 1000))
case(236, "C", (185542, 191834, 206540, 208508, 212823), lambda: use(equation_of_value, rate=.1, cash_flows=[
    pay(1, 14000, 20, growth=.04), pay(21, 14000 * 1.04 ** 19 * 1.01, 0, growth=.01)])["value"])
case(237, "B", (.52, .55, .62, .73, .91), lambda: -100 * use(
    geometric_annuity, first_payment=1000, present_value=16000, rate=.057, perpetuity=True)["growth"])
case(238, "E", (34.47, 35.80, 36.33, 37.12, 38.18), lambda: use(
    arithmetic_annuity, first_payment=2, step=10, rate=.09, payments_per_year=.2, perpetuity=True)["present_value"])
case(239, "A", (455, 469, 541, 611, 626), lambda: solve(
    "25*a(4,0.03) + C*1.03**(-4) = 0.93*(25*a(8,0.03) + C*1.03**(-8))", "C", 1, 3000))
case(240, "D", (218800, 325400, 365600, 382400, 402800), lambda: use(
    immunize, liabilities=[pay(2, 600000)], rate=.046, time_1=1, time_2=4)["asset_1"]["maturity_amount"])
case(241, "E", (.025, .03, .035, .04, .07), lambda: solve("1400*s(3,i) = 4000*1.04**3", "i", .001, 1))
case(242, "B", (4100, 4224, 4357, 4401, 5696), lambda: use(
    changing_rates, cash_flows=[pay(5, x=1, count=0)], target=100000,
    rates=[dict(until=10, rate=.01), dict(until=9999, rate=.05)])["X"])
case(243, "D", (162, 164, 166, 168, 170), lambda: (lambda r, k: k + use(
    level_loan, loan=49893, payment=r, rate=.06, **MONTHLY, payments_per_year=12)["number_of_payments"])(
        (R := ev("60000/a(180,0.00625)")), round(solve(f"60000*1.00625**k - {R}*s(k,0.00625) = 49893", "k", 1, 179))))
case(244, "C", (16.64, 17.45, 19.19, 21, 22.68), lambda: use(
    arithmetic_annuity, first_payment=110, number_of_payments=20, present_value=2000, rate=.1)["step"])
case(245, "E", (597, 772, 1040, 1247, 1484), lambda: use(
    geometric_annuity, first_payment=100, growth=.15, number_of_payments=10, rate=.05)["present_value"])
case(246, "D", (9500, 10000, 10500, 11000, 11500), lambda: 797.5 / solve("1144.5*(1+i)**(-4) = 865", "i", .001, 1))
case(248, "C", (724, 738, 756, 838, 917), lambda: use(
    bond, coupon_rate=.05, years=5, yield_rate=use(bond, coupon_rate=.05, years=5, price=900, find_item="yield_rate")["yield_rate"],
    coupon_number=2)["at_coupon"]["book_value_after"] - use(bond, coupon_rate=.05, years=4, yield_rate=.1)["discount"])
case(249, "B", (2.14, 2.75, 3.42, 4.05, 4.91), lambda: (lambda r: r["asset_2"]["maturity_amount"] / r["asset_1"][
    "maturity_amount"])(use(immunize, liabilities=[pay(2, 1000), pay(4, 300)], rate=.05, time_1=1, time_2=3)))
case(250, "C", (.0286, .03, .0328, .0344, .0476), lambda: solve(
    "20*1000/a(20,0.03) = 1000 + i*total(1000 - 50*k, k, 0, 19)", "i", .001, 1))
case(251, "B", (532, 673, 700, 704, 784), lambda: use(single_payment, present=600, years=1.5, rate=.08)["future"])
case(253, "B", (8700, 8750, 8800, 8850, 8900), lambda: ev("1000*a(20,i)", i=solve(
    "1000*a(20,i) = 600*a(10,i) + 1200/i*(1+i)**(-10)", "i", .01, .5)))
case(254, "B", (.057, .062, .067, .072, .077), lambda: use(
    arithmetic_annuity, first_payment=150, step=10, present_value=5000, perpetuity=True)["rate"])
case(255, "D", (389, 540, 704, 736, 954), lambda: solve("X*(1.05**20 - 1) - (10*X/a(10,0.05) - X) = 1000", "X", 1, 5000))
case(256, "B", (1, 7, 10, 13, 20), lambda: solve("1.05**(-(21-k)) = 0.5", "k", 1, 20))
case(257, "B", (.018, .02, .03, .04, .05), lambda: (lambda s: abs(s[0]["i"] - s[1]["i"]))(use(
    solve_equations, equations=["10000 + 10815*(1+i)**(-2) = 20800/(1+i)"], unknowns=["i"], lower=[0], upper=[1])["solutions"]))
case(258, "A", (12, 14, 15, 16, 18), lambda: use(
    bond, coupon_rate=.08, redemption=1376.69, coupons_per_year=4, yield_rate=.084, find_item="years",
    price=use(bond, coupon_rate=.09, years=15, redemption=1200, yield_rate=.084)["price"])["years"])
case(260, "D", (1.97, 2.11, 2.16, 2.20, 2.23), lambda: ev(
    "(15*961.54 + 2*20*966.14 + 3*30*878.41)/(15*961.54 + 20*966.14 + 30*878.41)"))
case(261, "B", (81655, 88915, 90909, 98879, 109729), lambda: use(equation_of_value, rate=.1, value_at=17, target=1e6, cash_flows=[
    pay(0, 1e6), pay(0, x=-1, count=18)])["X"])
case(263, "B", (10, 12, 14, 17, 20), lambda: solve(
    f"2.25 - 1.25*{ev('(2.25 - 1.61)/1.25')}**(n/18) = 1.45", "n", 1, 100))
case(264, "C", (439, 442, 452, 457, 461), lambda: (lambda X: use(
    equation_of_value, rate=.1, cash_flows=[pay(.5, X / 2, 20, 2), pay(10, 1000)])["value"])(
        solve("X*a(10,0.1) + 1000*1.1**(-10) = 450", "X", 0, 500)))
case(267, "A", (253554, 277772, 310414, 330347), lambda: solve(
    "L*a(180,0.005)/a(360,0.005) = 2000*a(120,0.005)", "L", 1000, 1e6))


def run(number):
    """(passed, value found, the choice it is nearest to, the published letter)"""
    letter, choices, call = CASES[number]
    value = call()
    nearest = min(range(len(choices)), key=lambda k: abs(choices[k] - value))
    others = [abs(c - choices[nearest]) for k, c in enumerate(choices) if k != nearest]
    close = abs(value - choices[nearest]) <= max(.5 * min(others), 1e-9)
    return close and "ABCDE"[nearest] == letter, value, "ABCDE"[nearest], letter


def main():
    wanted = [int(x) for x in sys.argv[1:]] or sorted(CASES)
    failed = []
    for number in wanted:
        try:
            ok, value, got, letter = run(number)
        except Exception as problem:
            ok, value, got, letter = False, str(problem)[:150], "-", CASES[number][0]
        if not ok:
            failed.append(number)
        if not ok or len(sys.argv) > 1:
            print(f"Q{number}: {'ok' if ok else 'NO'}  found {value}  choice {got}  published {letter}")
    print(f"{len(wanted) - len(failed)} of {len(wanted)} sample questions reach the SOA's published answer.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
