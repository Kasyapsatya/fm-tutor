"""General maths tools: one small set that serves any syllabus.

The agent writes the equation. These tools solve it. There is no separate
"quadratic tool" or "simultaneous equations tool".

Expressions are read by a restricted parser. Only numbers, named unknowns,
+ - * / **, the functions in FUNCTIONS and the two forms in SERIES are allowed,
so text written by a model is never executed as code.
"""
import ast
import math
import operator
from typing import Dict, List, Optional

import algebra


def _a(n, i):
    return n if abs(i) < 1e-12 else (1 - (1 + i) ** (-n)) / i


def _s(n, i):
    return n if abs(i) < 1e-12 else ((1 + i) ** n - 1) / i


def _delta_ratio(i):
    return 1.0 if abs(i) < 1e-12 else i / math.log1p(i)


def _ia(n, i):
    return n * (n + 1) / 2 if abs(i) < 1e-9 else (_a(n, i) * (1 + i) - n * (1 + i) ** (-n)) / i


def _da(n, i):
    return n * (n + 1) / 2 if abs(i) < 1e-9 else (n - _a(n, i)) / i


def _ga(n, i, g):
    return n / (1 + i) if abs(i - g) < 1e-12 else (1 - ((1 + g) / (1 + i)) ** n) / (i - g)


FUNCTIONS = {
    "a": _a, "s": _s,                                   # immediate
    "adue": lambda n, i: _a(n, i) * (1 + i), "sdue": lambda n, i: _s(n, i) * (1 + i),
    "abar": lambda n, i: _a(n, i) * _delta_ratio(i), "sbar": lambda n, i: _s(n, i) * _delta_ratio(i),
    "Ia": _ia, "Da": _da,                               # 1, 2, ..., n and n, n-1, ..., 1
    "ga": _ga,                                          # 1, (1+g), (1+g)^2, ... for n payments
    "exp": math.exp, "ln": math.log, "sqrt": math.sqrt,
}
SERIES = ("total", "integral")  # total(formula, k, first, last) and integral(formula, t, from, to)
ALLOWED = ("numbers, + - * / **, exp, ln, sqrt, the annuity symbols a(n,i), s(n,i), adue(n,i), sdue(n,i), "
           "abar(n,i), sbar(n,i), Ia(n,i), Da(n,i), ga(n,i,g), total(formula, k, first, last) "
           "and integral(formula, t, from, to)")
OPERATORS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
             ast.Div: operator.truediv, ast.Pow: operator.pow}


def _check(node, names):
    if isinstance(node, ast.Constant):
        if type(node.value) not in (int, float):
            raise ValueError("only numbers are allowed")
    elif isinstance(node, ast.Name):
        if node.id not in names:
            raise ValueError(f"unknown name '{node.id}'")
    elif isinstance(node, ast.BinOp) and type(node.op) in OPERATORS:
        _check(node.left, names)
        _check(node.right, names)
    elif isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
        _check(node.operand, names)
    elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name) \
            and node.func.id in SERIES and not node.keywords:
        if len(node.args) != 4 or not isinstance(node.args[1], ast.Name) or node.args[1].id in names:
            raise ValueError(f"write {node.func.id}(formula, k, first, last) with a new name for k")
        _check(node.args[0], names | {node.args[1].id})
        _check(node.args[2], names)
        _check(node.args[3], names)
    elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name) \
            and node.func.id in FUNCTIONS and not node.keywords:
        for arg in node.args:
            _check(arg, names)
    else:
        raise ValueError(f"only unknowns and these are allowed: {ALLOWED}")


def _value(node, values):
    if isinstance(node, ast.Constant):
        return float(node.value)
    if isinstance(node, ast.Name):
        return values[node.id]
    if isinstance(node, ast.BinOp):
        return OPERATORS[type(node.op)](_value(node.left, values), _value(node.right, values))
    if isinstance(node, ast.UnaryOp):
        v = _value(node.operand, values)
        return -v if isinstance(node.op, ast.USub) else v
    if node.func.id in SERIES:
        return _series(node, values)
    return FUNCTIONS[node.func.id](*[_value(arg, values) for arg in node.args])


def _series(node, values):
    formula, name = node.args[0], node.args[1].id
    start, stop = _value(node.args[2], values), _value(node.args[3], values)
    inner = dict(values)

    def at(x):
        inner[name] = x
        return _value(formula, inner)
    if node.func.id == "total":
        if stop - start > 2000:
            raise ValueError("a total can have at most 2,000 terms")
        return float(sum(at(start + k) for k in range(int(math.floor(stop - start + 1e-9)) + 1)))
    steps = 100
    h = (stop - start) / steps
    return h / 3 * sum((1 if k in (0, steps) else 4 if k % 2 else 2) * at(start + k * h) for k in range(steps + 1))


def _tree(text, names):
    if len(text) > 500:
        raise ValueError("expression is too long")
    tree = ast.parse(text.strip().replace("^", "**"), mode="eval").body
    _check(tree, names)
    return tree


def _parse(text, names):
    tree = _tree(text, names)

    def f(values):
        try:
            v = _value(tree, values)
        except (ZeroDivisionError, OverflowError, ValueError, TypeError):
            return None
        return v if isinstance(v, float) and math.isfinite(v) else None
    return f


def _equation(text, names):
    if text.count("=") != 1:
        raise ValueError(f"write exactly one '=' in: {text}")
    left, right = (_parse(side, names) for side in text.split("="))

    def gap(values):
        l, r = left(values), right(values)
        return None if l is None or r is None else l - r

    def scale(values):
        return max(1.0, abs(left(values) or 0), abs(right(values) or 0))
    return gap, scale


def _roots_one(gap, name, lo, hi, points):
    def f(x):
        return gap({name: x})
    xs = [lo + (hi - lo) * k / points for k in range(points + 1)]
    ys = [f(x) for x in xs]
    found = [x for x, y in zip(xs, ys) if y == 0]
    for x0, x1, y0, y1 in zip(xs, xs[1:], ys, ys[1:]):
        if y0 is None or y1 is None or y0 * y1 >= 0:
            continue
        for _ in range(200):
            mid = (x0 + x1) / 2
            ym = f(mid)
            if ym is None:
                break
            if y0 * ym <= 0:
                x1 = mid
            else:
                x0, y0 = mid, ym
        found.append((x0 + x1) / 2)
    # A repeated root touches zero without crossing it.
    for k in range(1, points):
        y0, y1, y2 = ys[k - 1:k + 2]
        if None in (y0, y1, y2) or not (abs(y1) <= abs(y0) and abs(y1) <= abs(y2)):
            continue
        if y0 * y1 <= 0 or y1 * y2 <= 0 or y0 == y1 == y2:
            continue
        x0, x1 = xs[k - 1], xs[k + 1]
        for _ in range(200):
            m0, m1 = x0 + (x1 - x0) / 3, x1 - (x1 - x0) / 3
            f0, f1 = f(m0), f(m1)
            if f0 is None or f1 is None:
                break
            if abs(f0) < abs(f1):
                x1 = m1
            else:
                x0 = m0
        found.append((x0 + x1) / 2)
    return [{name: x} for x in found]


def _linear_solve(matrix, rhs):
    n = len(rhs)
    m = [row[:] + [b] for row, b in zip(matrix, rhs)]
    for c in range(n):
        p = max(range(c, n), key=lambda r: abs(m[r][c]))
        if abs(m[p][c]) < 1e-14:
            return None
        m[c], m[p] = m[p], m[c]
        for r in range(n):
            if r != c:
                k = m[r][c] / m[c][c]
                m[r] = [x - k * y for x, y in zip(m[r], m[c])]
    return [m[r][n] / m[r][r] for r in range(n)]


def _roots_many(gaps, names, lower, upper):
    starts = [0.5, 0.1, 0.9, 0.02, 0.3, 0.7]
    combos = [[s] * len(names) for s in starts]
    combos += [[starts[(j + k) % 6] for k in range(len(names))] for j in range(6)]
    found = []
    for combo in combos:
        x = [lo + (hi - lo) * c for lo, hi, c in zip(lower, upper, combo)]
        for _ in range(60):
            y = [g(dict(zip(names, x))) for g in gaps]
            if None in y:
                break
            jac = [[0.0] * len(names) for _ in gaps]
            bad = False
            for k in range(len(names)):
                h = 1e-6 * max(abs(x[k]), 1e-3)
                up, dn = x[:], x[:]
                up[k] += h
                dn[k] -= h
                for r, g in enumerate(gaps):
                    u, d = g(dict(zip(names, up))), g(dict(zip(names, dn)))
                    if u is None or d is None:
                        bad = True
                        break
                    jac[r][k] = (u - d) / (2 * h)
                if bad:
                    break
            step = None if bad else _linear_solve(jac, y)
            if step is None:
                break
            x = [v - s for v, s in zip(x, step)]
            if all(abs(s) <= 1e-12 * max(1, abs(v)) for s, v in zip(step, x)):
                break
        found.append(dict(zip(names, x)))
    return found


def solve_equations(equations: List[str], unknowns: List[str],
                    lower: List[float], upper: List[float]) -> dict:
    """Solve one equation, or several simultaneous equations, for the unknowns.

    Use this when no subject tool fits: a quadratic in v, two unknown payments,
    the yield on irregular cash flows, and so on. Write the equations yourself.

    equations: e.g. ["100*(1+i)**(-5) + 200*(1+i)**(-10) = 180"]
        or ["X*a(10,0.06) + Y*a(20,0.06) = 10000", "Y = 2*X"]
    unknowns: names used in the equations, e.g. ["i"] or ["X", "Y"]
    lower, upper: the sensible range for each unknown, in the same order.
        For an interest rate use decimals, e.g. lower [0.0001], upper [1].
    Allowed: numbers, + - * / **, exp, ln, sqrt, and actuarial annuity symbols, with i the
        effective rate per payment period: a(n,i), s(n,i) immediate; adue, sdue due;
        abar, sbar continuous; Ia(n,i) pays 1, 2, ..., n; Da(n,i) pays n, ..., 1;
        ga(n,i,g) pays 1, 1+g, (1+g)^2, ...;
        total(formula, k, first, last), e.g. "total(50*k*(1+i)**(-k), k, 1, 20)";
        integral(formula, t, from, to).

    Every solution returned has been substituted back into every equation.
    Linear and quadratic equations are solved exactly, including a quadratic in a power
    such as (1+i)**(-5), and all their solutions in the range are returned. Others, such as
    most yields, are searched for numerically. The result says which method was used.
    """
    try:
        n = len(unknowns)
        if not n or not len(equations) == len(lower) == len(upper) == n:
            return {"error": "Give the same number of equations, unknowns, lower and upper values."}
        if any(not u.isidentifier() or u in FUNCTIONS or u in SERIES for u in unknowns) or len(set(unknowns)) != n:
            return {"error": "Unknowns need distinct simple names that are not function names such as a or s."}
        if any(lo >= hi for lo, hi in zip(lower, upper)):
            return {"error": "Each lower value must be below its upper value."}
        pairs = [_equation(e, set(unknowns)) for e in equations]
        exact = algebra.solve([[_tree(side, set(unknowns)) for side in e.split("=")] for e in equations],
                              unknowns, FUNCTIONS)
    except (ValueError, SyntaxError) as e:
        return {"error": f"Could not solve this: {e}"}

    def fits(r):
        gaps = [g(r) for g, _ in pairs]
        return all(g is not None and abs(g) <= 1e-7 * scale(r) for g, (_, scale) in zip(gaps, pairs))

    if exact:
        raw = [r for r in ({u: float(v) for u, v in s.items()} for s in exact[0]) if fits(r)]
        method = f"exact algebra (SymPy): {exact[1]}"
        if not raw:
            return {"error": "There is no real solution. This is certain, because the equation was solved exactly. "
                             "Check the equation."}
    elif n == 1:
        points = 400 if any(word + "(" in equations[0] for word in SERIES) else 4000
        raw = _roots_one(pairs[0][0], unknowns[0], lower[0], upper[0], points)
        method = "numerical search of the whole range, because the equation is not linear or quadratic"
    else:
        raw = _roots_many([g for g, _ in pairs], unknowns, lower, upper)
        method = "numerical search from several starting points, so check whether other solutions exist"

    solutions = []
    for r in raw:
        if any(not lo <= r[u] <= hi for u, lo, hi in zip(unknowns, lower, upper)):
            continue
        if not fits(r):
            continue
        if any(all(abs(r[u] - q[u]) <= 1e-6 * max(1e-3, abs(r[u])) for u in unknowns) for q in solutions):
            continue
        solutions.append(r)
    solutions.sort(key=lambda r: [r[u] for u in unknowns])
    if not solutions and exact:
        return {"error": "Every solution is outside the range given: " + "; ".join(
            ", ".join(f"{u} = {v:.8g}" for u, v in r.items()) for r in raw) + ". Check the equation and the range."}
    if not solutions:
        return {"error": "No solution found in the range given. Check the equation and the range."}
    surds = [f"{u} = {text}" for s in (exact[0] if exact else []) for u, v in s.items()
             if any(abs(float(v) - r[u]) <= 1e-9 * max(1, abs(r[u])) for r in solutions) and (text := algebra.surd(v))]
    return {"result": {"solutions": [{u: round(v, 8) for u, v in r.items()} for r in solutions],
                       "how_many": len(solutions), "method": method, **({"exact_form": surds} if surds else {}),
                       "check": "each solution was substituted back and satisfies every equation"}}


def evaluate(expression: str, values: Optional[Dict[str, float]] = None) -> dict:
    """Work out one expression, e.g. "1000*a(10,0.05)*(1.05)**(-5)".

    values: numbers for any names used, e.g. {"i": 0.05}.
    Allowed: the same symbols as solve_equations, including adue, Ia, ga, total and integral.
    """
    values = {k: float(v) for k, v in (values or {}).items()}
    try:
        v = _parse(expression, set(values))(values)
    except (ValueError, SyntaxError) as e:
        return {"error": f"Could not read the expression: {e}"}
    return {"error": "The expression has no real value."} if v is None else {"result": {"value": round(v, 8)}}


def calculus(expression: str, variable: str, operation: str, at: Optional[float] = None,
             lower: Optional[float] = None, upper: Optional[float] = None) -> dict:
    """Numerical derivative at a point, or integral over a range.

    operation "derivative" needs at. operation "integral" needs lower and upper.
    Example, force of interest: calculus("0.04 + 0.01*t", "t", "integral", lower=0, upper=5)
    """
    try:
        f = _parse(expression, {variable})
    except (ValueError, SyntaxError) as e:
        return {"error": f"Could not read the expression: {e}"}
    if operation == "derivative" and at is not None:
        h = 1e-3 * max(1.0, abs(at)) if abs(at) > 1 else 1e-4
        ys = [f({variable: at + k * h}) for k in (-2, -1, 1, 2)]
        if None in ys:
            return {"error": "The expression has no real value near that point."}
        return {"result": {"value": round((ys[0] - 8 * ys[1] + 8 * ys[2] - ys[3]) / (12 * h), 6)}}
    if operation == "integral" and lower is not None and upper is not None:
        n = 2000
        h = (upper - lower) / n
        ys = [f({variable: lower + k * h}) for k in range(n + 1)]
        if None in ys:
            return {"error": "The expression has no real value somewhere in that range."}
        total = ys[0] + ys[-1] + 4 * sum(ys[1:-1:2]) + 2 * sum(ys[2:-1:2])
        return {"result": {"value": round(total * h / 3, 8)}}
    return {"error": 'Use "derivative" with at, or "integral" with lower and upper.'}


def scan(expression: str, variable: str, start: int, stop: int, find: str = "minimum",
         target: Optional[float] = None) -> dict:
    """Try every whole number from start to stop.

    find: "minimum", "maximum", or "first_at_least" (needs target).
    Example, payments needed: scan("100*a(n,0.05)", "n", 1, 60, "first_at_least", 1000)
    """
    if stop < start or stop - start > 5000:
        return {"error": "Use a range of at most 5,000 whole numbers, with stop not below start."}
    if find not in ("minimum", "maximum", "first_at_least") or (find == "first_at_least" and target is None):
        return {"error": 'find must be "minimum", "maximum", or "first_at_least" with a target.'}
    try:
        f = _parse(expression, {variable})
    except (ValueError, SyntaxError) as e:
        return {"error": f"Could not read the expression: {e}"}
    cases = [(k, f({variable: float(k)})) for k in range(start, stop + 1)]
    cases = [(k, v) for k, v in cases if v is not None]
    if find == "first_at_least":
        cases = [(k, v) for k, v in cases if v >= target][:1]
    if not cases:
        return {"error": "No case in the range meets the condition."}
    k, v = (max if find == "maximum" else min)(cases, key=lambda c: c[1])
    return {"result": {variable: k, "value": round(v, 8)}}
