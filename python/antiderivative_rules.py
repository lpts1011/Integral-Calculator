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

SECONDS = 3.0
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


def _narrow(*exprs) -> list[str]:
    """Points at narrow peaks, which the usual points miss (landmarks)."""
    from landmarks import probes

    return [repr(point) for point in probes(*exprs)]


def differentiates_back(form, expr, needed=4) -> bool:
    """Whether the derivative of ``form`` is ``expr``, compared relative to its size."""
    import mpmath

    with mpmath.workdps(2 * _DIGITS):
        try:
            wanted, given = _evaluator(expr), _evaluator(form, real=False)
        except Exception:
            return False
        agreed = 0
        for text in (*_narrow(expr), *_POINTS):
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
        for text in (*_narrow(expr, other), *_POINTS):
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
        if not mpmath.isfinite(rest) or abs(rest) > mpmath.mpf(10) ** 60:
            return None  # exp(10^9) as a whole number would fill the memory.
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


def without_jumps(form, expr):
    """atan(u) as -atan(1/u) where u has a pole at a point at which the integrand is finite.

    atan(sqrt(1 - x^2)/x) differentiates back but jumps by pi at 0, so its
    difference between two limits would be wrong. Poles of tan(x) stay: there
    neither shape is continuous.
    """
    import mpmath

    from solving import atan

    x = _x()
    turned = {}
    with mpmath.workdps(_DIGITS):
        wanted = _evaluator(expr)
        for part in form.atoms(atan):
            bottom = part.args[0].together().as_numer_denom()[1]
            if _has_wave(bottom) or not bottom.has(x):
                continue
            function = _evaluator(part)
            for place in _real_zeros(bottom):
                gap = mpmath.mpf(10) ** -8
                around = [function(place + side * gap) for side in (-1, 1)]
                finite = [wanted(place + side * gap) for side in (-1, 1)]
                if None in around or None in finite or max(map(abs, finite)) > 10**4:
                    continue
                if abs(around[1] - around[0]) > 1:
                    turned[part] = -atan(1 / part.args[0])
                    break
    return form.xreplace(turned) if turned else form


def _real_zeros(bottom):
    from solving import Mul

    x = _x()
    found = []
    for part in Mul.make_args(bottom):
        base = part.as_base_exp()[0]
        poly = base.as_poly(x) if base.is_polynomial(x) else None
        if poly is not None and 0 < poly.degree() <= 6:
            found += [float(root) for root in poly.nroots() if abs(complex(root).imag) < 1e-12]
    return found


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


def _even_exponentials(expr):
    """exp(-a*(x - c)^(2m)) by the incomplete gamma function, with the sign of x - c: without
    it the slope is wrong on one side of c. A polynomial may stand beside it."""
    from solving import Add, Integer, Rational, exp, lowergamma, sign

    x = _x()
    form, found = Integer(0), False
    for term in Add.make_args(expr):
        factor, rest = term.as_independent(x, as_Add=False)
        if not isinstance(rest, exp):
            if not term.is_polynomial(x):
                return
            form += term.as_poly(x).integrate(x).as_expr() if term.has(x) else term * x
            continue
        exponent = rest.args[0].as_poly(x)
        if exponent is None or exponent.degree() < 4 or exponent.degree() % 2:
            return
        order, lead = exponent.degree(), exponent.LC()
        centre = -exponent.coeff_monomial(x ** (order - 1)) / (order * lead)
        constant = exponent.eval(centre)
        moved = lead * (x - centre) ** order
        if not lead.is_negative or (exponent.as_expr() - moved - constant).expand() != 0:
            return
        share = Rational(1, order)
        area = lowergamma(share, -moved) / (order * (-lead) ** share)
        form += factor * exp(constant) * sign(x - centre) * area
        found = True
    if found:
        yield form


def _inner_exponentials(expr):
    """sin(exp(g))*g' is the derivative of Si(exp(g)), and with a cosine that of Ci(exp(g))."""
    from solving import Ci, Si, cos, exp, sin

    x = _x()
    for wave in expr.atoms(sin, cos):
        inside = wave.args[0]
        scale, power = inside.as_independent(x, as_Add=False)
        if not isinstance(power, exp) or not scale.is_positive:
            continue
        ratio = constant_ratio(expr, wave * power.args[0].diff(x))
        if ratio:
            yield ratio * (Si if isinstance(wave, sin) else Ci)(inside)


def _split_roots(expr):
    """Roots of a polynomial written as a product of roots of its factors."""
    from solving import Mul, Pow, factor_list

    x = _x()

    def split(part):
        constant, factors = factor_list(part.base, x)
        if len(factors) == 1 and factors[0][1] == 1:
            return part
        if constant.is_negative and factors[-1][1] % 2:
            # x - x^2 is x*(1 - x), not -x*(x - 1): both factors stay positive.
            constant, factors[-1] = -constant, (-factors[-1][0], factors[-1][1])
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
    if len(waves) == 2 and all(angle.diff(x).is_Integer for angle in waves):
        # sin(101x)*sin(x)^99 comes from sin(100x)*sin(x)^100.
        slow, fast = sorted(waves, key=lambda angle: abs(angle.diff(x)))
        pairs = [f(slow) * g(fast) for f in (sin, cos) for g in (sin, cos)]
        form = _solve_coefficients(expr, [outside * sin(slow) * pair for pair in pairs])
        form = form or _solve_coefficients(expr, [outside * cos(slow) * pair for pair in pairs])
        if form is not None:
            yield form
        return
    if len(waves) == 1:
        angle = waves.pop()
        kernels, top = (sin(angle), cos(angle)), 4
    elif not waves:
        halves = [p.exp.q for p in expr.atoms(Pow) if p.base == x and p.exp.is_Rational]
        kernels, top = (x ** (Integer(1) / math.lcm(*map(int, halves))),), 3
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

    x = _x()
    with mpmath.workdps(3 * _DIGITS):
        wanted = _evaluator(expr)
        functions = [_evaluator(item.diff(x)) for item in basis]
        rows, right = [], []
        for text in _sample_texts(len(basis) + 4):
            point = mpmath.mpf(text)
            value = wanted(point)
            if value is None or value == 0:
                continue
            row = [function(point) for function in functions]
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
    points += [str(round(0.0117 + 0.0173 * k, 4)) for k in range(56)]  # For |x| < 1 only.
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
    if steps and (n := math.gcd(*steps)) > BIG_POWER:
        # (x^2024 - 1)/(x^506 - 1) is a polynomial in x^506.
        t = Dummy("t", positive=True)
        whole = expr.replace(
            lambda p: isinstance(p, Pow) and p.base == x and p.exp in steps,
            lambda p: t ** (p.exp / n),
        )
        whole = cancel(whole)
        if whole.is_polynomial(t, x) and whole.count_ops() < 200:
            total = Integer(0)
            for term in Add.make_args(expand(whole)):
                coefficient, k = term.as_coeff_exponent(t)
                coefficient, m = coefficient.as_coeff_exponent(x)
                total += coefficient * x ** (n * k + m + 1) / (n * k + m + 1)
            yield total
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
    from solving import log

    x = _x()
    if _has_big_power(expr):
        for form in _huge_powers(expr.subs(variable, x)):
            return form.subs(x, variable)
        return None
    found = quick_integral(expr, variable)
    if found is None:
        return None
    # log(x^n) is n*log(x), readable and defined wherever log(x) is.
    return found.replace(log, lambda inside: log(inside))


def _fast_waves(expr):
    """sin(1012x)cos(1013x) + ...: products to sums, then one short wave."""
    from solving import cancel, cot, expand_mul, tan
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
        found = quick_integral(scaled, x)
        if found is not None:
            yield found.subs(x, shared * x) / shared


def _hidden_square_root(expr):
    """sqrt(1 + tan(x)^2) is |sec(x)|: integrate for a positive sec(x), then restore the sign."""
    from solving import Integer, Mul, Pow, cosh, factor, sign, trigsimp
    from solving.simplify.fu import TR1, TR2

    x = _x()
    roots = [
        part
        for part in expr.atoms(Pow)
        if part.exp.is_Rational and part.exp.q == 2 and (_has_wave(part) or part.has(cosh))
    ]
    if len(roots) != 1 or roots[0].base.count_ops() > 25:
        return
    root = roots[0]
    half = _half_angles(root.base)
    if half != root.base:
        inside = square_root(half)
        if inside is not None:
            found = _short_integral(expr.xreplace({root: inside ** (2 * root.exp)}))
            if found is not None:
                yield found * sign(inside)
                yield found
        return
    top, bottom = TR2(TR1(root.base)).together().as_numer_denom()
    base = trigsimp(top) / trigsimp(bottom)
    inside = square_root(TR2(trigsimp(root.base)))
    if inside is None:
        # csc(x) - sin(x) is cos(x)^2/sin(x): take out the part that is a square.
        inside = rest = Integer(1)
        for part in Mul.make_args(factor(base)):
            own = square_root(part)
            inside, rest = (inside * own, rest) if own is not None else (inside, rest * part)
        if not inside.has(x):
            return
        plain = expr.xreplace({root: inside ** (2 * root.exp) * rest**root.exp})
        found = _one_inner(plain)
        if found is not None:
            yield found * sign(inside)
        return
    plain = expr.xreplace({root: inside ** (2 * root.exp)})
    found = quick_integral(trigsimp(plain), x)
    if found is not None:
        yield found * sign(inside) if (2 * root.exp) % 2 else found


def _half_angles(total):
    """1 + cosh(u) as 2cosh(u/2)^2, 1 + sin(u) as (sin(u/2) + cos(u/2))^2, and the like."""
    from solving import cos, cosh, sin, sinh

    if not total.is_Add or len(total.args) != 2:
        return total
    number, wave = sorted(total.args, key=lambda part: not part.is_number)
    c, function = wave.as_coeff_Mul()
    if not number.is_number or abs(c) != abs(number) or not isinstance(function, (sin, cos, cosh)):
        return total
    half = function.args[0] / 2
    if isinstance(function, sin):
        return number * (sin(half) + c / number * cos(half)) ** 2
    if isinstance(function, cosh):
        return 2 * number * cosh(half) ** 2 if c == number else 2 * c * sinh(half) ** 2
    return 2 * number * (cos(half) if c == number else sin(half)) ** 2


def _has_wave(part):
    from solving.functions.elementary.trigonometric import TrigonometricFunction

    return part.has(TrigonometricFunction)


def binomial_antiderivative(m, a, b, k, r, variable, root=None):
    """Of t^m*(a + b*t^k)^r by Chebyshev's two substitutions, or None when neither applies."""
    from solving import Dummy, Rational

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
    found = quick_integral(inside, u)
    return None if found is None else found.subs(u, back)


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


def _split_terms(expr):
    """The integrand as terms whose antiderivatives can be found one at a time."""
    from solving import Add, expand_mul

    terms = Add.make_args(expr)
    return terms if len(terms) > 1 else Add.make_args(expand_mul(expr))


def _inner_candidates(expr):
    """Functions g worth trying as a substitution: arguments, functions, powers and quotients."""
    from solving import Function, Pow, Rational, cos, exp, log, sin, tan
    from solving.functions.elementary.trigonometric import TrigonometricFunction

    x = _x()
    found = {x**2: None, log(x): None, exp(x): None} if expr.has(log, exp) else {x**2: None}
    waves = {part.args[0] for part in expr.atoms(TrigonometricFunction)}
    for angle in sorted(waves, key=str)[:3]:
        if angle.has(x):
            found |= dict.fromkeys((sin(angle), cos(angle), tan(angle)))
            found |= dict.fromkeys((sin(angle) + cos(angle), sin(angle) - cos(angle)))
    for part in sorted(expr.atoms(Function), key=str):
        if part.has(x):
            found[part] = None
            if part.args[0] != x:
                found[part.args[0]] = None
    for part in sorted(expr.atoms(Pow), key=str):
        if not part.has(x):
            continue
        if part.exp.is_Rational and part.exp.q > 1:
            root = Pow(part.base, Rational(1, part.exp.q))
            found[root] = None
            if part.exp.q == 2:
                found |= dict.fromkeys((root / x, root / (x + 1), root / (x - 1)))
        if part.exp.is_Rational and part.base == x:
            found |= {x ** Rational(k, part.exp.q): None for k in range(1, 3 * part.exp.q)}
        elif part.base.is_Add:
            found[part.base] = None
    return [g for g in found if g.has(x) and g != x][:60]


def _through_inner(expr):
    """Each term as g'*g^k, g'/(A + B*g^2) or g'/sqrt(A + B*g^2) for some g in the formula."""
    from solving import Add

    whole = _one_inner(expr)
    if whole is not None:
        yield whole
        return
    terms = _split_terms(expr)
    if 1 < len(terms) <= 8:
        parts = [_one_inner(term) for term in terms]
        if all(part is not None for part in parts):
            yield Add(*parts)


@lru_cache(maxsize=256)
def _one_inner(expr):
    import mpmath

    from solving import asin, asinh, atan, atanh, log, sqrt

    x = _x()
    if not expr.has(x):
        return expr * x
    with mpmath.workdps(2 * _DIGITS):
        wanted = _evaluator(expr)
        points = [mpmath.mpf(t) for t in _POINTS]
        values = [(point, wanted(point)) for point in points]
        values = [(point, value) for point, value in values if value]
        if len(values) < 5:
            return None
        for g in _inner_candidates(expr):
            function = _evaluator(g)
            rows = []
            for point, value in values:
                inside, slope = function(point), _derivative(function, point)
                if inside and slope:
                    rows.append((inside, slope / value))
            if len(rows) < 5:
                continue
            # f = c*g'*g^k
            (g1, r1), (g2, r2) = rows[0], rows[1]
            if g1 / g2 > 0 and g1 != g2 and r1 / r2 > 0:
                k = _exact_number(-mpmath.log(r1 / r2) / mpmath.log(g1 / g2))
                if k is not None and k.is_Rational:
                    form = g ** (k + 1) / (k + 1) if k != -1 else log(g)
                    c = constant_ratio(expr, form.diff(x))
                    if c:
                        return c * form
            # f = g'/(A + B*g^2), then f^2 = g'^2/(A + B*g^2)
            for power in (1, 2):
                fit = _line([(inside**2, ratio**power) for inside, ratio in rows])
                if fit is None:
                    continue
                a, b = (_exact_number(value) for value in fit)
                if a is None or b is None or a == 0 or b == 0:
                    continue
                if power == 1:
                    form = (
                        atan(g * sqrt(b / a)) / (a * sqrt(b / a))
                        if a * b > 0
                        else atanh(g * sqrt(-b / a)) / (a * sqrt(-b / a))
                    )
                elif a > 0:
                    form = (
                        asinh(g * sqrt(b / a)) / sqrt(b)
                        if b > 0
                        else asin(g * sqrt(-b / a)) / sqrt(-b)
                    )
                else:
                    form = log(g * sqrt(b) + sqrt(a + b * g**2)) / sqrt(b)
                for signed in (form, -form):
                    if differentiates_back(signed, expr):
                        return signed
    return None


def _line(points):
    """(A, B) with y = A + B*t through all the points, or None."""
    import mpmath

    (t1, y1), (t2, y2) = points[0], points[1]
    if t1 == t2:
        return None
    b = (y2 - y1) / (t2 - t1)
    a = y1 - b * t1
    tiny = mpmath.mpf(10) ** -30
    if any(abs(a + b * t - y) > tiny * (1 + abs(y)) for t, y in points):
        return None
    return a, b


def _products(expr):
    """A sum of products of the functions in the integrand, as the product rule leaves them.

    (2x*exp(x^2) + 1)cos(x) - (exp(x^2) + x)sin(x) comes from (x + exp(x^2))cos(x).
    """
    from solving import Function, Integer, Pow, cos, cosh, exp, log, sec, sin, sinh, sqrt, tan

    x = _x()
    kernels = {}
    for part in sorted(expr.atoms(Function), key=str):
        if not part.has(x):
            continue
        kernels[part] = None
        inside = part.args[0]
        if isinstance(part, (sin, cos)):
            kernels |= dict.fromkeys((sin(inside), cos(inside)))
        elif isinstance(part, (sinh, cosh)):
            kernels |= dict.fromkeys((sinh(inside), cosh(inside)))
        elif _is_inverse(part):
            kernels |= dict.fromkeys((sqrt(1 - inside**2), sqrt(1 + inside**2)))
            kernels[sqrt(inside**2 - 1)] = None
        elif isinstance(part, (tan, sec)):
            kernels |= dict.fromkeys((tan(inside), 1 / cos(inside), log(cos(inside) ** 2)))
    for part in sorted(expr.atoms(Pow), key=str):
        if part.has(x) and (part.exp.has(x) or (part.exp.is_Rational and part.exp.q > 1)):
            kernels[part] = None
    outside = Integer(1)
    for part in expr.atoms(exp):
        if all(term.has(part) and not (term / part).has(part) for term in _split_terms(expr)):
            outside *= part
            kernels.pop(part, None)
    names = _defined_with(expr, list(kernels))
    if not 1 <= len(names) <= 7:
        return
    basis = {x: None, x**2: None}
    basis |= {k * p: None for k in names for p in (1, x, x**2, 1 / x)}
    basis |= {
        a * b * p: None
        for i, a in enumerate(names)
        for b in names[i:]
        for p in ((1, x) if len(names) < 6 else (1,))
    }
    for part in names:
        if _is_inverse(part) or isinstance(part, log):
            inside = part.args[0]
            basis |= dict.fromkeys((log(1 + inside**2), log(x), log(1 + x**2)))
    # A short list first: in a long one nearly equal columns cost all the digits.
    short = [k * p for k in names for p in (1, x)]
    short += [a * b for i, a in enumerate(names) for b in names[i + 1 :]]
    for items in (short, list(basis)[:90]):
        form = _solve_coefficients(expr, [outside * item for item in items])
        if form is not None:
            yield form
            return


def _defined_with(expr, items):
    """Those of ``items`` that are real wherever the integrand is."""
    import mpmath

    with mpmath.workdps(_DIGITS):
        wanted = _evaluator(expr)
        points = [mpmath.mpf(text) for text in _sample_texts(4)]
        points = [point for point in points if wanted(point) is not None][:14]
        return [
            item
            for item in items
            if all(value(point) is not None for value in (_evaluator(item),) for point in points)
        ]


def _is_inverse(part):
    from solving import acos, acosh, asin, asinh, atan, atanh

    return isinstance(part, (asin, acos, atan, asinh, acosh, atanh))


def _by_parts(expr):
    """x*f - integral of x*f' for an inverse function or a logarithm standing alone."""
    from solving import I, Mul, atan, im, log, polylog, simplify

    x = _x()
    if expr.is_Pow and expr.exp == 2 and expr.base.func == atan:
        # With t = atan(u), the remainder is -2 integral log(cos(t)) dt.
        # Cl2(pi - 2t) = Im Li2(-exp(-2it)) on -pi/2 < t < pi/2.
        angle = expr.base
        u = angle.args[0]
        slope = u.diff(x)
        if slope.is_number and slope.is_nonzero and slope.is_real:
            phase = -(1 - I * u) / (1 + I * u)
            yield (u * expr + angle * log(4 / (1 + u**2)) - im(polylog(2, phase))) / slope
        return
    for part in Mul.make_args(expr):
        if not (_is_inverse(part) or isinstance(part, log)):
            continue
        rest = quick_integral(expr / part, x) or _one_inner(expr / part)
        if rest is None:
            continue
        left = simplify(rest * part.diff(x))
        for rule in (_through_inner, _undetermined, _rational_in, _quadratic_roots):
            for inner in rule(left):
                yield rest * part - inner
        inner = _short_integral(left)
        if inner is not None:
            yield rest * part - inner


def _quadratic_roots(expr):
    """P(x)*sqrt(Q) or P(x)/sqrt(Q) with Q quadratic, also in u = x^2 and with a squared factor.

    sqrt(x^4 - 4x + 3) is |x - 1|*sqrt(x^2 + 2x + 3). The antiderivative is a
    polynomial (or a sum with 1/x) times the root, plus one logarithm or arcsine.
    """
    from solving import Integer, Pow, Rational, cancel, factor_list, sign, sqrt

    x = _x()
    half = Rational(1, 2)
    roots = [p for p in expr.atoms(Pow) if p.exp in (half, -half) and p.base.is_polynomial(x)]
    if len(roots) != 1 or not roots[0].base.has(x):
        return
    root = roots[0]
    constant, factors = factor_list(root.base, x)
    outside, left = Integer(1), constant
    for base, power in factors:
        outside *= base ** (power // 2)
        left *= base ** (power % 2)
    plain = expr / root * (outside * sqrt(left)) ** (2 * root.exp)
    signed = sign(outside) if outside.has(x) and not outside.subs(x, 0).is_nonnegative else 1
    if outside.has(x) and outside.is_positive:
        signed = 1
    shapes = [(plain, x)]
    odd = cancel(plain / sqrt(left) / x)
    if left.as_poly(x).degree() == 4 and left.subs(x, -x).expand() == left.expand():
        u = Pow(x, 2)
        shapes.append(((odd * sqrt(left)).subs(x, sqrt(x)) / 2, u))
    for shape, back in shapes:
        quadratic = left if back == x else left.subs(x, sqrt(x)).expand()
        poly = quadratic.as_poly(x)
        if poly is None or poly.degree() != 2:
            continue
        a, b, c = poly.all_coeffs()
        surd = sqrt(quadratic)
        basis = [surd * x**k for k in range(-2, 5)]
        basis += _quadratic_logarithms(a, b, c, surd)
        form = _solve_coefficients(shape, basis)
        if form is not None:
            yield form.subs(x, back) * signed


def _euler(expr):
    """A rational function of x and sqrt(Q) with Q quadratic: Euler's substitutions.

    t = sqrt(Q) + sqrt(a)*x, or t = (sqrt(Q) - sqrt(c))/x, leaves a rational function of t.
    """
    from solving import Dummy, Pow, cancel, sqrt, together

    x = _x()
    roots = {p.base for p in expr.atoms(Pow) if p.exp.is_Rational and p.exp.q > 1 and p.has(x)}
    if len(roots) != 1 or any(p.exp.q > 2 for p in expr.atoms(Pow) if p.exp.is_Rational):
        return
    inside = roots.pop()
    poly = inside.as_poly(x) if inside.is_polynomial(x) else None
    if poly is None or poly.degree() != 2 or expr.count_ops() > 60:
        return
    a, b, c = poly.all_coeffs()
    surd, s, t = sqrt(inside), Dummy("s"), Dummy("t")
    plain = expr.replace(
        lambda p: isinstance(p, Pow) and p.base == inside and p.exp.is_Rational,
        lambda p: s ** (2 * p.exp),
    )
    if not plain.is_rational_function(x, s):
        return
    changes = []
    if a.is_positive and (p := sqrt(a)).is_Rational:
        place = (t**2 - c) / (2 * p * t + b)
        changes.append((place, t - p * place, surd + p * x))
    if c.is_positive and (p := sqrt(c)).is_Rational:
        place = (2 * p * t - b) / (a - t**2)
        changes.append((place, place * t + p, (surd - p) / x))
    for place, root, back in changes:
        inner = cancel(together(plain.subs({s: root, x: place}) * place.diff(t)))
        found = quick_integral(inner, t)
        if found is not None and found.count_ops() < 150:
            yield found.subs(t, back)


def _quartic_unit(expr):
    """c*log(p + q*sqrt(R)) for S/sqrt(R), with R a quartic and p^2 - R*q^2 constant (Abel).

    p/q comes from the continued fraction of sqrt(R), which almost never ends this way:
    x/sqrt(x^4 + 10x^2 - 96x - 71) is the known example.
    """
    from solving import Integer, Poly, Pow, Rational, lcm, log, sqrt

    x = _x()
    roots = [p for p in expr.atoms(Pow) if p.exp.is_Rational and p.exp.q > 1 and p.has(x)]
    if len(roots) != 1 or roots[0].exp != -Rational(1, 2) or not roots[0].base.is_polynomial(x):
        return
    inside = Poly(roots[0].base, x)
    top = (expr / roots[0]).cancel()
    if inside.degree() != 4 or not top.is_polynomial(x) or Poly(top, x).degree() > 1:
        return
    a4, a3, a2, _a1, _a0 = inside.all_coeffs()
    lead = sqrt(a4)
    if not lead.is_Rational or not all(c.is_Rational for c in inside.all_coeffs()):
        return
    middle = a3 / (2 * lead)
    whole = Poly([lead, middle, (a2 - middle**2) / (2 * lead)], x)
    one, zero = Poly(1, x), Poly(0, x)
    shift, below = zero, one
    p_before, p, q_before, q = zero, one, one, zero
    for _ in range(12):
        step = (whole + shift).div(below)[0]
        p_before, p = p, step * p + p_before
        q_before, q = q, step * q + q_before
        shift = step * below - shift
        below = (inside - shift * shift).div(below)[0]
        if below.is_zero or max(abs(c.p) for c in p.all_coeffs()) > Integer(10) ** 60:
            return
        if below.degree() == 0:
            scale = lcm([c.q for part in (p, q) for c in part.all_coeffs()])
            unit = scale * p.as_expr() + scale * q.as_expr() * sqrt(inside.as_expr())
            form = log(unit.expand())
            ratio = constant_ratio(expr, form.diff(x))
            if ratio:
                yield ratio * form
            return


def _denested(expr):
    """sqrt(a + sqrt(r)) as sqrt((a + c)/2) + sqrt((a - c)/2), where a^2 - r is the square c^2."""
    from solving import Add, Pow, Rational, expand, sqrt

    x = _x()
    half = Rational(1, 2)
    for outer in expr.atoms(Pow):
        if outer.exp != half or not outer.base.is_Add:
            continue
        inner = [
            term
            for term in outer.base.args
            if any(p.exp == half and p.has(x) for p in term.atoms(Pow))
        ]
        if len(inner) != 1:
            continue
        a, surd = outer.base - inner[0], inner[0]
        c = square_root(expand(a**2 - surd**2))
        if c is None:
            continue
        for sign in (1, -1):
            parts = [sqrt(expand((a + c) / 2)), sign * sqrt(expand((a - c) / 2))]
            forms = []
            for part in parts:
                term = expr.xreplace({outer: part})
                found = next(
                    (f for rule in (_through_inner, _quadratic_roots) for f in rule(term)), None
                )
                if found is None:
                    break
                forms.append(found)
            else:
                yield Add(*forms)


def _quadratic_logarithms(a, b, c, surd):
    from solving import asin, atan, log, sqrt

    x = _x()
    found = []
    if a.is_positive:
        found.append(log(2 * a * x + b + 2 * sqrt(a) * surd) / sqrt(a))
    elif (b**2 - 4 * a * c).is_positive:
        found.append(asin((2 * a * x + b) / sqrt(b**2 - 4 * a * c)) / sqrt(-a))
    if c.is_positive:
        found.append(log((2 * c + b * x + 2 * sqrt(c) * surd) / x) / sqrt(c))
    elif c.is_negative:
        found.append(atan((2 * c + b * x) / (2 * sqrt(-c) * surd)) / sqrt(-c))
    return found


def _nested_roots(expr):
    """tan(x)*sqrt(2 + sqrt(4 + cos(x))): u = cos(x), then the outermost root as the variable."""
    from solving import Dummy, Pow, cancel, cos, exp, log, sin, solve, tan

    x = _x()
    roots = [p for p in expr.atoms(Pow) if p.exp.is_Rational and p.exp.q > 1 and p.has(x)]
    nested = [p for p in roots if any(q != p and p.has(q) for q in roots)]
    if not nested:
        return
    outer = max(nested, key=lambda p: p.count_ops())
    top = Pow(outer.base, 1 / _whole(outer.exp.q))
    w, u = Dummy("w", positive=True), Dummy("u", positive=True)
    for g in (x, cos(x), sin(x), exp(x), log(x)):
        if g != x and not expr.has(g):
            continue
        inside = expr.subs(tan(x), sin(x) / cos(x)) / g.diff(x)
        inside = cancel(inside).subs(g, u) if g != x else inside.subs(x, u)
        if inside.has(x):
            continue
        for place in solve(top.subs(g, u) - w, u):
            changed = inside.subs(top.subs(g, u), w).subs(u, place) * place.diff(w)
            changed = cancel(changed)
            if not changed.is_rational_function(w):
                continue
            found = quick_integral(changed, w)
            if found is not None:
                yield found.subs(w, top)


def _elementary(found):
    from solving import Integral, Piecewise

    return not found.has(Integral, Piecewise)


def quick_integral(expr, variable):
    """SymPy's antiderivative where it is known to be quick, or None.

    The rules have no way to stop SymPy, and in the browser nothing else does.
    sin(x)^2*log(x) or the root of a polynomial can keep it busy for minutes,
    so it is asked only for sums of powers, for rational functions with small
    factors, and for functions of one common argument.
    """
    from solving import Add, Dummy, Function, Pow, integrate

    if not expr.has(variable):
        return expr * variable
    if expr.is_rational_function(variable):
        if not _small_factors(expr, variable):
            return None
    else:
        functions = expr.atoms(Function)
        if not functions:
            powers = [part for part in expr.atoms(Pow) if part.has(variable)]
            if any(part.base != variable or part.exp.has(variable) for part in powers):
                return None
            if any(
                term.as_coeff_exponent(variable)[0].has(variable) for term in Add.make_args(expr)
            ):
                return None
        else:
            angles = {part.args[0] for part in functions if part.has(variable)}
            bare = expr.xreplace({part: Dummy() for part in functions}).has(variable)
            if len(angles) != 1 or angles.pop().has(Function) or bare or not _one_family(functions):
                return None
            if expr.count_ops() >= 40 or any(
                # The root of a sum of waves keeps SymPy busy without end.
                part.base.is_Add and part.exp.is_Rational and part.exp.q > 1
                for part in expr.atoms(Pow)
                if part.has(variable)
            ):
                return None
    found = integrate(expr, variable)
    return found if _elementary(found) else None


def _small_factors(expr, variable):
    """Whether the denominator splits into factors of degree 4 or less."""
    from solving import cancel, factor_list

    bottom = cancel(expr).as_numer_denom()[1]
    if not bottom.has(variable):
        return True
    poly = bottom.as_poly(variable)
    if poly is None or poly.degree() > 60:
        return False
    return all(
        part.as_poly(variable).degree() <= 4 for part, _n in factor_list(bottom, variable)[1]
    )


def _one_family(functions):
    """Whether the functions belong together, as sin and tan do but sin and log do not."""
    from solving import exp, log
    from solving.functions.elementary.hyperbolic import HyperbolicFunction
    from solving.functions.elementary.trigonometric import TrigonometricFunction

    families = (TrigonometricFunction, (HyperbolicFunction, exp), log)
    return any(all(isinstance(part, family) for part in functions) for family in families) or (
        len(functions) == 1
    )


def _short_integral(expr):
    return quick_integral(expr, _x())


def _rational_in(expr):
    """u = e^x, u = tan(x) or u = x^(1/n) where that leaves a rational function."""
    from solving import Dummy, Function, Pow, cancel, exp, tan, together
    from solving import cos as cosine
    from solving import sin as sine
    from solving.functions.elementary.hyperbolic import HyperbolicFunction
    from solving.functions.elementary.trigonometric import TrigonometricFunction

    x = _x()
    u = Dummy("u", positive=True)
    functions = [part for part in expr.atoms(Function) if part.has(x)]
    changes = []
    if functions and all(isinstance(part, (HyperbolicFunction, exp)) for part in functions):
        plain = expr.rewrite(exp).replace(
            lambda part: isinstance(part, exp) and part.args[0].coeff(x).is_Integer,
            lambda part: u ** part.args[0].coeff(x) * exp(part.args[0].subs(x, 0)),
        )
        changes.append((plain / u, exp(x)))
    simple = all(isinstance(part, TrigonometricFunction) for part in functions)
    if functions and simple and _expands_shortly(expr):
        from solving import expand_trig
        from solving.simplify.fu import TR2

        plain = expand_trig(TR2(expr))
        top = cosine(x)
        plain = plain.subs(sine(x), u * top)
        plain = together(plain).replace(
            lambda part: isinstance(part, Pow) and part.base == top and part.exp.is_Integer,
            lambda part: (1 + u**2) ** (-part.exp / 2),
        )
        changes.append((plain / (1 + u**2), tan(x)))
    roots = [p for p in expr.atoms(Pow) if p.exp.is_Rational and p.exp.q > 1 and p.has(x)]
    if roots and not functions and all(p.base == x for p in roots):
        n = math.lcm(*(int(p.exp.q) for p in roots))
        changes.append((expr.subs(x, u**n) * n * u ** (n - 1), x ** (1 / _whole(n))))
    for plain, back in changes:
        inside = cancel(together(plain))
        fractions = [p.exp.q for p in inside.atoms(Pow) if p.base == u and p.exp.is_Rational]
        if (n := math.lcm(*map(int, fractions))) > 1:
            # sqrt(tan(x)): the root of u is the variable.
            w = Dummy("w", positive=True)
            inside = cancel(together((inside.subs(u, w**n) * n * w ** (n - 1)).expand()))
            inside, back = inside.subs(w, u), back ** (1 / _whole(n))
        if inside.has(x) or not inside.is_rational_function(u) or _has_big_power(inside):
            continue
        found = _short_integral(inside.subs(u, x)) if inside.count_ops() < 120 else None
        if found is None:
            found = quick_integral(inside, u)
        if found is not None:
            found = found.subs(u, x)
            yield found.subs(x, back)


def _expands_shortly(expr):
    """Whether sin(k*x + ...) can be written in sin(x) and cos(x) without thousands of terms."""
    from solving import Add, Pow
    from solving.functions.elementary.trigonometric import TrigonometricFunction

    size = 0
    for wave in expr.atoms(TrigonometricFunction):
        for term in Add.make_args(wave.args[0]):
            multiple = abs(term.as_coeff_Mul()[0])
            if multiple.is_Integer:
                size += int(multiple)
    powers = [p.exp for p in expr.atoms(Pow) if p.exp.is_Integer and _has_wave(p.base)]
    return size <= 10 and all(abs(power) <= 8 for power in powers)


def _whole(n):
    from solving import Integer

    return Integer(n)


def _rewritten(expr):
    """The same integrand in another shape: products as sums, no roots below the line."""
    from solving import Pow, Rational, expand_trig, radsimp, sqrt

    x = _x()
    from solving.simplify.fu import TR8, TR9

    shapes = []
    if _has_wave(expr) and expr.count_ops() < 60:
        shapes.append(TR8(expr))
        if _expands_shortly(expr):
            shapes.append(expand_trig(expr))
        top, bottom = expr.as_numer_denom()
        if top.is_Add and bottom.is_Add:
            # (sin(20x) + sin(19x))/(cos(20x) + cos(19x)) is tan(39x/2).
            shapes.append(TR9(top) / TR9(bottom))
    if expr.as_numer_denom()[1].is_Add:
        shapes.append(radsimp(expr))
    for part in expr.atoms(Pow):
        top, bottom = part.base.together().as_numer_denom()
        if part.exp == Rational(1, 2) and bottom.has(x) and part.base.is_rational_function(x):
            # sqrt((1 - x)/(1 + x)) is (1 - x)/sqrt(1 - x^2).
            shapes.append(expr.xreplace({part: top / sqrt((top * bottom).expand())}))
        elif part.exp.is_Rational and part.exp.q > 1 and bottom.has(x):
            shapes.append(expr.xreplace({part: top**part.exp * bottom**-part.exp}))
        if part.exp == Rational(1, 2) and bottom.has(x) and top.as_coeff_exponent(x)[1]:
            # sqrt(x/(1 - x^3)) is sqrt(x)/sqrt(1 - x^3), so x^(3/2) can be substituted.
            shapes.append(expr.xreplace({part: sqrt(top) / sqrt(bottom)}))
    for shape in dict.fromkeys(shapes):
        if shape == expr or shape.count_ops() > 4 * expr.count_ops() + 40:
            continue
        yield from _through_inner(shape)
        yield from _quadratic_roots(shape)
        yield from _products(shape)
        found = _short_integral(shape)
        if found is not None:
            yield found


def _absolute_logarithms(expr):
    """log|u| behaves as log(u) in every rule, so the bars come off and go on again."""
    from solving import Abs, log

    def bare(part):
        return isinstance(part, log) and isinstance(part.args[0], Abs)

    if not any(bare(part) and part.has(_x()) for part in expr.atoms(log)):
        return
    plain = expr.replace(bare, lambda part: log(part.args[0].args[0]))
    if plain.has(Abs):
        return
    found = search(plain)
    if found is not None:
        yield found[0].replace(
            lambda part: isinstance(part, log) and part.has(_x()),
            lambda part: log(Abs(part.args[0])),
        )


RULES = (
    _absolute_logarithms,
    _huge_powers,
    _fast_waves,
    _by_known_derivative,
    _even_exponentials,
    _inner_exponentials,
    _through_inner,
    _binomials,
    _undetermined,
    _hidden_square_root,
    _fractional_linear,
    _quadratic_roots,
    _quartic_unit,
    _denested,
    _products,
    _by_parts,
    _rational_in,
    _nested_roots,
    _euler,
    _rewritten,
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
                    return positive_logarithms(without_jumps(form, expr)), rule.__name__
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
