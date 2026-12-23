"""
annuity_tools.py — Deterministic FM Backend: Annuities
=======================================================
Pure Python. No LLM. All algebraic formulas where possible.

Newton-Raphson is used ONLY when solving for the interest rate i.
No closed-form solution exists for i in a level annuity — this is
the same limitation as the BA II Plus calculator. Clearly flagged
in every docstring where it applies.

Sign convention for this module:
  PMT — always positive (the payment amount)
  PV  — present value at time 0, positive
  AV  — accumulated value at time n, positive

Fallback for irregular cash flows:
  Import equation_of_value from tvm_tools and pass the explicit
  cash flow list and valuation date.

Run golden set:  python annuity_tools.py
"""

import math
from typing import Optional


# ── Shared helpers ─────────────────────────────────────────────────────────────

def _annuity_factor(i: float, n: float, annuity_type: str = "immediate") -> float:
    """
    a(n,i)  — annuity-immediate:  (1 − v^n) / i
    ä(n,i)  — annuity-due:        a(n,i) × (1+i)
    i=0 limit: n  (both types)
    """
    if abs(i) < 1e-12:
        return float(n)
    v = 1 / (1 + i)
    a = (1 - v ** n) / i
    return a * (1 + i) if annuity_type == "due" else a


def _accum_factor(i: float, n: float, annuity_type: str = "immediate") -> float:
    """
    s(n,i)  — annuity-immediate:  ((1+i)^n − 1) / i
    s̈(n,i)  — annuity-due:        s(n,i) × (1+i)
    i=0 limit: n  (both types)
    """
    if abs(i) < 1e-12:
        return float(n)
    s = ((1 + i) ** n - 1) / i
    return s * (1 + i) if annuity_type == "due" else s


def _chk_pos(val, name):
    if val is not None and val <= 0:
        return {"error": f"{name}={val} must be positive."}
    return None


def _chk_rate(i):
    if i is not None and i <= -1:
        return {"error": f"i={i} is invalid: must be > −1."}
    if i is not None and i > 1:
        return {"error": f"i={i} looks like a percentage. Pass as decimal (e.g. 0.06 for 6%)."}
    return None


def _newton_for_i(pmt: float, n: float, target: float,
                   use_pv: bool, annuity_type: str) -> Optional[float]:
    """
    Newton-Raphson to solve for i given PMT, n, and PV or AV.
    Used only when no algebraic solution exists.
    Tries several starting points for robustness.
    Returns None if convergence fails after all attempts.
    """
    for i0 in [0.05, 0.10, 0.01, 0.15, 0.25]:
        i = i0
        for _ in range(300):
            if i <= -1 + 1e-9:
                break
            try:
                if use_pv:
                    f  = pmt * _annuity_factor(i, n, annuity_type) - target
                    # Analytical derivative for PV annuity-immediate
                    if abs(i) < 1e-12:
                        df = -pmt * n * (n + 1) / 2
                    else:
                        v  = 1 / (1 + i)
                        vn = v ** n
                        if annuity_type == "immediate":
                            df = pmt * (n * i * v ** (n + 1) - (1 - vn)) / (i ** 2)
                        else:
                            a  = (1 - vn) / i
                            da = (n * i * v ** (n + 1) - (1 - vn)) / (i ** 2)
                            df = pmt * (da * (1 + i) + a)
                else:
                    f  = pmt * _accum_factor(i, n, annuity_type) - target
                    if abs(i) < 1e-12:
                        df = pmt * n * (n - 1) / 2
                    else:
                        accum = (1 + i) ** n
                        if annuity_type == "immediate":
                            df = pmt * (n * i * accum / (1 + i) - (accum - 1)) / (i ** 2)
                        else:
                            s  = (accum - 1) / i
                            ds = (n * i * accum / (1 + i) - (accum - 1)) / (i ** 2)
                            df = pmt * (ds * (1 + i) + s)
            except (OverflowError, ZeroDivisionError):
                break

            if abs(df) < 1e-15:
                break
            i_new = i - f / df
            if abs(i_new - i) < 1e-10:
                return round(i_new, 8)
            i = i_new

    return None


# ── Function 1: Level Annuity ──────────────────────────────────────────────────

def solve_annuity(pv:  Optional[float] = None,
                   av:  Optional[float] = None,
                   pmt: Optional[float] = None,
                   n:   Optional[float] = None,
                   i:   Optional[float] = None,
                   annuity_type: str = "immediate") -> dict:
    """
    Solve for any missing variable in a level annuity (finite term).

    Handles annuity-immediate (end-of-period payments) and
    annuity-due (beginning-of-period payments).

    Key formulas:
      Annuity-immediate:
        PV = PMT × a(n,i)    where  a(n,i) = (1 − v^n) / i
        AV = PMT × s(n,i)    where  s(n,i) = ((1+i)^n − 1) / i
      Annuity-due:
        PV = PMT × ä(n,i)    where  ä(n,i) = a(n,i) × (1+i)
        AV = PMT × s̈(n,i)    where  s̈(n,i) = s(n,i) × (1+i)
      Relationship: AV = PV × (1+i)^n

    When pmt, n, i are all given, returns BOTH pv and av.

    ⚠ Solving for i requires Newton-Raphson (no closed-form exists).
      This is the same limitation as the BA II Plus calculator.
      Convergence is not guaranteed for unusual inputs.

    annuity_type: "immediate" (default — end-of-period) or "due" (beginning)

    Returns {"result": {"pv","av","pmt","n","i","annuity_factor","accum_factor",
                         "annuity_type","solved_for"}}
    or      {"error": str}
    """
    if annuity_type not in ("immediate", "due"):
        return {"error": "annuity_type must be 'immediate' or 'due'."}

    err = _chk_rate(i)
    if err: return err
    for val, name in [(pmt, "pmt"), (n, "n"), (pv, "pv"), (av, "av")]:
        if val is not None:
            e = _chk_pos(val, name)
            if e: return e
    if n is not None and n != int(n) and n < 1:
        return {"error": f"n={n} must be a positive number."}

    def _result(pv_, av_, pmt_, n_, i_, solved):
        an = _annuity_factor(i_, n_, annuity_type)
        sn = _accum_factor(i_, n_, annuity_type)
        return {"result": {
            "pv":            round(pv_,  6),
            "av":            round(av_,  6),
            "pmt":           round(pmt_, 6),
            "n":             round(n_,   6),
            "i":             round(i_,   8),
            "i_pct":         round(i_ * 100, 6),
            "annuity_factor": round(an,   8),
            "accum_factor":   round(sn,   8),
            "annuity_type":  annuity_type,
            "solved_for":    solved,
        }}

    # ── Case: PMT, n, i all given → compute PV and AV ──────────────────────────
    if pmt is not None and n is not None and i is not None:
        an  = _annuity_factor(i, n, annuity_type)
        sn  = _accum_factor(i, n, annuity_type)
        pv_ = pmt * an
        av_ = pmt * sn
        return _result(pv_, av_, pmt, n, i, "pv and av")

    # ── Case: solve for PMT ─────────────────────────────────────────────────────
    if pmt is None and n is not None and i is not None:
        if pv is not None:
            an = _annuity_factor(i, n, annuity_type)
            if abs(an) < 1e-12:
                return {"error": "Annuity factor is zero — cannot solve for PMT."}
            pmt_ = pv / an
            av_  = pmt_ * _accum_factor(i, n, annuity_type)
            return _result(pv, av_, pmt_, n, i, "pmt")
        if av is not None:
            sn = _accum_factor(i, n, annuity_type)
            if abs(sn) < 1e-12:
                return {"error": "Accumulation factor is zero — cannot solve for PMT."}
            pmt_ = av / sn
            pv_  = pmt_ * _annuity_factor(i, n, annuity_type)
            return _result(pv_, av, pmt_, n, i, "pmt")

    # ── Case: solve for n ───────────────────────────────────────────────────────
    if n is None and pmt is not None and i is not None:
        if abs(i) < 1e-12:
            if pv is not None:
                n_ = pv / pmt
            elif av is not None:
                n_ = av / pmt
            else:
                return {"error": "Need pv or av to solve for n when i=0."}
            an = n_; sn = n_
            pv_ = pv if pv is not None else pmt * n_
            av_ = av if av is not None else pmt * n_
            return _result(pv_, av_, pmt, n_, i if i is not None else 0, "n")

        if i <= 0:
            return {"error": "i must be > 0 to solve for n."}

        if pv is not None:
            # PV = PMT × (1 − v^n)/i × [×(1+i) if due]
            # Solve: v^n = 1 − PV×i/PMT  [immediate]  or  1 − PV×d/PMT  [due]
            d   = i / (1 + i)
            adj = i if annuity_type == "immediate" else d
            rhs = 1 - pv * adj / pmt
            if rhs <= 0:
                return {"error": (
                    "No finite n exists — the perpetuity PV at this rate "
                    f"(PMT/i = {pmt/i:.4f}) is less than the given PV={pv:.4f}."
                )}
            n_  = -math.log(rhs) / math.log(1 + i)
            av_ = pmt * _accum_factor(i, n_, annuity_type)
            return _result(pv, av_, pmt, n_, i, "n")

        if av is not None:
            # AV = PMT × ((1+i)^n − 1)/i × [×(1+i) if due]
            adj = i if annuity_type == "immediate" else d if False else i
            d   = i / (1 + i)
            adj = i if annuity_type == "immediate" else d
            # s(n,i) = ((1+i)^n − 1)/i  [imm] → (1+i)^n = 1 + av×i/pmt
            adj_s = i if annuity_type == "immediate" else d
            rhs   = 1 + av * adj_s / pmt
            if rhs <= 0:
                return {"error": "Cannot solve for n from AV with these inputs."}
            n_  = math.log(rhs) / math.log(1 + i)
            pv_ = pmt * _annuity_factor(i, n_, annuity_type)
            return _result(pv_, av, pmt, n_, i, "n")

    # ── Case: solve for i (Newton-Raphson) ──────────────────────────────────────
    if i is None and pmt is not None and n is not None:
        if pv is not None:
            i_ = _newton_for_i(pmt, n, pv, use_pv=True,  annuity_type=annuity_type)
            if i_ is None:
                return {"error": "Newton-Raphson did not converge. Check inputs."}
            av_ = pmt * _accum_factor(i_, n, annuity_type)
            return _result(pv, av_, pmt, n, i_, "i (Newton-Raphson)")
        if av is not None:
            i_ = _newton_for_i(pmt, n, av, use_pv=False, annuity_type=annuity_type)
            if i_ is None:
                return {"error": "Newton-Raphson did not converge. Check inputs."}
            pv_ = pmt * _annuity_factor(i_, n, annuity_type)
            return _result(pv_, av, pmt, n, i_, "i (Newton-Raphson)")

    # ── Case: solve for PV from AV and i ────────────────────────────────────────
    if pv is None and av is not None and i is not None and n is not None:
        pv_ = av / (1 + i) ** n
        pmt_ = pv_ / _annuity_factor(i, n, annuity_type) if pmt is None else pmt
        return _result(pv_, av, pmt_ if pmt_ else 0, n, i, "pv")

    # ── Case: solve for AV from PV and i ────────────────────────────────────────
    if av is None and pv is not None and i is not None and n is not None:
        av_ = pv * (1 + i) ** n
        pmt_ = pv / _annuity_factor(i, n, annuity_type) if pmt is None else pmt
        return _result(pv, av_, pmt_ if pmt_ else 0, n, i, "av")

    return {"error": (
        "Insufficient inputs. Provide at least three of: pv, av, pmt, n, i. "
        "The most common usage: provide pmt, n, i to get both pv and av."
    )}


# ── Function 2: Perpetuity ────────────────────────────────────────────────────

def solve_perpetuity(pv:  Optional[float] = None,
                      pmt: Optional[float] = None,
                      i:   Optional[float] = None,
                      annuity_type: str = "immediate") -> dict:
    """
    Solve for any missing variable in a level perpetuity (infinite term).

    Formulas (all algebraic — no Newton-Raphson needed):
      Perpetuity-immediate:   PV = PMT / i
      Perpetuity-due:         PV = PMT / d  =  PMT × (1+i) / i
      Continuous perpetuity:  PV = PMT / δ  (use annuity_type="continuous")

    annuity_type: "immediate" | "due" | "continuous"

    Returns {"result": {"pv","pmt","i","annuity_type","formula_used"}}
    or      {"error": str}
    """
    if annuity_type not in ("immediate", "due", "continuous"):
        return {"error": "annuity_type must be 'immediate', 'due', or 'continuous'."}

    err = _chk_rate(i)
    if err: return err
    if i is not None and i <= 0:
        return {"error": f"i={i} must be > 0 for a perpetuity (otherwise PV is infinite)."}

    none_count = sum(x is None for x in [pv, pmt, i])
    if none_count != 1:
        return {"error": "Provide exactly two of: pv, pmt, i. Leave one as None."}

    def denom(i_):
        if annuity_type == "immediate":
            return i_,              f"PMT / i = PMT / {i_}"
        elif annuity_type == "due":
            d = i_ / (1 + i_)
            return d,              f"PMT / d = PMT × (1+i) / i = PMT / {d:.8f}"
        else:  # continuous
            delta = math.log(1 + i_)
            return delta,          f"PMT / δ = PMT / ln(1+i) = PMT / {delta:.8f}"

    if pv is None:
        d, formula = denom(i)
        pv_ = pmt / d
        return {"result": {"pv": round(pv_, 6), "pmt": pmt, "i": i,
                            "annuity_type": annuity_type, "formula_used": formula}}

    if pmt is None:
        d, formula = denom(i)
        pmt_ = pv * d
        return {"result": {"pv": pv, "pmt": round(pmt_, 6), "i": i,
                            "annuity_type": annuity_type, "formula_used": formula}}

    if i is None:
        # Solve for i: PV = PMT/i → i = PMT/PV  [immediate]
        if annuity_type == "immediate":
            i_ = pmt / pv
            formula = f"i = PMT / PV = {pmt} / {pv}"
        elif annuity_type == "due":
            # PV = PMT(1+i)/i → PV×i = PMT(1+i) → PV×i = PMT + PMT×i
            # i(PV - PMT) = PMT → i = PMT / (PV - PMT)
            if abs(pv - pmt) < 1e-12:
                return {"error": "PV = PMT: i cannot be determined for due perpetuity."}
            i_ = pmt / (pv - pmt)
            formula = f"i = PMT / (PV − PMT) = {pmt} / {pv - pmt}"
        else:  # continuous: PV = PMT/δ → δ = PMT/PV → i = e^δ - 1
            delta = pmt / pv
            i_    = math.exp(delta) - 1
            formula = f"δ = PMT/PV = {delta:.8f} → i = e^δ − 1"
        if i_ <= 0:
            return {"error": f"Computed i={i_:.6f} is invalid (must be > 0)."}
        return {"result": {"pv": pv, "pmt": pmt, "i": round(i_, 8),
                            "i_pct": round(i_ * 100, 6),
                            "annuity_type": annuity_type, "formula_used": formula}}


# ── Function 3: m-thly Annuity ────────────────────────────────────────────────

def solve_annuity_mthly(pv:  Optional[float] = None,
                          av:  Optional[float] = None,
                          pmt: Optional[float] = None,
                          n:   Optional[float] = None,
                          i:   Optional[float] = None,
                          m:   int = 12,
                          annuity_type: str = "immediate") -> dict:
    """
    Solve for any missing variable in an annuity payable m-thly.

    PMT is the TOTAL ANNUAL payment (paid in m equal instalments of PMT/m).
    n is the term in YEARS.

    Formulas (all algebraic):
      Annuity-immediate payable m-thly:
        a^(m)(n,i) = (1 − v^n) / i^(m)
        where i^(m) = m × [(1+i)^(1/m) − 1]  (nominal rate convertible m-thly)

      Annuity-due payable m-thly:
        ä^(m)(n,i) = (1 − v^n) / d^(m)
        where d^(m) = m × [1 − (1+i)^(−1/m)]

      PV = PMT × a^(m)(n,i)   [or ä^(m)]
      AV = PV × (1+i)^n

    ⚠ Solving for i uses Newton-Raphson (no closed-form).

    m: payment frequency per year (e.g. 12 = monthly, 4 = quarterly, 2 = semi-annual)
    annuity_type: "immediate" (default) or "due"

    Returns {"result": {"pv","av","pmt","n","i","m","i_m","d_m","annuity_factor",...}}
    or      {"error": str}
    """
    if m <= 0 or not isinstance(m, int):
        return {"error": f"m={m} must be a positive integer (payment frequency per year)."}
    if annuity_type not in ("immediate", "due"):
        return {"error": "annuity_type must be 'immediate' or 'due'."}

    err = _chk_rate(i)
    if err: return err
    for val, name in [(pmt, "pmt"), (n, "n"), (pv, "pv"), (av, "av")]:
        if val is not None:
            e = _chk_pos(val, name)
            if e: return e

    def _mthly_factor(i_, n_, type_):
        v = 1 / (1 + i_)
        vn = v ** n_
        i_m = m * ((1 + i_) ** (1 / m) - 1)
        d_m = m * (1 - (1 + i_) ** (-1 / m))
        denom = i_m if type_ == "immediate" else d_m
        if abs(denom) < 1e-12:
            return n_, i_m, d_m
        a_m = (1 - vn) / denom
        return a_m, i_m, d_m

    def _result(pv_, av_, pmt_, n_, i_, solved):
        a_m, i_m, d_m = _mthly_factor(i_, n_, annuity_type)
        return {"result": {
            "pv":             round(pv_,  6),
            "av":             round(av_,  6),
            "pmt_annual":     round(pmt_, 6),
            "pmt_per_period": round(pmt_ / m, 6),
            "n":              round(n_,   6),
            "i":              round(i_,   8),
            "i_pct":          round(i_ * 100, 6),
            "m":              m,
            "i_m":            round(i_m,  8),
            "d_m":            round(d_m,  8),
            "annuity_factor": round(a_m,  8),
            "annuity_type":   annuity_type,
            "solved_for":     solved,
        }}

    # PMT, n, i all given → compute PV and AV
    if pmt is not None and n is not None and i is not None:
        a_m, i_m, d_m = _mthly_factor(i, n, annuity_type)
        pv_ = pmt * a_m
        av_ = pv_ * (1 + i) ** n
        return _result(pv_, av_, pmt, n, i, "pv and av")

    # Solve for PMT
    if pmt is None and n is not None and i is not None:
        a_m, i_m, d_m = _mthly_factor(i, n, annuity_type)
        if abs(a_m) < 1e-12:
            return {"error": "Annuity factor is zero — cannot solve for PMT."}
        if pv is not None:
            pmt_ = pv / a_m
            av_  = pv * (1 + i) ** n
            return _result(pv, av_, pmt_, n, i, "pmt")
        if av is not None:
            pv_  = av / (1 + i) ** n
            pmt_ = pv_ / a_m
            return _result(pv_, av, pmt_, n, i, "pmt")

    # Solve for i (Newton-Raphson)
    if i is None and pmt is not None and n is not None:
        target = pv if pv is not None else av / (1 + 0.05) ** n  # rough
        if pv is not None:
            # Numerical: bisect then Newton
            for i0 in [0.05, 0.10, 0.01, 0.08]:
                i_ = i0
                for _ in range(300):
                    if i_ <= -1 + 1e-9: break
                    try:
                        a_m, _, _ = _mthly_factor(i_, n, annuity_type)
                        f  = pmt * a_m - pv
                        h  = 1e-7
                        ah, _, _ = _mthly_factor(i_ + h, n, annuity_type)
                        df = (pmt * ah - pv - f) / h
                    except Exception:
                        break
                    if abs(df) < 1e-15: break
                    i_new = i_ - f / df
                    if abs(i_new - i_) < 1e-10:
                        av_ = pv * (1 + i_new) ** n
                        return _result(pv, av_, pmt, n, i_new, "i (Newton-Raphson)")
                    i_ = i_new
            return {"error": "Newton-Raphson did not converge for i. Check inputs."}

    return {"error": (
        "Insufficient inputs. Provide at least three of: pv, av, pmt, n, i. "
        "Most common: give pmt, n, i to get both pv and av."
    )}


# ── Function 4: Continuous Annuity ────────────────────────────────────────────

def solve_continuous_annuity(pv:       Optional[float] = None,
                               av:       Optional[float] = None,
                               pmt_rate: Optional[float] = None,
                               n:        Optional[float] = None,
                               i:        Optional[float] = None) -> dict:
    """
    Solve for any missing variable in a continuously-paid annuity.

    pmt_rate: the constant payment RATE per unit time (e.g. 1000 means
              $1,000 per year paid continuously).

    Formulas (all algebraic):
      ā(n,i)  = (1 − v^n) / δ      PV factor
      s̄(n,i)  = ((1+i)^n − 1) / δ  AV factor
      where δ = ln(1+i)  (force of interest)

      PV = pmt_rate × ā(n,i)
      AV = pmt_rate × s̄(n,i) = PV × (1+i)^n

    ⚠ Solving for i uses Newton-Raphson (no closed-form).

    Returns {"result": {"pv","av","pmt_rate","n","i","delta","a_bar","s_bar"}}
    or      {"error": str}
    """
    err = _chk_rate(i)
    if err: return err
    for val, name in [(pmt_rate, "pmt_rate"), (n, "n"), (pv, "pv"), (av, "av")]:
        if val is not None:
            e = _chk_pos(val, name)
            if e: return e

    def _factors(i_, n_):
        if abs(i_) < 1e-12:
            return n_, n_, 0.0
        delta = math.log(1 + i_)
        v     = 1 / (1 + i_)
        a_bar = (1 - v ** n_) / delta
        s_bar = ((1 + i_) ** n_ - 1) / delta
        return a_bar, s_bar, delta

    def _result(pv_, av_, pmt_, n_, i_, solved):
        a_bar, s_bar, delta = _factors(i_, n_)
        return {"result": {
            "pv":       round(pv_,    6),
            "av":       round(av_,    6),
            "pmt_rate": round(pmt_,   6),
            "n":        round(n_,     6),
            "i":        round(i_,     8),
            "i_pct":    round(i_*100, 6),
            "delta":    round(delta,  8),
            "a_bar":    round(a_bar,  8),
            "s_bar":    round(s_bar,  8),
            "solved_for": solved,
        }}

    # PMT, n, i all given
    if pmt_rate is not None and n is not None and i is not None:
        a_bar, s_bar, delta = _factors(i, n)
        pv_ = pmt_rate * a_bar
        av_ = pmt_rate * s_bar
        return _result(pv_, av_, pmt_rate, n, i, "pv and av")

    # Solve for pmt_rate
    if pmt_rate is None and n is not None and i is not None:
        a_bar, s_bar, delta = _factors(i, n)
        if pv is not None:
            if abs(a_bar) < 1e-12:
                return {"error": "ā(n,i) is zero — cannot solve for pmt_rate."}
            pmt_ = pv / a_bar
            av_  = pmt_ * s_bar
            return _result(pv, av_, pmt_, n, i, "pmt_rate")
        if av is not None:
            if abs(s_bar) < 1e-12:
                return {"error": "s̄(n,i) is zero — cannot solve for pmt_rate."}
            pmt_ = av / s_bar
            pv_  = pmt_ * a_bar
            return _result(pv_, av, pmt_, n, i, "pmt_rate")

    # Solve for n (algebraic)
    if n is None and pmt_rate is not None and i is not None:
        if i <= 0:
            return {"error": "i must be > 0 to solve for n."}
        delta = math.log(1 + i)
        if pv is not None:
            # pv = pmt * (1-v^n)/delta → v^n = 1 - pv*delta/pmt
            rhs = 1 - pv * delta / pmt_rate
            if rhs <= 0:
                return {"error": "No finite n — PV exceeds continuous perpetuity value PMT/δ."}
            n_  = -math.log(rhs) / math.log(1 + i)
            av_ = pmt_rate * _factors(i, n_)[1]
            return _result(pv, av_, pmt_rate, n_, i, "n")
        if av is not None:
            rhs = 1 + av * delta / pmt_rate
            n_  = math.log(rhs) / math.log(1 + i)
            pv_ = pmt_rate * _factors(i, n_)[0]
            return _result(pv_, av, pmt_rate, n_, i, "n")

    # Solve for i (Newton-Raphson)
    if i is None and pmt_rate is not None and n is not None:
        for i0 in [0.05, 0.08, 0.01, 0.15]:
            i_ = i0
            for _ in range(300):
                if i_ <= -1 + 1e-9: break
                try:
                    a_b, s_b, _ = _factors(i_, n)
                    target_val  = pv if pv is not None else av
                    factor      = a_b if pv is not None else s_b
                    f  = pmt_rate * factor - target_val
                    h  = 1e-7
                    ah, sh, _ = _factors(i_ + h, n)
                    fh = pmt_rate * (ah if pv is not None else sh) - target_val
                    df = (fh - f) / h
                except Exception:
                    break
                if abs(df) < 1e-15: break
                i_new = i_ - f / df
                if abs(i_new - i_) < 1e-10:
                    a_b, s_b, _ = _factors(i_new, n)
                    pv_ = pmt_rate * a_b
                    av_ = pmt_rate * s_b
                    return _result(pv_, av_, pmt_rate, n, i_new, "i (Newton-Raphson)")
                i_ = i_new
        return {"error": "Newton-Raphson did not converge for i."}

    return {"error": "Insufficient inputs. Provide at least three of: pv, av, pmt_rate, n, i."}


# ── Function 5: Arithmetic Annuity ────────────────────────────────────────────

def solve_arithmetic_annuity(first_payment:  float,
                               common_diff:    float,
                               n:              float,
                               i:              float,
                               annuity_type:   str = "immediate",
                               perpetuity:     bool = False) -> dict:
    """
    Present and accumulated value for an annuity with payments in arithmetic progression.

    Payments:  P,  P+Q,  P+2Q,  ...,  P+(n−1)Q
      where P = first_payment, Q = common_diff

    Formulas (all algebraic):
      PV  = P × a(n,i)  +  Q/i × [a(n,i) − n×v^n]   [immediate]
          = P × a(n,i)  +  Q × (Ia)(n,i)
      where:
        (Ia)(n,i)  = [ä(n,i) − n×v^n] / i     (increasing annuity factor)
        (Da)(n,i)  = [n − a(n,i)] / i          (decreasing annuity factor, when Q < 0)

      Perpetuity (n → ∞):
        PV  = P/i  +  Q/i²    [immediate]
        PV  = P/d  +  Q/(id)  [due]

    For annuity-due, multiply PV_immediate × (1+i).
    AV = PV × (1+i)^n

    common_diff may be negative (decreasing annuity).
    perpetuity=True ignores n and uses the perpetuity formula.

    Returns {"result": {"pv","av","first_payment","common_diff","n","i","annuity_type"}}
    or      {"error": str}
    """
    if annuity_type not in ("immediate", "due"):
        return {"error": "annuity_type must be 'immediate' or 'due'."}
    err = _chk_rate(i)
    if err: return err
    if i is not None and i <= 0 and perpetuity:
        return {"error": "i must be > 0 for a perpetuity."}

    if perpetuity:
        if i <= 0:
            return {"error": "i must be > 0 for perpetuity."}
        if annuity_type == "immediate":
            d   = i / (1 + i)
            pv_ = first_payment / i + common_diff / i ** 2
            formula = "PV = P/i + Q/i²"
        else:
            d   = i / (1 + i)
            pv_ = first_payment / d + common_diff / (i * d)
            formula = "PV = P/d + Q/(i·d)"
        return {"result": {
            "pv":            round(pv_, 6),
            "av":            "∞ (perpetuity)",
            "first_payment": first_payment,
            "common_diff":   common_diff,
            "n":             "∞",
            "i":             i,
            "annuity_type":  annuity_type,
            "formula_used":  formula,
        }}

    # Finite term
    if n is None or n <= 0:
        return {"error": "n must be a positive number for a finite annuity."}

    if abs(i) < 1e-12:
        # Sum of AP: n/2 × (2P + (n-1)Q)
        pv_ = n / 2 * (2 * first_payment + (n - 1) * common_diff)
        av_ = pv_
        ia_factor = None
    else:
        v   = 1 / (1 + i)
        vn  = v ** n
        a   = (1 - vn) / i          # a(n,i) immediate
        a_due = a * (1 + i)          # ä(n,i)
        ia  = (a_due - n * vn) / i  # (Ia)(n,i) immediate

        pv_imm = first_payment * a + common_diff * ia
        pv_    = pv_imm * (1 + i) if annuity_type == "due" else pv_imm
        av_    = pv_ * (1 + i) ** n
        ia_factor = ia

    return {"result": {
        "pv":              round(pv_, 6),
        "av":              round(av_, 6),
        "first_payment":   first_payment,
        "common_diff":     common_diff,
        "n":               n,
        "i":               i,
        "i_pct":           round(i * 100, 4),
        "annuity_type":    annuity_type,
        "Ia_factor":       round(ia_factor, 8) if ia_factor is not None else None,
        "solved_for":      "pv and av",
    }}


# ── Function 6: Geometric Annuity ─────────────────────────────────────────────

def solve_geometric_annuity(first_payment: float,
                              growth_rate:   float,
                              n:             Optional[float] = None,
                              i:             Optional[float] = None,
                              annuity_type:  str = "immediate",
                              perpetuity:    bool = False) -> dict:
    """
    Present and accumulated value for an annuity with payments in geometric progression.

    Payments:  P,  P(1+g),  P(1+g)²,  ...,  P(1+g)^(n−1)
      where P = first_payment, g = growth_rate

    Formulas (all algebraic):
      When i ≠ g:
        PV_immediate  = P × [1 − ((1+g)/(1+i))^n] / (i − g)
        PV_due        = PV_immediate × (1+i)

      When i = g (special case):
        PV_immediate  = P × n × v  =  P × n / (1+i)
        PV_due        = P × n

      Perpetuity (n → ∞), requires g < i:
        PV_immediate  = P / (i − g)
        PV_due        = P × (1+i) / (i − g)

      AV = PV × (1+i)^n

    growth_rate g may be negative (geometrically decreasing).
    perpetuity=True ignores n and uses the perpetuity formula.

    Returns {"result": {"pv","av","first_payment","growth_rate","n","i","annuity_type"}}
    or      {"error": str}
    """
    if annuity_type not in ("immediate", "due"):
        return {"error": "annuity_type must be 'immediate' or 'due'."}
    err = _chk_rate(i)
    if err: return err
    if i is None:
        return {"error": "Interest rate i must be provided for geometric annuity."}
    if growth_rate > 1:
        return {"error": f"growth_rate={growth_rate} looks like a percentage. Pass as decimal (e.g. 0.03)."}
    if first_payment <= 0:
        return {"error": "first_payment must be positive."}

    if perpetuity:
        if i <= 0:
            return {"error": "i must be > 0 for geometric perpetuity."}
        if growth_rate >= i:
            return {"error": (
                f"growth_rate g={growth_rate} ≥ i={i}: "
                "PV of geometric perpetuity is infinite (series diverges)."
            )}
        if annuity_type == "immediate":
            pv_ = first_payment / (i - growth_rate)
            formula = "PV = P / (i − g)"
        else:
            pv_ = first_payment * (1 + i) / (i - growth_rate)
            formula = "PV = P × (1+i) / (i − g)"
        return {"result": {
            "pv":            round(pv_, 6),
            "av":            "∞ (perpetuity)",
            "first_payment": first_payment,
            "growth_rate":   growth_rate,
            "n":             "∞",
            "i":             i,
            "annuity_type":  annuity_type,
            "formula_used":  formula,
        }}

    if n is None or n <= 0:
        return {"error": "n must be a positive number for a finite annuity."}

    v = 1 / (1 + i)

    if abs(i - growth_rate) < 1e-12:
        # Special case i = g
        pv_imm = first_payment * n * v
        formula = "i = g special case: PV = P × n × v"
    else:
        r = (1 + growth_rate) / (1 + i)
        pv_imm = first_payment * (1 - r ** n) / (i - growth_rate)
        formula = f"PV = P × [1 − ((1+g)/(1+i))^n] / (i − g)"

    pv_ = pv_imm * (1 + i) if annuity_type == "due" else pv_imm
    av_ = pv_ * (1 + i) ** n

    return {"result": {
        "pv":            round(pv_, 6),
        "av":            round(av_, 6),
        "first_payment": first_payment,
        "growth_rate":   growth_rate,
        "g_pct":         round(growth_rate * 100, 4),
        "n":             n,
        "i":             i,
        "i_pct":         round(i * 100, 4),
        "annuity_type":  annuity_type,
        "formula_used":  formula,
        "solved_for":    "pv and av",
    }}


# ── Golden set ─────────────────────────────────────────────────────────────────

def run_golden_set():
    checks = []

    # 1. Level annuity-immediate: PMT=1000, n=5, i=6% → PV
    r = solve_annuity(pmt=1000, n=5, i=0.06)
    checks.append(("Annuity-imm PV (1000,5,6%)", r["result"]["pv"], 4212.364))

    # 2. Level annuity-immediate: PMT=1000, n=5, i=6% → AV
    checks.append(("Annuity-imm AV (1000,5,6%)", r["result"]["av"], 5637.093))

    # 3. Annuity-due PV
    r = solve_annuity(pmt=1000, n=5, i=0.06, annuity_type="due")
    checks.append(("Annuity-due PV (1000,5,6%)", r["result"]["pv"], 4465.106))

    # 4. Solve for PMT given PV
    r = solve_annuity(pv=4212.364, n=5, i=0.06)
    checks.append(("Solve PMT from PV", r["result"]["pmt"], 1000.0))

    # 5. Solve for n
    r = solve_annuity(pv=4212.364, pmt=1000, i=0.06)
    checks.append(("Solve n", r["result"]["n"], 5.0))

    # 6. Solve for i (Newton-Raphson)
    r = solve_annuity(pv=4212.364, pmt=1000, n=5)
    checks.append(("Solve i (Newton-Raphson)", r["result"]["i"], 0.06))

    # 7. Perpetuity-immediate
    r = solve_perpetuity(pmt=1000, i=0.05)
    checks.append(("Perpetuity-imm PV", r["result"]["pv"], 20000.0))

    # 8. Monthly annuity (m=12)
    r = solve_annuity_mthly(pmt=12000, n=5, i=0.06, m=12)
    # PV = 12000 × a^(12)(5,6%)  where i^(12) = 12×((1.06)^(1/12)-1) ≈ 0.058411
    i12 = 12 * ((1.06) ** (1/12) - 1)
    expected_pv = 12000 * (1 - 1.06**-5) / i12
    checks.append(("Monthly annuity PV", r["result"]["pv"], round(expected_pv, 3)))

    # 9. Continuous annuity
    r = solve_continuous_annuity(pmt_rate=1000, n=5, i=0.06)
    delta = math.log(1.06)
    expected = 1000 * (1 - 1.06**-5) / delta
    checks.append(("Continuous annuity PV", r["result"]["pv"], round(expected, 3)))

    # 10. Arithmetic increasing annuity
    r = solve_arithmetic_annuity(first_payment=100, common_diff=10, n=5, i=0.05)
    # PV = 100×a(5,5%) + 10×(Ia)(5,5%)
    a  = (1 - 1.05**-5) / 0.05
    a_due = a * 1.05
    ia = (a_due - 5 * 1.05**-5) / 0.05
    expected = 100 * a + 10 * ia
    checks.append(("Arith increasing PV", r["result"]["pv"], round(expected, 3)))

    # 11. Geometric annuity
    r = solve_geometric_annuity(first_payment=1000, growth_rate=0.03, n=5, i=0.07)
    rr = (1.03/1.07)
    expected = 1000 * (1 - rr**5) / (0.07 - 0.03)
    checks.append(("Geometric annuity PV", r["result"]["pv"], round(expected, 3)))

    # 12. Geometric i=g special case
    r = solve_geometric_annuity(first_payment=1000, growth_rate=0.06, n=5, i=0.06)
    expected = 1000 * 5 / 1.06
    checks.append(("Geometric i=g PV", r["result"]["pv"], round(expected, 3)))

    tol = 0.05  # dollar tolerance
    passed = failed = 0
    for label, got, expected in checks:
        ok = abs(got - expected) <= tol
        print(f"{'✅' if ok else '❌'}  {label}: got {got:.4f}  expected {expected:.4f}")
        if ok: passed += 1
        else:  failed += 1
    print(f"\n{passed}/{passed+failed} passed")


if __name__ == "__main__":
    run_golden_set()
