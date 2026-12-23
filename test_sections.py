"""The section tools: SOA answers, the SOA duration study note, and mistakes a model can make. No key needed."""
import pytest

import soa_checks
from sections.annuities import level_annuity
from sections.bonds import bond
from sections.core import annual, express
from sections.loans import level_loan
from sections.portfolios import approximate_price_change, duration_and_convexity, immunization_check, npv_and_yield
from sections.time_value import equation_of_value, single_payment
from team import SECTIONS, make_team


@pytest.mark.parametrize("number", sorted(soa_checks.CASES))
def test_reaches_the_published_soa_answer(number):
    ok, value, got, letter = soa_checks.run(number)
    assert ok, f"found {value}, choice {got}, published {letter}"


def test_soa_study_note_on_duration():  # FM-24-17: ten level payments of 1000 at 7%
    d = duration_and_convexity([dict(time=1, amount=1000, count=10)], 0.07)["result"]
    assert d["present_value"] == pytest.approx(7023.5815, abs=1e-4)
    assert d["macaulay_duration"] == pytest.approx(4.9460710, abs=1e-6)
    assert d["modified_duration"] == pytest.approx(4.6224963, abs=1e-6)
    assert d["macaulay_convexity"] == pytest.approx(32.526311, abs=1e-5)
    assert d["modified_convexity"] == pytest.approx(32.729830, abs=1e-5)
    p = approximate_price_change(d["present_value"], 0.07, 0.065, macaulay_duration=d["macaulay_duration"])["result"]
    assert p["first_order_modified"] == pytest.approx(7185.9139, abs=1e-3)
    assert p["first_order_macaulay"] == pytest.approx(7188.1938, abs=1e-3)


@pytest.mark.parametrize("kind", ["effective", "nominal", "discount", "nominal_discount", "force"])
def test_rate_conversion_goes_there_and_back(kind):
    assert express(annual(0.08, kind, 4), kind, 4) == pytest.approx(0.08)


def test_wrong_inputs_come_back_as_advice():
    for out in (single_payment(present=100, years=2, rate=6),                       # 6 instead of 0.06
                single_payment(present=100, rate=0.06),                             # two items missing
                level_annuity(payment=1, rate=0.05),
                level_annuity(payment=1, rate=-0.05, perpetuity=True),
                level_loan(loan=1000, payment=10, rate=0.05),                       # never repaid
                bond(coupon_rate=0.08, years=10),
                equation_of_value([dict(time=0, amount=100), dict(time=1, amount=50)]),  # no sign change
                equation_of_value([dict(time=1, amount=1, count=0, growth=0.06)], rate=0.05)):
        assert set(out) == {"error"} and len(out["error"]) > 20


def test_two_yields_are_reported_not_guessed():
    out = npv_and_yield([dict(time=0, amount=-1000), dict(time=1, amount=2150), dict(time=2, amount=-1155)])
    assert "0.05" in out["error"] and "0.1" in out["error"]


def test_full_and_redington_immunization_are_told_apart():
    liability = [dict(time=5, amount=1.05 ** 5 * 100)]
    around = [dict(time=2, amount=1.05 ** 2 * 50), dict(time=8, amount=1.05 ** 8 * 50)]
    r = immunization_check(around, liability, 0.05)["result"]
    assert r["redington_immunized"] and r["fully_immunized"] and not r["exactly_matched"]
    r = immunization_check(liability, liability, 0.05)["result"]
    assert r["exactly_matched"] and not r["redington_immunized"]


def test_one_agent_for_each_syllabus_section():
    team = make_team(new_model=lambda: None)
    assert [m.id for m in team.members] == ["time_value", "annuities", "loans", "bonds", "portfolios"]
    for section in SECTIONS:
        names = [t.__name__ for t in section.tools]
        assert len(names) == len(set(names)) and "solve_equations" in names
        assert all(t.__doc__ and len(t.__doc__) > 60 for t in section.tools)
