"""Exact solutions with SymPy, for equations that are linear or quadratic.

This also covers an equation that is quadratic in a power, such as 100 v^5 + 200 v^10 = 180 with v = 1/(1+i), and
simultaneous equations that come down to one of these. Anything else returns None, and maths_tools.py then searches
for the solutions numerically.

SymPy never reads the model's text. Its own reader runs what it is given as code, so the equations arrive here as
trees that maths_tools.py has already checked, and each step is rebuilt as a SymPy object.
"""
import ast
from functools import reduce

import sympy as sp
from sympy.core.numbers import igcd, ilcm

ARITHMETIC = {ast.Add: lambda x, y: x + y, ast.Sub: lambda x, y: x - y, ast.Mult: lambda x, y: x * y}
BIG = 20000  # bits in a whole number before a constant is rounded to 16 digits instead


class NotExact(Exception):
    """This equation is not linear or quadratic, or is too large to handle exactly."""


def _bits(x):
    return max(abs(x.p).bit_length(), x.q.bit_length())


def _rational(x):
    x = sp.sympify(x)
    return x if x.is_Rational else sp.Rational(repr(float(x)))


def _power(base, exponent):
    if not exponent.is_Rational:
        raise NotExact
    if base.is_Rational:
        if exponent.is_Integer and _bits(base) * abs(exponent) <= BIG:
            return base ** exponent
        return _rational(float(base) ** float(exponent))
    if not (base.is_Symbol or (exponent.is_Integer and 0 <= exponent <= 2)):
        base = sp.expand(base)
        x = base.free_symbols
        if len(x) != 1 or not base.is_polynomial(*x) or sp.degree(base, *x) != 1:
            raise NotExact
    return base ** exponent


def _build(node, names, functions):
    """The checked tree as a SymPy expression with exact fractions: 0.05 becomes 1/20."""
    def go(n):
        return _build(n, names, functions)
    if isinstance(node, ast.Constant):
        return sp.Rational(repr(node.value))
    if isinstance(node, ast.Name):
        return names[node.id]
    if isinstance(node, ast.UnaryOp):
        return -go(node.operand) if isinstance(node.op, ast.USub) else go(node.operand)
    if isinstance(node, ast.BinOp):
        x, y = go(node.left), go(node.right)
        if isinstance(node.op, ast.Div):
            return x * _power(y, sp.Integer(-1))
        return _power(x, y) if isinstance(node.op, ast.Pow) else ARITHMETIC[type(node.op)](x, y)
    name = node.func.id
    if name == "integral":
        raise NotExact
    if name == "total":
        first, last = go(node.args[2]), go(node.args[3])
        if not (first.is_Rational and last.is_Rational) or last - first > 480:
            raise NotExact
        terms = range(int(sp.floor(last - first)) + 1)
        return sp.Add(*[_build(node.args[0], {**names, node.args[1].id: first + k}, functions) for k in terms])
    args = [go(a) for a in node.args]
    if all(a.is_Rational for a in args):
        exact = name in ("a", "s", "adue", "sdue", "Ia", "Da", "ga") and args[0].is_Integer \
            and abs(args[0]) * _bits(1 + args[1]) <= BIG
        return _rational(functions[name](*(args if exact else map(float, args))))
    if name in ("a", "s", "adue", "sdue") and len(args) == 2 and args[0].is_Integer and 1 <= args[0] <= 12:
        n, u = int(args[0]), 1 + args[1]
        first = {"a": -n, "s": 0, "adue": 1 - n, "sdue": 1}[name]
        return sp.Add(*[_power(u, sp.Integer(first + k)) for k in range(n)])
    if name == "sqrt":
        return _power(args[0], sp.Rational(1, 2))
    raise NotExact


def _root(x, degree):
    """The positive root, kept as a surd if it is short, otherwise to 50 digits."""
    if x.is_Rational and _bits(x) <= 64:
        return sp.root(x, degree) if x.p else x
    return sp.N(x, 50) ** (1 / sp.Rational(degree))


def _in_one_unknown(expr, x):
    """Every real solution of expr = 0, and what kind of equation it was."""
    bases = {sp.expand(p.base) for p in expr.atoms(sp.Pow) if p.has(x)} - {x}
    u, back = x, None
    if len(bases) == 1:  # work in 1+i rather than i
        base = bases.pop()
        if not base.is_polynomial(x) or sp.degree(base, x) != 1:
            raise NotExact
        u = sp.Symbol("u", positive=True)
        slope, level = base.coeff(x, 1), base.coeff(x, 0)
        # Replace the powers first, so that (1+i)**(-60) becomes one term.
        expr = expr.replace(lambda e: e.is_Pow and e.has(x) and sp.expand(e.base) == base, lambda e: u ** e.exp)
        expr = expr.subs(x, (u - level) / slope)
        back = (slope, level)
    elif bases and any(p.has(x) and p.base != x and not (p.exp.is_Integer and p.exp > 0) for p in expr.atoms(sp.Pow)):
        expr = sp.together(expr)
    expr = sp.expand(expr)
    if any(p.has(u) and p.base != u for p in expr.atoms(sp.Pow)):
        expr = sp.expand(sp.fraction(sp.together(expr))[0])
    terms = {}
    for term in sp.Add.make_args(expr):
        c, e = term.as_coeff_exponent(u)
        if c.has(u) or not c.is_Rational or not e.is_Rational:
            raise NotExact
        terms[e] = terms.get(e, 0) + c
    terms = {e: c for e, c in terms.items() if c != 0}
    if not terms:
        raise ValueError("The equation is true for every value of " + str(x) + ".")
    low = min(terms)
    zero = low > 0
    powers = {e - low: c for e, c in terms.items()}
    others = [e for e in powers if e]
    if not others:
        roots, kind = [], "linear"
    else:
        q = reduce(ilcm, [e.q for e in others])
        g = sp.Rational(reduce(igcd, [int(e * q) for e in others]), q)
        if max(others) / g > 2:
            raise NotExact
        c0, c1, c2 = (powers.get(k * g, sp.Integer(0)) for k in range(3))
        if c2 == 0:
            ws, kind = [-c0 / c1], "linear"
        else:
            kind = "quadratic"
            d = c1 ** 2 - 4 * c2 * c0
            if d < 0 and -d < sp.Rational(1, 10 ** 12) * (c1 ** 2 + abs(4 * c2 * c0)):
                d = sp.Integer(0)  # a repeated root, with rounded numbers in the equation
            half = _root(d, 2) if d >= 0 else None
            ws = [] if d < 0 else [(-c1 + s * half) / (2 * c2) for s in ((1, -1) if d else (0,))]
        roots = []
        for w in ws:
            if g == 1:
                roots.append(w)
            elif w > 0:
                root = w ** (1 / g) if not w.is_Rational or _bits(w) <= 64 else sp.N(w, 50) ** (1 / g)
                roots += [root, -root] if g.is_Integer and g % 2 == 0 else [root]
            elif w < 0 and g.is_Integer and g % 2:
                roots.append(-((-w) ** (1 / g)))
            elif w == 0:
                roots.append(w)
        if max(terms) == 2 and all(e in (0, 1, 2) for e in terms):
            kind = "quadratic"
        elif g != 1:
            kind += f" in a power of {'1 + ' + str(x) if back == (1, 1) else 'one expression in ' + str(x) if back else x}"
    if zero:
        roots.append(sp.Integer(0))
    return [(r - back[1]) / back[0] if back else r for r in roots], kind


def _polynomial(expr, symbols):
    top = sp.expand(sp.fraction(sp.together(expr))[0])
    if not top.is_polynomial(*symbols):
        raise NotExact
    return top


def _many(exprs, symbols):
    """Use one equation to remove one unknown, until a single equation is left."""
    if len(symbols) == 1:
        roots, kind = _in_one_unknown(exprs[0], symbols[0])
        return [{symbols[0]: r} for r in roots], kind
    exprs = [_polynomial(e, symbols) for e in exprs]
    if any(sp.Poly(e, *symbols).total_degree() > 4 for e in exprs if e != 0):
        raise NotExact
    if all(e != 0 and sp.Poly(e, *symbols).total_degree() <= 1 for e in exprs):
        found = sp.linsolve(exprs, *symbols)
        if not found:
            raise ValueError("These equations contradict each other, so they have no solution.")
        values = next(iter(found))
        if any(v.free_symbols for v in values):
            raise ValueError("These equations do not fix the unknowns: one follows from the others.")
        return [dict(zip(symbols, values))], "linear"
    choices = []
    for k, e in enumerate(exprs):
        for x in symbols:
            if e != 0 and sp.degree(e, x) == 1:
                c, rest = e.coeff(x, 1), e.coeff(x, 0)
                if not c.free_symbols:
                    choices.append((0, k, str(x), x, c, rest))
                elif not sp.gcd(c, rest).free_symbols:  # c = 0 is then impossible, so no solution is lost
                    choices.append((1, k, str(x), x, c, rest))
    if not choices:
        raise NotExact
    _, k, _, x, c, rest = min(choices, key=lambda t: t[:3])
    value, left = -rest / c, [s for s in symbols if s != x]
    solutions, kind = _many([sp.together(e.subs(x, value)) for j, e in enumerate(exprs) if j != k], left)
    out = []
    for s in solutions:
        if c.subs(s) != 0:
            out.append({**s, x: value.subs(s)})
    return out, kind


def solve(pairs, names, functions):
    """Solutions as {name: SymPy number} and the kind of equation. None if it is not linear or quadratic.

    pairs: the checked trees of the left and right sides. A ValueError says that there is no answer, or no single one.
    """
    symbols = {n: sp.Symbol(n, real=True) for n in names}
    try:
        exprs = [_build(l, symbols, functions) - _build(r, symbols, functions) for l, r in pairs]
        solutions, kind = _many([sp.expand(e) if len(names) > 1 else e for e in exprs], [symbols[n] for n in names])
    except (NotExact, ZeroDivisionError, OverflowError, TypeError, sp.PolynomialError, NotImplementedError):
        return None
    return [{n: s[symbols[n]] for n in names} for s in solutions], kind


def surd(x):
    """The exact value as text, such as 5 - 2*sqrt(3). Empty if it has no root in it, or is too long to read."""
    if x.is_Rational or x.atoms(sp.Float):
        return ""
    text = str(sp.radsimp(x))
    return text if len(text) <= 40 else ""
