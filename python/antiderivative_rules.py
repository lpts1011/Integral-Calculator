"""Antiderivatives the engines miss: candidates by pattern, each one checked.

Every rule proposes a form and nothing is trusted: ``find_antiderivative``
returns a form only when its derivative equals the integrand at sample points
to 25 digits. The rules cover what competition problems use and the engines
lack: powers in the thousands, a square root of a sum of squares, a product of
roots times a polynomial, binomials such as (x^4 + 1)^(1/4), and a fractional
linear change of variable that turns a root into such a binomial.
"""

from __future__ import annotations

import contextlib
import math
import time
from functools import lru_cache
from itertools import product

SECONDS = 4.0
# A power this large must never be expanded.
BIG_POWER = 40
_DIGITS = 50
_POINTS = (
    "0.4137", "1.2731", "2.3719", "0.1583", "0.8719", "0.6473", "3.4171", "1.7193", "5.1379",
    "0.0391", "-0.3719", "-0.8317", "-1.4193", "-2.6171", "7.3191", "12.4173", "-5.7193",
)  # fmt: skip


def _x():
    from parser_utils import x_sym

    return x_sym


# Numerical checks.


def _evaluator(expr, real=True):
    """``expr`` on the app's real branch as an mpmath function that returns None where undefined.

    With ``real=False`` complex values are kept: log(x - 1) has the derivative
    1/(x - 1) on both sides of 1.
    """
    import mpmath
    from answer_checks import CHECK_RANGE
    from real_roots import real_odd_roots

    from solving import lambdify, unpolarify

    function = lambdify(_x(), real_odd_roots(unpolarify(expr), *CHECK_RANGE), "mpmath")

    def evaluate(point):
        try:
            value = mpmath.mpmathify(function(point))
        except Exception:
            return None
        if not mpmath.isfinite(value):
            return None
        if not real:
            return value
        if abs(mpmath.im(value)) > mpmath.mpf(10) ** -30 * (1 + abs(value)):
            return None
        return mpmath.re(value)

    return evaluate


def _derivative(function, point):
    import mpmath

    step = mpmath.mpf(10) ** -16
    values = [function(point + k * step) for k in (-2, -1, 1, 2)]
    if any(value is None for value in values):
        return None
    return (values[0] - 8 * values[1] + 8 * values[2] - values[3]) / (12 * step)


def differentiates_back(form, expr, needed=4) -> bool:
    """Whether the derivative of ``form`` is ``expr``, compared relative to its size."""
    import mpmath

    with mpmath.workdps(2 * _DIGITS):
        try:
            wanted, given = _evaluator(expr), _evaluator(form, real=False)
        except Exception:
            return False
        agreed = 0
        for text in _POINTS:
            point = mpmath.mpf(text)
            value = wanted(point)
            if value is None or value == 0:
                continue
            slope = _derivative(given, point)
            if slope is None or abs(value) < mpmath.mpf(10) ** -50 * abs(given(point)):
                continue  # Undefined, or too small a change to see at this precision.
            if abs(slope - value) > mpmath.mpf(10) ** -25 * abs(value):
                return False
            agreed += 1
        return agreed >= needed


def constant_ratio(expr, other):
    """The exact constant expr/other, or None when the ratio is not one simple constant."""
    import mpmath

    from solving import nsimplify

    with mpmath.workdps(_DIGITS):
        try:
            top, bottom = _evaluator(expr), _evaluator(other)
        except Exception:
            return None
        ratios = []
        for text in _POINTS:
            point = mpmath.mpf(text)
            a, b = top(point), bottom(point)
            if a is None or b is None or b == 0:
                continue
            ratios.append(a / b)
            if abs(ratios[-1] - ratios[0]) > mpmath.mpf(10) ** -30 * (1 + abs(ratios[0])):
                return None
        if len(ratios) < 3 or ratios[0] == 0:
            return None
        return _exact_number(ratios[0], nsimplify)


def _exact_number(value, nsimplify=None):
    """A rational or a rational multiple of a small square root equal to ``value``, or None."""
    import mpmath

    from solving import Integer, Rational, sqrt

    if abs(value) < mpmath.mpf(10) ** -35:
        return Integer(0)
    for inside in (1, 2, 3, 5, 6, 7):
        scaled = value / mpmath.sqrt(inside)
        found = _as_fraction(scaled)
        if found is not None:
            return Rational(*found) * sqrt(inside)
    return None


def _as_fraction(value, limit=10**9):
    import mpmath

    whole, terms, rest = 0, [], value
    for _ in range(24):
        whole = int(mpmath.floor(rest))
        terms.append(whole)
        rest -= whole
        if abs(rest) < mpmath.mpf(10) ** -28:
            break
        rest = 1 / rest
    top, bottom = 1, 0
    for term in reversed(terms):
        top, bottom = term * top + bottom, top
    if 0 < abs(bottom) < limit and abs(mpmath.mpf(top) / bottom - value) < mpmath.mpf(10) ** -30 * (
        1 + abs(value)
    ):
        return (top, bottom) if bottom > 0 else (-top, -bottom)
    return None


def positive_logarithms(form):
    """log(u) as log(-u) where u is negative at every sample point, so the form is real."""
    import mpmath

    from solving import Add, log

    x = _x()

    def turned(inside):
        if not isinstance(inside, Add) or not inside.has(x):
            return log(inside)
        value = _evaluator(inside)
        signs = {mpmath.sign(v) for v in (value(mpmath.mpf(t)) for t in _POINTS) if v is not None}
        return log(-inside) if signs == {-1} else log(inside)

    with mpmath.workdps(_DIGITS):
        return form.replace(log, turned)


# Perfect squares.


def square_root(expr):
    """g with g**2 == expr for a sum such as x^4034 + 2x^4035 + x^4036, or None."""
    from solving import Integer, Mul, Pow, factor, sqrt

    x = _x()
    if expr.is_number:
        return sqrt(expr) if expr.is_positive else None
    if expr.is_Add:
        shared = _common_power(expr)
        if shared:
            expr = Mul(x**shared, Mul(*[1]) * sum(_drop(term, shared) for term in expr.args))
        elif not _has_big_power(expr) and expr.count_ops() < 60:
            expr = factor(expr)
    root = Integer(1)
    for part in Mul.make_args(expr):
        base, power = part.as_base_exp()
        if part.is_number:
            if not part.is_positive:
                return None
            root *= sqrt(part)
        elif power.is_Integer and power % 2 == 0:
            root *= Pow(base, power / 2)
        elif isinstance(part, Pow) and part.base.is_number:
            root *= Pow(part.base, part.exp / 2)
        elif part.func.__name__ == "exp":
            root *= part.func(part.args[0] / 2)
        elif part.is_Add and part != expr:
            inner = square_root(part)
            if inner is None:
                return None
            root *= inner
        else:
            return None
    return root


def _common_power(total):
    """The largest n >= 1 with x**n dividing every term, or 0."""
    x = _x()
    powers = []
    for term in total.args:
        power = term.as_coeff_exponent(x)[1]
        if not power.is_Integer or power < 1:
            return 0
        powers.append(int(power))
    return min(powers)


def _drop(term, power):
    x = _x()
    coefficient, exponent = term.as_coeff_exponent(x)
    return coefficient * x ** (exponent - power)


def _has_big_power(expr):
    from solving import Pow

    return any(p.exp.is_Rational and abs(p.exp) > BIG_POWER for p in expr.atoms(Pow))


# Rules. Each yields candidates; none is trusted before the check.


def _inverse_function_forms(expr):
    """atan(g) for g'/(1 + g^2), and asinh, asin or acosh for a root of a sum of squares."""
    from solving import Pow, Rational, acosh, asin, asinh, atan

    x = _x()
    for part in expr.atoms(Pow):
        if not part.base.is_Add or not part.base.has(x):
            continue
        total = part.base
        if part.exp == -1:
            for one in [term for term in total.args if term.is_number and term.is_positive]:
                root = square_root(total - one)
                if root is not None:
                    yield atan(root / one ** Rational(1, 2))
        if part.exp == -Rational(1, 2) or part.exp == Rational(1, 2):
            for term in total.args:
                for first, rest, plus in (
                    (term, total - term, True),
                    (total - term, -term, False),
                    (term, term - total, False),
                ):
                    a, b = square_root(first), square_root(rest)
                    if a is None or b is None:
                        continue
                    if plus:
                        yield asinh(b / a)
                    else:
                        yield asin(b / a)
                        yield acosh(a / b)


def _by_known_derivative(expr):
    """A multiple of an inverse function whose derivative is the integrand."""
    for form in _inverse_function_forms(expr):
        ratio = constant_ratio(expr, form.diff(_x()))
        if ratio:
            yield ratio * form


def _split_roots(expr):
    """Roots of a polynomial written as a product of roots of its factors."""
    from solving import Mul, Pow, factor_list

    x = _x()

    def split(part):
        constant, factors = factor_list(part.base, x)
        if len(factors) == 1 and factors[0][1] == 1:
            return part
        pieces = [Pow(base, power * part.exp) for base, power in factors]
        return Mul(Pow(constant, part.exp), *pieces)

    return expr.replace(
        lambda part: (
            isinstance(part, Pow)
            and part.exp.is_Rational
            and part.exp.q > 1
            and part.base.is_Add
            and part.base.is_polynomial(x)
            and not _has_big_power(part.base)
        ),
        split,
    )


def _undetermined(expr):
    """M times a short sum, where M holds the roots, exponentials and huge powers of the integrand.

    exp(x/2)*cos(x)/(3cos(x) + 4sin(x))^(1/3) is the derivative of a multiple of
    exp(x/2)*(3cos(x) + 4sin(x))^(2/3). The coefficients come from a linear
    system at sample points.
    """
    from solving import Add, Integer, Mul, Pow, cos, sin

    x = _x()
    expr = _split_roots(expr)
    terms = Add.make_args(expr)
    shared = None
    for term in terms:
        found = {}
        for part in Mul.make_args(term):
            base, power = part.as_base_exp()
            if part.func.__name__ == "exp" and part.has(x):
                found[part] = Integer(1)
            elif power.is_Rational and base.has(x) and (power.q > 1 or abs(power) > BIG_POWER):
                found[base] = power
        shared = (
            found
            if shared is None
            else {base: min(power, found[base]) for base, power in shared.items() if base in found}
        )
    if not shared:
        return
    outside = Mul(*[Pow(base, power) for base, power in shared.items()])
    raised = Mul(
        *[base for base in shared if base.is_Add]
    )  # A root of a sum gains one power when it is integrated.
    waves = {part.args[0] for part in expr.atoms(sin, cos)}
    if len(waves) == 1:
        angle = waves.pop()
        kernels, top = (sin(angle), cos(angle)), 4
    elif not waves:
        kernels, top = (x,), 3
    else:
        return
    monomials = [
        Mul(*[k**p for k, p in zip(kernels, powers, strict=True)])
        for powers in product(range(top + 1), repeat=len(kernels))
        if sum(powers) <= top
    ]
    if len(kernels) == 2:
        # cos^2 = 1 - sin^2: keep one representative of each function.
        monomials = [m for m in monomials if m.as_powers_dict().get(kernels[1], 0) <= 1] + [
            kernels[0] * kernels[1] ** 3
        ]
    for factor in dict.fromkeys((raised, raised * x, Integer(1))):
        form = _solve_coefficients(expr, [outside * factor * m for m in monomials])
        if form is not None:
            yield form
        if len(kernels) == 1 and raised == 1:
            break


def _solve_coefficients(expr, basis):
    """Coefficients c with sum(c*b') = expr, from more points than unknowns; None if none fit."""
    import mpmath

    from solving import Add

    with mpmath.workdps(2 * _DIGITS):
        wanted = _evaluator(expr)
        functions = [_evaluator(item) for item in basis]
        rows, right = [], []
        for text in _sample_texts(len(basis) + 4):
            point = mpmath.mpf(text)
            value = wanted(point)
            if value is None or value == 0:
                continue
            row = [_derivative(function, point) for function in functions]
            if any(item is None for item in row):
                continue
            rows.append([item / value for item in row])
            right.append(mpmath.mpf(1))
            if len(rows) == len(basis) + 3:
                break
        if len(rows) < len(basis) + 1:
            return None
        solution = _least_unknowns(rows, right)
        if solution is None:
            return None
        exact = [_exact_number(value) for value in solution]
        if any(value is None for value in exact):
            return None
    return Add(*[c * b for c, b in zip(exact, basis, strict=True)])


def _sample_texts(count):
    points = list(_POINTS)
    points += [str(round(0.05 + 0.137 * k, 4)) for k in range(4 * count)]
    return points


def _least_unknowns(rows, right):
    """Gaussian elimination with zero for the free unknowns; None when the system has no solution."""
    import mpmath

    tiny = mpmath.mpf(10) ** -30
    matrix = [[*row, value] for row, value in zip(rows, right, strict=True)]
    width, pivots, line = len(rows[0]), [], 0
    for column in range(width):
        best = max(range(line, len(matrix)), key=lambda i: abs(matrix[i][column]), default=None)
        if best is None or abs(matrix[best][column]) < tiny:
            continue
        matrix[line], matrix[best] = matrix[best], matrix[line]
        lead = matrix[line][column]
        matrix[line] = [value / lead for value in matrix[line]]
        for i in range(len(matrix)):
            if i != line and matrix[i][column]:
                scale = matrix[i][column]
                matrix[i] = [a - scale * b for a, b in zip(matrix[i], matrix[line], strict=True)]
        pivots.append(column)
        line += 1
        if line == len(matrix):
            break
    if any(abs(matrix[i][-1]) > tiny for i in range(line, len(matrix))):
        return None
    solution = [mpmath.mpf(0)] * width
    for i, column in enumerate(pivots):
        solution[column] = matrix[i][-1]
    return solution


def _huge_powers(expr):
    """Powers in the thousands: u = a + b*x, u = a + b*e^x, or T = x^n."""
    from solving import Add, Dummy, Integer, Mul, Pow, cancel, exp, expand, log

    x = _x()
    big = [p for p in expr.atoms(Pow) if p.exp.is_Integer and abs(p.exp) > BIG_POWER]
    big = [p for p in big if p.base.has(x)]
    if not big:
        return
    for power in big:
        base = power.base
        for kernel in (x, exp(x)):
            slope = base.diff(kernel) if kernel == x else base.coeff(kernel)
            offset = base.subs(kernel, 0) if kernel == x else base - slope * kernel
            if not base.is_Add or slope == 0 or slope.has(x) or offset.has(x):
                continue
            u = Dummy("u", positive=True)
            rest = expr / power
            if kernel != x:
                rest = rest / kernel  # du = b*e^x dx
            rest = (
                rest.subs(kernel, (u - offset) / slope)
                if kernel == x
                else expand(rest.subs(exp(2 * x), exp(x) ** 2)).subs(exp(x), (u - offset) / slope)
            )
            if rest.has(x) or _has_big_power(rest) or not rest.is_polynomial(u):
                continue
            total = Integer(0)
            for term in Add.make_args(expand(rest)):
                coefficient, extra = term.as_coeff_exponent(u)
                n = power.exp + extra
                total += coefficient * (log(u) if n == -1 else u ** (n + 1) / (n + 1))
            yield (total / slope).subs(u, base)
    steps = {int(p.exp) for p in big if p.base == x}
    for n in sorted({abs(a - b) for a in steps for b in (*steps, 1, -1, 0, 2)}, reverse=True):
        if n <= BIG_POWER:
            continue
        t = Dummy("t", positive=True)

        def in_t(part, n=n, t=t):
            whole = (int(part.exp) + n // 2) // n
            return t**whole * x ** (int(part.exp) - whole * n)

        replaced = (expr * x).replace(
            lambda part: (
                isinstance(part, Pow)
                and part.base == x
                and part.exp.is_Integer
                and abs(part.exp) > BIG_POWER
            ),
            in_t,
        )
        inside = Mul(*[factor for factor in Mul.make_args(replaced)])
        if inside.has(x):
            if _has_big_power(inside):
                continue
            inside = cancel(inside)
        if inside.has(x):
            continue
        found = _rational_or_huge(inside / (n * t), t)
        if found is not None:
            yield found.subs(t, x**n)


def _rational_or_huge(expr, variable):
    from solving import Integral, integrate, log

    x = _x()
    if _has_big_power(expr):
        for form in _huge_powers(expr.subs(variable, x)):
            return form.subs(x, variable)
        return None
    found = integrate(expr, variable)
    if found.has(Integral):
        return None
    # log(x^n) is n*log(x), readable and defined wherever log(x) is.
    return found.replace(log, lambda inside: log(inside))


def _fast_waves(expr):
    """sin(1012x)cos(1013x) + ...: products to sums, then one short wave."""
    from solving import Integral, cancel, cot, expand_mul, integrate, tan
    from solving.functions.elementary.trigonometric import TrigonometricFunction
    from solving.simplify.fu import TR2, TR8

    x = _x()
    rates = [wave.args[0].diff(x) for wave in expr.atoms(TrigonometricFunction)]
    if not rates or not all(rate.is_Integer for rate in rates) or max(rates) <= BIG_POWER:
        return
    whole = cancel(TR2(expr)) if expr.has(tan, cot) else expr
    top, bottom = whole.as_numer_denom()
    reduced = TR8(expand_mul(top)) / TR8(expand_mul(bottom))
    rates = [abs(int(w.args[0].diff(x))) for w in reduced.atoms(TrigonometricFunction)]
    if not rates:
        yield reduced * x
        return
    shared = math.gcd(*rates)
    if shared > 1 and max(rates) // shared <= 12:
        scaled = reduced.subs(x, x / shared)
        found = integrate(scaled, x)
        if not found.has(Integral):
            yield found.subs(x, shared * x) / shared


def _hidden_square_root(expr):
    """sqrt(1 + tan(x)^2) is |sec(x)|: integrate for a positive sec(x), then restore the sign."""
    from solving import Integral, Pow, integrate, sign, trigsimp
    from solving.simplify.fu import TR2

    x = _x()
    roots = [
        part
        for part in expr.atoms(Pow)
        if part.exp.is_Rational and part.exp.q == 2 and _has_wave(part)
    ]
    if len(roots) != 1 or roots[0].base.count_ops() > 25:
        return
    root = roots[0]
    inside = square_root(TR2(trigsimp(root.base)))
    if inside is None:
        return
    plain = expr.xreplace({root: inside ** (2 * root.exp)})
    found = integrate(trigsimp(plain), x)
    if not found.has(Integral):
        yield found * sign(inside) if (2 * root.exp) % 2 else found


def _has_wave(part):
    from solving.functions.elementary.trigonometric import TrigonometricFunction

    return part.base.has(TrigonometricFunction)


def binomial_antiderivative(m, a, b, k, r, variable, root=None):
    """Of t^m*(a + b*t^k)^r by Chebyshev's two substitutions, or None when neither applies."""
    from solving import Dummy, Integral, Rational, integrate

    n = r.q
    u = Dummy("u", positive=True)
    root = (a + b * variable**k) ** Rational(1, n) if root is None else root
    first, second = Rational(m + 1, k), Rational(m + 1, k) + r
    if first.is_Integer:
        # u^n = a + b*t^k
        inside = u ** (r.p + n - 1) * ((u**n - a) / b) ** (first - 1) * Rational(n, 1) / (k * b)
        back = root
    elif second.is_Integer:
        # u^n = a*t^(-k) + b
        inside = -Rational(n, 1) / (k * a) * u ** (r.p + n - 1) * (a / (u**n - b)) ** (second + 1)
        back = root / variable ** Rational(k, n)
    else:
        return None
    found = integrate(inside, u)
    if found.has(Integral):
        return None
    return found.subs(u, back)


def _binomials(expr):
    """x^m*(a + b*x^k)^r with a fractional r."""
    from solving import Mul, Pow

    x = _x()
    roots = [p for p in expr.atoms(Pow) if p.exp.is_Rational and p.exp.q > 2 and p.base.has(x)]
    if len(roots) != 1 or not roots[0].base.is_Add or len(roots[0].base.args) != 2:
        return
    root = roots[0]
    constant = root.base.subs(x, 0)
    slope, k = (root.base - constant).as_coeff_exponent(x)
    coefficient, m = Mul(expr / root).as_coeff_exponent(x)
    if constant == 0 or slope.has(x) or coefficient.has(x) or constant.has(x):
        return
    if not (k.is_Integer and k > 0 and m.is_Integer):
        return
    found = binomial_antiderivative(int(m), constant, slope, int(k), root.exp, x)
    if found is not None:
        yield coefficient * found


def _fractional_linear(expr):
    """t = (x - a)/(x - b), when it turns the root of a polynomial into the root of a binomial.

    With t = (x - 1)/(x + 1), x^3 + x becomes 2(1 - t^4)/(1 - t)^4, so
    1/((x - 1)(x^3 + x)^(1/4)) turns into 1/(t*(2(1 - t^4))^(1/4)).
    """
    from solving import Poly, Pow, Symbol, cancel, gcd_list, roots

    x = _x()
    found = [p for p in expr.atoms(Pow) if p.exp.is_Rational and p.exp.q > 1 and p.base.has(x)]
    if len(found) != 1 or not found[0].base.is_polynomial(x):
        return
    root = found[0]
    radicand, n = Poly(root.base, x), root.exp.q
    rest = cancel(expr / root)
    if not 2 < radicand.degree() <= 8 or not rest.is_rational_function(x) or _has_big_power(expr):
        return
    denominator = rest.as_numer_denom()[1]
    if not denominator.has(x):
        return
    degree = n * -(-radicand.degree() // n)  # The power of (1 - t) that leaves the root.
    t, b = Symbol("t", real=True), Symbol("b", real=True)
    for a in roots(Poly(denominator, x)):
        if not a.is_rational:
            continue
        # x = (a - b*t)/(1 - t)
        inner = Poly(
            sum(
                c * (a - b * t) ** power * (1 - t) ** (degree - power)
                for (power,), c in radicand.terms()
            ),
            t,
        )
        middle = [inner.coeff_monomial(t**i) for i in range(1, degree)]
        for k in range(2, degree + 1):
            if degree % k and k != degree:
                continue
            must_vanish = [c for i, c in enumerate(middle, 1) if i != k and c != 0]
            shared = gcd_list(must_vanish) if must_vanish else None
            if shared is None or not shared.has(b):
                continue
            for value in roots(Poly(shared, b)):
                if not value.is_rational or value == a:
                    continue
                yield from _after_change(expr, root, rest, inner.as_expr(), a, value, t, b)


def _after_change(expr, root, rest, inner, a, value, t, b):
    from solving import Rational, cancel, expand

    x = _x()
    n = root.exp.q
    change = (a - value * t) / (1 - t)
    binomial = expand(inner.subs(b, value))
    if len(binomial.as_ordered_terms()) != 2:
        return
    constant = binomial.subs(t, 0)
    slope, k = (binomial - constant).as_coeff_exponent(t)
    power = n * -(-root.base.as_poly(x).degree() // n)
    outside = cancel(rest.subs(x, change) * change.diff(t) * (1 - t) ** (-power * root.exp))
    coefficient, m = outside.as_coeff_exponent(t)
    if coefficient.has(t) or not m.is_Integer or not k.is_Integer:
        return
    # The root of the binomial, written with the original root again.
    old = root.base ** Rational(1, n) * ((a - value) / (x - value)) ** (power // n)
    found = binomial_antiderivative(int(m), constant, slope, int(k), root.exp, t, old)
    if found is not None:
        yield coefficient * found.subs(t, (x - a) / (x - value))


RULES = (
    _huge_powers,
    _fast_waves,
    _by_known_derivative,
    _binomials,
    _undetermined,
    _hidden_square_root,
    _fractional_linear,
)


def find_antiderivative(expr):
    """The first candidate whose derivative is ``expr``, or None."""
    found = search(expr)
    return None if found is None else found[0]


@lru_cache(maxsize=64)
def search(expr):
    """(antiderivative, name of the rule), or None."""
    from solving import Integral, nan, zoo

    started = time.monotonic()
    for rule in RULES:
        if time.monotonic() - started > SECONDS:
            return None
        with contextlib.suppress(Exception):
            for form in rule(expr):
                if form is None or form.has(Integral, nan, zoo):
                    continue
                if differentiates_back(form, expr):
                    return positive_logarithms(form), rule.__name__
    return None


def needs_rules_first(expr) -> bool:
    """Powers or rates in the thousands, which the engines expand for a minute or more."""
    from solving.functions.elementary.trigonometric import TrigonometricFunction

    x = _x()
    if _has_big_power(expr):
        return True
    rates = [wave.args[0].diff(x) for wave in expr.atoms(TrigonometricFunction)]
    return any(rate.is_Integer and abs(rate) > BIG_POWER for rate in rates)


__all__ = ["differentiates_back", "find_antiderivative", "needs_rules_first", "search"]
