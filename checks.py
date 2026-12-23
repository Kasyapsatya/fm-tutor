"""Second routes. Each check reaches the number by a different method."""


def _verdict(claimed, second, tolerance):
    ok = abs(claimed - second) <= tolerance
    return {"result": {"passed": ok, "claimed": claimed, "second_route": round(second, 4),
                       "next_step": "Give the answer." if ok else
                       "The two routes differ. Go back to the timeline before you answer."}}


def check_level_payments(amount: float, first_payment_time: float, number_of_payments: int,
                         i: float, claimed_pv: float, tolerance: float = 0.05) -> dict:
    """Check a present value by discounting every payment separately to time 0.

    first_payment_time: when the first payment is made, in periods from today,
        copied from the question. End of year 6 is 6.
    i: effective rate per period, as a decimal.
    """
    if not -1 < i <= 1 or not 1 <= number_of_payments <= 5000:
        return {"error": "Give i as a decimal, and between 1 and 5,000 payments."}
    pv = sum(amount * (1 + i) ** -(first_payment_time + k) for k in range(int(number_of_payments)))
    return _verdict(claimed_pv, pv, tolerance)


def check_loan_balance(loan: float, i: float, payment: float, payments_made: int,
                       claimed_balance: float, tolerance: float = 0.5) -> dict:
    """Check a loan balance by rolling the loan forward one payment at a time.

    i: effective rate per payment period, as a decimal.
    """
    if not -1 < i <= 1 or not 0 <= payments_made <= 5000:
        return {"error": "Give i as a decimal, and between 0 and 5,000 payments made."}
    balance = loan
    for _ in range(int(payments_made)):
        balance = balance * (1 + i) - payment
    return _verdict(claimed_balance, balance, tolerance)
