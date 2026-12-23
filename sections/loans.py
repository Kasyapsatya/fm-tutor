"""Section 3. Loans."""
import math
from typing import List, Optional

from pydantic import BaseModel, Field

from maths_tools import _a

from .core import Problem, RateType, annual, answer, express, find_rate, missing, rate_name, tool

FINAL = ("drop: a smaller payment one period after the last regular one. "
         "balloon: the last regular payment made larger to clear the loan")


def _period_rate(rate, rate_type, m, per_year):
    return (1 + annual(rate, rate_type, m)) ** (1 / per_year) - 1


def _balance(loan, payment, j, k):
    """Retrospective method: the loan accumulated, less the payments accumulated."""
    return loan * (1 + j) ** k - payment * _a(k, j) * (1 + j) ** k


def _finish(loan, payment, j):
    """How many full payments the loan takes, and the two usual ways to end it."""
    if payment <= loan * j * (1 + 1e-12):
        raise Problem("The payment does not cover the interest, so the loan is never repaid.")
    n = loan / payment if abs(j) < 1e-12 else -math.log(1 - loan * j / payment) / math.log1p(j)
    full = round(n) if abs(n - round(n)) < 1e-6 else math.floor(n)
    left = _balance(loan, payment, j, full)
    if abs(n - round(n)) < 1e-6:
        return {"number_of_full_payments": full, "drop_payment": 0.0, "balloon_payment": payment,
                "total_number_with_drop": full}
    return {"number_of_full_payments": full, "drop_payment": left * (1 + j), "balloon_payment": payment + left,
            "total_number_with_drop": full + 1, "meaning": FINAL}


def _row(loan, payment, j, k):
    before = _balance(loan, payment, j, k - 1)
    return {"payment_number": k, "interest": before * j, "principal": payment - before * j,
            "balance_after": before * (1 + j) - payment}


@tool
def level_loan(loan: Optional[float] = None, payment: Optional[float] = None,
               number_of_payments: Optional[float] = None, rate: Optional[float] = None,
               rate_type: RateType = "effective", m: float = 1, payments_per_year: float = 1,
               payment_number: Optional[int] = None, payments_already_made: Optional[int] = None) -> dict:
    """A loan repaid by level payments at the end of each period. Leave out the one item to find.

    Leave out exactly one of loan, payment, number_of_payments and rate.
    If number_of_payments is found and is not whole, the drop payment and the balloon payment are given.
    payment_number: also split this payment into interest and principal.
    payments_already_made: also give the outstanding balance just after this many payments.
    """
    want = missing(loan=loan, payment=payment, number_of_payments=number_of_payments, rate=rate)
    if want == "rate":
        def gap(i):
            return payment * _a(number_of_payments, (1 + i) ** (1 / payments_per_year) - 1) - loan
        rate = express(find_rate(gap), rate_type, m)
    j = _period_rate(rate, rate_type, m, payments_per_year)
    ending = {}
    if want == "loan":
        loan = payment * _a(number_of_payments, j)
    elif want == "payment":
        payment = loan / _a(number_of_payments, j)
    elif want == "number_of_payments":
        ending = _finish(loan, payment, j)
        number_of_payments = ending["total_number_with_drop"]
    n = number_of_payments
    paid = payment * n if not ending.get("drop_payment") else \
        payment * ending["number_of_full_payments"] + ending["drop_payment"]
    result = {"found": want, "loan": loan, "payment": payment, "number_of_payments": n, "rate": rate,
              "rate_symbol": rate_name(rate_type, m), "rate_per_payment_period": j, "total_interest": paid - loan,
              **ending}
    for k in (payment_number, payments_already_made):
        if k is not None and not 0 <= k <= n:
            raise Problem(f"That payment is outside the {n} payments of the loan.")
    if payment_number:
        result["split"] = _row(loan, payment, j, payment_number)
    if payments_already_made is not None:
        result["outstanding_balance"] = _balance(loan, payment, j, payments_already_made)
    balance = loan
    for _ in range(int(ending.get("number_of_full_payments", n))):
        balance = balance * (1 + j) - payment
    expected = ending["drop_payment"] / (1 + j) if ending.get("drop_payment") else 0.0
    out = answer(result, "L = R a(n,j); B_k = R a(n-k,j) = L(1+j)^k - R s(k,j); I_k = j B_(k-1); P_k = R v^(n-k+1)")
    if abs(n - round(n)) < 1e-9:
        out["check"] = {"passed": abs(balance - expected) <= 1e-6 * max(1, loan),
                        "how": "loan rolled forward one payment at a time", "second_route": round(balance, 6)}
    return out


class PaymentBlock(BaseModel):
    """A run of consecutive payments of one kind."""
    count: int = Field(description="Number of payments in this run")
    amount: float = Field(default=0, description="First payment of the run")
    step: float = Field(default=0, description="Amount added to each later payment")
    growth: float = Field(default=0, description="Growth of each later payment, -0.02 for a 2% fall")
    interest_multiple: float = Field(default=0, description="If each payment is a multiple of the interest due, "
                                                            "1 for interest only, 1.5 for 150% of interest")
    principal: float = Field(default=0, description="If each payment repays this much principal plus the interest due")
    unknown: bool = Field(default=False, description="True if every payment in this run is the same unknown X")
    rate: Optional[float] = Field(default=None, description="Only if the rate changes for this run")


@tool
def varying_loan(blocks: List[PaymentBlock], rate: float, loan: Optional[float] = None,
                 rate_type: RateType = "effective", m: float = 1, payments_per_year: float = 1,
                 payment_numbers: Optional[List[int]] = None) -> dict:
    """A loan whose payments are not all level, worked as an amortization schedule.

    blocks: the payments in order. A block with amount 0 is a period with no payments. For one unknown level
        payment X, set unknown to true in its block.
    loan: leave out to find the loan that these payments repay exactly.
    payment_numbers: the payments to show in detail (interest, principal, balance after).
    """
    blocks = [b if isinstance(b, PaymentBlock) else PaymentBlock(**b) for b in blocks]
    if sum(b.count for b in blocks) > 5000:
        raise Problem("Use at most 5,000 payments.")

    def run(start, x):
        balance, rows, k = start, [], 0
        for b in blocks:
            j = _period_rate(rate if b.rate is None else b.rate, rate_type, m, payments_per_year)
            for t in range(b.count):
                k += 1
                interest = balance * j
                if b.unknown:
                    pay = x
                elif b.interest_multiple:
                    pay = b.interest_multiple * interest
                elif b.principal:
                    pay = b.principal + interest
                else:
                    pay = (b.amount + b.step * t) * (1 + b.growth) ** t
                balance = balance + interest - pay
                rows.append({"payment_number": k, "payment": pay, "interest": interest,
                             "principal": pay - interest, "balance_after": balance})
        return rows
    x = 0.0
    unknown = any(b.unknown for b in blocks)
    if unknown and loan is None:
        raise Problem("Give the loan, or make every payment known.")
    if loan is None:       # the final balance is a straight line in the loan
        zero, one = run(0.0, 0)[-1]["balance_after"], run(1.0, 0)[-1]["balance_after"]
        if abs(zero - one) < 1e-15:
            raise Problem("The loan cannot be found from these payments.")
        loan = zero / (zero - one)
    elif unknown:          # and a straight line in X
        zero, one = run(loan, 0.0)[-1]["balance_after"], run(loan, 1.0)[-1]["balance_after"]
        x = zero / (zero - one)
    rows = run(loan, x)
    result = {"loan": loan, "total_paid": math.fsum(r["payment"] for r in rows),
              "total_interest": math.fsum(r["interest"] for r in rows), "balance_at_end": rows[-1]["balance_after"]}
    if unknown:
        result["X"] = x
    result["schedule"] = [rows[k - 1] for k in (payment_numbers or [1, len(rows)]) if 1 <= k <= len(rows)]
    accumulated, owed = 0.0, loan
    k = 0
    for b in blocks:
        j = _period_rate(rate if b.rate is None else b.rate, rate_type, m, payments_per_year)
        for _ in range(b.count):
            accumulated, owed = accumulated * (1 + j) + rows[k]["payment"], owed * (1 + j)
            k += 1
    return answer(result, "I_k = j B_(k-1); P_k = R_k - I_k; B_k = B_(k-1) - P_k",
                  rows[-1]["balance_after"], owed - accumulated,
                  "loan accumulated to the end, less payments accumulated to the end")


@tool
def refinance_loan(loan: float, rate: float, payments_made: int, number_of_payments: Optional[float] = None,
                   payment: Optional[float] = None, extra_payment: float = 0, rate_type: RateType = "effective",
                   m: float = 1, payments_per_year: float = 1, new_rate: Optional[float] = None,
                   new_number_of_payments: Optional[float] = None, new_payment: Optional[float] = None) -> dict:
    """A level loan that is changed part way: refinanced, or an extra amount paid.

    First give the old loan: loan, rate and either number_of_payments or payment.
    payments_made: payments made before the change. extra_payment: extra paid at that moment.
    new_rate: the new rate, same rate_type and m. Leave out if it does not change, unless it is the item to find:
        then give both new_number_of_payments and new_payment.
    new_number_of_payments or new_payment: give one to find the other. A new_payment also gives the drop payment.
    The old balance is always found at the original rate.
    """
    j = _period_rate(rate, rate_type, m, payments_per_year)
    want = missing(number_of_payments=number_of_payments, payment=payment)
    if want == "payment":
        payment = loan / _a(number_of_payments, j)
    balance = _balance(loan, payment, j, payments_made)
    owed = balance - extra_payment
    result = {"old_payment": payment, "balance_before_change": balance, "refinanced_amount": owed}
    if new_number_of_payments is not None and new_payment is not None:
        i = find_rate(lambda r: new_payment * _a(new_number_of_payments, (1 + r) ** (1 / payments_per_year) - 1) - owed)
        new_rate = express(i, rate_type, m)
        result["found"] = "new_rate"
    else:
        new_rate = rate if new_rate is None else new_rate
    k = _period_rate(new_rate, rate_type, m, payments_per_year)
    result["new_rate"] = new_rate
    if new_payment is None and new_number_of_payments is not None:
        new_payment = owed / _a(new_number_of_payments, k)
        result["found"] = "new_payment"
    elif new_number_of_payments is None and new_payment is not None:
        result.update(_finish(owed, new_payment, k), found="new_number_of_payments")
        result["total_payments_from_start"] = payments_made + result["total_number_with_drop"]
    result["new_payment"] = new_payment
    rolled = loan
    for _ in range(payments_made):
        rolled = rolled * (1 + j) - payment
    return answer(result, "B_k = L(1+j)^k - R s(k,j) at the old rate; then B_k = R' a(n',j') at the new rate",
                  balance, rolled, "old loan rolled forward one payment at a time")


TOOLS = [level_loan, varying_loan, refinance_loan]
