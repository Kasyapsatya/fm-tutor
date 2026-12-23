"""
loan_tools.py — Deterministic FM Backend: Loans & Amortization
===============================================================
Pure Python. No LLM. All algebraic formulas.
Newton-Raphson used ONLY when solving for i (no closed form).

Key concepts implemented:
  - Level payment loan: PMT = PV / a(n,i)
  - Prospective outstanding balance: B_k = PMT × a(n-k, i)
  - Retrospective outstanding balance: B_k = PV × (1+i)^k - PMT × s(k, i)
  - Interest in payment k: I_k = B_{k-1} × i
  - Principal in payment k: P_k = PMT - I_k
  - Drop payment: final smaller payment when PMT doesn't evenly repay loan
  - Balloon payment: large final payment, remainder after level payments

Reuse: solve_loan wraps solve_annuity from annuity_tools to avoid duplication.

Run golden set: python loan_tools.py
"""

import math
from typing import Optional

from .annuity_tools import solve_annuity


# ── Shared helpers ─────────────────────────────────────────────────────────────

def _a(i: float, n: float) -> float:
    """a(n,i): PV annuity-immediate factor. i=0 → n."""
    if abs(i) < 1e-12:
        return float(n)
    return (1 - (1 + i) ** -n) / i


def _s(i: float, n: float) -> float:
    """s(n,i): AV annuity-immediate factor. i=0 → n."""
    if abs(i) < 1e-12:
        return float(n)
    return ((1 + i) ** n - 1) / i


def _pmt(pv: float, i: float, n: float) -> float:
    """Level payment for a standard loan."""
    return pv / _a(i, n)


def _chk(i=None, pv=None, n=None, pmt=None):
    if i is not None and i > 1:
        return {"error": f"i={i} looks like a percentage. Pass as decimal (e.g. 0.06)."}
    if i is not None and i < 0:
        return {"error": f"i={i} invalid: must be ≥ 0."}
    if pv is not None and pv <= 0:
        return {"error": f"pv={pv} must be positive."}
    if n is not None and n <= 0:
        return {"error": f"n={n} must be positive."}
    if pmt is not None and pmt <= 0:
        return {"error": f"pmt={pmt} must be positive."}
    return None


# ── Function 1: Solve for missing loan variable ────────────────────────────────

def solve_loan(pv:  Optional[float] = None,
               i:   Optional[float] = None,
               n:   Optional[float] = None,
               pmt: Optional[float] = None) -> dict:
    """
    Solve for the missing variable in a level-payment loan.

    A standard loan is an annuity-immediate. Given any three of:
    pv (loan amount), i (effective rate per period), n (number of payments),
    pmt (level payment), this function finds the fourth.

    Formulas (all algebraic except solving for i):
      PMT = PV / a(n,i)
      PV  = PMT × a(n,i)
      n   = −ln(1 − PV×i/PMT) / ln(1+i)   [algebraic]

    ⚠ Solving for i uses Newton-Raphson (no closed-form exists).
      Same limitation as the BA II Plus calculator.

    Returns {"result": {"pv","pmt","n","i","i_pct","solved_for",
                         "total_paid","total_interest"}}
    or      {"error": str}
    """
    err = _chk(i=i, pv=pv, n=n, pmt=pmt)
    if err: return err

    result = solve_annuity(pv=pv, av=None, pmt=pmt, n=n, i=i,
                            annuity_type="immediate")
    if "error" in result:
        return result

    r = result["result"]
    pv_   = r["pv"]
    pmt_  = r["pmt"]
    n_    = r["n"]
    i_    = r["i"]

    return {"result": {
        "pv":             round(pv_,            6),
        "pmt":            round(pmt_,           6),
        "n":              round(n_,             6),
        "i":              round(i_,             8),
        "i_pct":          round(i_ * 100,       6),
        "total_paid":     round(pmt_ * n_,      2),
        "total_interest": round(pmt_ * n_ - pv_, 2),
        "solved_for":     r.get("solved_for", ""),
    }}


# ── Function 2: Full Amortization Schedule ─────────────────────────────────────

def amortize_loan(pv:  float,
                   i:   float,
                   n:   Optional[int]   = None,
                   pmt: Optional[float] = None) -> dict:
    """
    Generate the full period-by-period amortization schedule for a loan.

    Provide pv and i plus either n or pmt (or both):
      pv, i, n       → PMT computed as PV/a(n,i); level payments
      pv, i, pmt     → n inferred; final payment may be a DROP payment
      pv, i, n, pmt  → override PMT; final payment adjusted as needed

    Key formulas for each period k:
      Interest:   I_k = B_{k-1} × i
      Principal:  P_k = PMT − I_k
      Balance:    B_k = B_{k-1} − P_k

    DROP PAYMENT: occurs when the level PMT does not evenly repay the loan.
      The last payment is smaller: Drop = B_{n-1} × (1+i)
      Common when PMT is rounded, or when pmt is given without n.

    BALLOON PAYMENT: not directly calculated here. Use outstanding_balance
      to find B_{k-1}, then the balloon at period k = B_{k-1} × (1+i).

    Returns {"result": {"schedule": [...], "pmt", "n_payments", "total_interest",
                         "total_paid", "drop_payment", "drop_amount"}}
    or      {"error": str}

    Note: For large n (e.g. 360 monthly payments), the full schedule is returned
    but can be large. Use payment_breakdown for specific period queries instead.
    """
    err = _chk(i=i, pv=pv, n=n, pmt=pmt)
    if err: return err
    if n is None and pmt is None:
        return {"error": "Provide at least one of n or pmt."}

    # Determine PMT and number of periods
    if pmt is None:
        pmt = _pmt(pv, i, n)
        n_int = int(round(n))
    elif n is None:
        # Infer exact n from PV, PMT, i
        if abs(i) < 1e-12:
            n_exact = pv / pmt
        else:
            ratio = 1 - pv * i / pmt
            if ratio <= 0:
                return {"error": (
                    f"PMT={pmt} is not enough to cover interest. "
                    f"Minimum payment to avoid growing balance: {pv * i:.2f}"
                )}
            n_exact = -math.log(ratio) / math.log(1 + i)
        n_int = math.floor(n_exact)
    else:
        n_int = int(n)

    # Build schedule
    balance     = pv
    schedule    = []
    total_i     = 0.0
    drop_payment = False
    drop_amount  = None

    for k in range(1, n_int + 1):
        interest  = balance * i
        principal = pmt - interest
        if principal < 0:
            return {"error": (
                f"Payment ${pmt:.2f} is less than interest ${interest:.2f} "
                f"at period {k}. Loan never repays."
            )}
        balance   = balance - principal
        total_i  += interest

        schedule.append({
            "period":    k,
            "payment":   round(pmt,      2),
            "interest":  round(interest, 2),
            "principal": round(principal,2),
            "balance":   round(max(balance, 0), 2),
        })

    # Handle drop payment (remaining balance after n_int full payments)
    if balance > 1e-6:
        drop_payment = True
        interest_drop  = balance * i
        drop_amt       = balance + interest_drop
        drop_amount    = round(drop_amt, 2)
        total_i       += interest_drop
        schedule.append({
            "period":         n_int + 1,
            "payment":        drop_amount,
            "interest":       round(interest_drop, 2),
            "principal":      round(balance, 2),
            "balance":        0.0,
            "is_drop_payment": True,
        })
        n_payments = n_int + 1
    else:
        # Fix floating point dust on final balance
        schedule[-1]["balance"] = 0.0
        n_payments = n_int

    total_paid = sum(row["payment"] for row in schedule)

    return {"result": {
        "schedule":       schedule,
        "pmt":            round(pmt,        2),
        "n_payments":     n_payments,
        "total_interest": round(total_i,    2),
        "total_paid":     round(total_paid, 2),
        "original_pv":    pv,
        "i":              i,
        "i_pct":          round(i * 100,    4),
        "drop_payment":   drop_payment,
        "drop_amount":    drop_amount,
        "summary": {
            "first_payment": schedule[0],
            "last_payment":  schedule[-1],
            "midpoint":      schedule[len(schedule)//2],
            "n_payments":    n_payments,
            "total_interest": round(total_i, 2),
            "total_paid":    round(total_paid, 2),
        },
    }}


# ── Function 3: Outstanding Balance ───────────────────────────────────────────

def outstanding_balance(pv:     float,
                          i:      float,
                          n:      int,
                          k:      int,
                          pmt:    Optional[float] = None,
                          method: str = "prospective") -> dict:
    """
    Outstanding loan balance immediately AFTER the k-th payment.

    Two equivalent methods:

    Prospective (forward-looking — default):
      B_k = PMT × a(n−k, i)
      PV of remaining n−k payments at rate i.

    Retrospective (backward-looking — useful as audit check):
      B_k = PV × (1+i)^k − PMT × s(k, i)
      Original loan accumulated minus accumulated payments.

    Both methods give identical results (floating-point differences < 0.01).

    method: "prospective" (default) or "retrospective" or "both"

    Returns {"result": {"balance","balance_retrospective","k","n","pmt","i",
                         "remaining_periods","method"}}
    or      {"error": str}
    """
    err = _chk(i=i, pv=pv, n=n, pmt=pmt)
    if err: return err
    if k < 0 or k > n:
        return {"error": f"k={k} must satisfy 0 ≤ k ≤ n={n}."}

    if pmt is None:
        pmt = _pmt(pv, i, n)

    b_prosp  = pmt * _a(i, n - k)
    b_retro  = pv * (1 + i) ** k - pmt * _s(i, k)

    if method == "prospective":
        balance = b_prosp
    elif method == "retrospective":
        balance = b_retro
    else:  # "both"
        balance = b_prosp

    return {"result": {
        "balance":              round(balance,   2),
        "balance_prospective":  round(b_prosp,   2),
        "balance_retrospective":round(b_retro,   2),
        "difference":           round(abs(b_prosp - b_retro), 6),
        "k":                    k,
        "n":                    n,
        "remaining_periods":    n - k,
        "pmt":                  round(pmt, 2),
        "i":                    i,
        "method":               method,
    }}


# ── Function 4: Payment Breakdown ─────────────────────────────────────────────

def payment_breakdown(pv:  float,
                        i:   float,
                        n:   int,
                        k:   int,
                        pmt: Optional[float] = None) -> dict:
    """
    Interest and principal components of the k-th payment.

    Formulas:
      B_{k-1} = PMT × a(n−k+1, i)    [balance before payment k]
      I_k     = B_{k-1} × i           [interest portion]
      P_k     = PMT − I_k             [principal portion]
      B_k     = B_{k-1} − P_k         [balance after payment k]

    Note: Interest portion decreases over time; principal increases.
    This is the defining characteristic of an amortizing loan.

    Returns {"result": {"period","payment","interest","principal",
                         "balance_before","balance_after","i","n","pmt"}}
    or      {"error": str}
    """
    err = _chk(i=i, pv=pv, n=n, pmt=pmt)
    if err: return err
    if k < 1 or k > n:
        return {"error": f"k={k} must satisfy 1 ≤ k ≤ n={n}."}

    if pmt is None:
        pmt = _pmt(pv, i, n)

    b_before  = pmt * _a(i, n - k + 1)   # prospective balance before payment k
    interest  = b_before * i
    principal = pmt - interest
    b_after   = b_before - principal

    return {"result": {
        "period":         k,
        "payment":        round(pmt,       2),
        "interest":       round(interest,  2),
        "principal":      round(principal, 2),
        "balance_before": round(b_before,  2),
        "balance_after":  round(max(b_after, 0), 2),
        "interest_pct":   round(interest / pmt * 100, 2),
        "principal_pct":  round(principal / pmt * 100, 2),
        "pmt":            round(pmt, 2),
        "i":              i,
        "n":              n,
    }}


# ── Function 5: Total Interest/Principal in a Range ───────────────────────────

def sum_payments_range(pv:  float,
                          i:   float,
                          n:   int,
                          k1:  int,
                          k2:  int,
                          pmt: Optional[float] = None) -> dict:
    """
    Total interest and principal paid in payments k1+1 through k2 (inclusive).

    Formula (exact — no need to sum the schedule row by row):
      Total principal = B_{k1} − B_{k2}
      Total interest  = PMT × (k2−k1) − (B_{k1} − B_{k2})

    where B_k is the prospective outstanding balance after payment k.

    Requires: 0 ≤ k1 < k2 ≤ n

    Returns {"result": {"total_interest","total_principal","total_paid",
                         "balance_at_k1","balance_at_k2","k1","k2","n","pmt"}}
    or      {"error": str}
    """
    err = _chk(i=i, pv=pv, n=n, pmt=pmt)
    if err: return err
    if not (0 <= k1 < k2 <= n):
        return {"error": f"Require 0 ≤ k1 < k2 ≤ n. Got k1={k1}, k2={k2}, n={n}."}

    if pmt is None:
        pmt = _pmt(pv, i, n)

    b_k1 = pmt * _a(i, n - k1)
    b_k2 = pmt * _a(i, n - k2)

    total_principal = b_k1 - b_k2
    total_interest  = pmt * (k2 - k1) - total_principal
    total_paid      = pmt * (k2 - k1)

    return {"result": {
        "total_interest":   round(total_interest,   2),
        "total_principal":  round(total_principal,  2),
        "total_paid":       round(total_paid,        2),
        "balance_at_k1":    round(b_k1,             2),
        "balance_at_k2":    round(b_k2,             2),
        "k1":               k1,
        "k2":               k2,
        "payments_counted": k2 - k1,
        "n":                n,
        "pmt":              round(pmt, 2),
        "i":                i,
    }}


# ── Golden set ─────────────────────────────────────────────────────────────────

def run_golden_set():
    import math
    checks = []

    # 1. Standard PMT
    r = solve_loan(pv=100_000, i=0.08, n=20)
    checks.append(("PMT (100k, 8%, 20yr)", r["result"]["pmt"], 10_185.22))

    # 2. Total interest
    checks.append(("Total interest", r["result"]["total_interest"], 103_704.40))

    # 3. Outstanding balance after 5 payments (prospective)
    r2 = outstanding_balance(pv=100_000, i=0.08, n=20, k=5)
    checks.append(("Balance after 5 pmts", r2["result"]["balance"], 87_180.18))

    # 4. Retrospective matches prospective
    diff = r2["result"]["difference"]
    checks.append(("Prosp = Retro (diff<0.01)", diff, 0.0))

    # 5. Payment breakdown k=1: interest should be 100000 × 0.08
    r3 = payment_breakdown(pv=100_000, i=0.08, n=20, k=1)
    checks.append(("I_1 = 8000.00", r3["result"]["interest"], 8_000.00))

    # 6. Payment breakdown k=20: principal = remaining balance B_19
    r4 = payment_breakdown(pv=100_000, i=0.08, n=20, k=20)
    checks.append(("P_20 ≈ 9430.76", r4["result"]["principal"], 9_430.76))

    # 7. Sum interest in years 1-5
    r5 = sum_payments_range(pv=100_000, i=0.08, n=20, k1=0, k2=5)
    checks.append(("Interest yr 1-5", r5["result"]["total_interest"], 38_106.29))

    # 8. Solve for n
    r6 = solve_loan(pv=100_000, i=0.08, pmt=10_185.22)
    checks.append(("Solve n ≈ 20", r6["result"]["n"], 20.0))

    # 9. Solve for i (Newton-Raphson)
    r7 = solve_loan(pv=100_000, n=20, pmt=10_185.22)
    checks.append(("Solve i ≈ 8%", r7["result"]["i_pct"], 8.0))

    # 10. Drop payment: PMT=11000 (overpays → fewer periods)
    r8 = amortize_loan(pv=100_000, i=0.08, pmt=11_000)
    sched = r8["result"]["schedule"]
    checks.append(("Drop payment exists", float(r8["result"]["drop_payment"]), 1.0))
    drop = r8["result"]["drop_amount"]
    checks.append(("Drop < PMT", 1.0 if drop < 11_000 else 0.0, 1.0))

    # 11. Full schedule balance last row = 0
    r9 = amortize_loan(pv=100_000, i=0.08, n=20)
    last_bal = r9["result"]["schedule"][-1]["balance"]
    checks.append(("Final balance = 0", last_bal, 0.0))

    # 12. Full schedule row count
    row_count = len(r9["result"]["schedule"])
    checks.append(("Schedule rows = 20", float(row_count), 20.0))

    tol = 1.0  # dollar tolerance for monetary values
    passed = failed = 0
    for label, got, expected in checks:
        ok = abs(got - expected) <= tol
        print(f"{'✅' if ok else '❌'}  {label}: got {got:.4f}  expected {expected:.4f}")
        if ok: passed += 1
        else:  failed += 1
    print(f"\n{passed}/{passed+failed} passed")


if __name__ == "__main__":
    run_golden_set()
