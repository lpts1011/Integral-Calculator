"""Methods from a calculus course that the other rule trees lack.

``lesson_rule`` returns a rule tree like ``rubi_rule`` and ``integral_steps`` do:
trigonometric and hyperbolic quotients, right-triangle substitutions, conjugates,
inverse functions by parts, e^x·(f + f′) and roots of hidden squares. A tree is only
a proposal; ``teaching_steps`` differentiates its answer before showing it.
"""

from __future__ import annotations

from dataclasses import dataclass

from antiderivative_rules import constant_ratio
from rubi_teaching import RubiRewrite, _affine_slope, rubi_rule

from solving import (
    Abs,
    Add,
    Dummy,
    E,
    Integral,
    Mul,
    Poly,
    Pow,
    Rational,
    S,
    Symbol,
    acos,
    acosh,
    acot,
    apart,
    asin,
    asinh,
    atan,
    atanh,
    cancel,
    cos,
    cosh,
    cot,
    coth,
    csc,
    csch,
    exp,
    expand,
    expand_trig,
    fraction,
    gcd_list,
    ilcm,
    latex,
    log,
    pi,
    sec,
    sech,
    sign,
    sin,
    sinh,
    sqrt,
    tan,
    tanh,
    together,
)
from solving.integrals.manualintegrate import (
    AddRule,
    ConstantTimesRule,
    PartsRule,
    Rule,
    integral_steps,
)

_DEPTH = 7
_LONGEST_POWER = 40
_WAVES = (sin, cos, tan, cot, sec, csc)
_HYPERBOLIC = (sinh, cosh, tanh, coth, sech, csch)
_INVERSE = (asin, acos, atan, acot, asinh, acosh, atanh)


# --- Kinds of steps -----------------------------------------------------------


@dataclass
class Identity(RubiRewrite):
    """The integrand written differently, with the reason."""

    why: str


@dataclass
class Change(Rule):
    """A change of variable whose line says how dx and the rest are replaced."""

    integrand: object
    variable: object
    u: object
    back: object  # What u stands for: an expression in x, or pairs for ``subs``.
    lines: object  # Formula, plain text and reason, from u, x and the expressions in ``given``.
    given: tuple
    substep: Rule
    title: str = "step_substitution"

    def eval(self):
        found = self.substep.eval()
        if isinstance(self.back, (list, tuple)):
            return expand_trig(found).subs(self.back)
        if isinstance(self.back, tan):
            # u = tan A: ln(1 + u²) is −2 ln cos A, and arctan u is A itself.
            u, angle = self.u, self.back.args[0]
            found = found.subs({log(1 + u**2): -2 * log(cos(angle)), atan(u): angle})
        return found.subs(self.u, self.back)

    def contains_dont_know(self):
        return self.substep.contains_dont_know()


@dataclass
class Standard(Rule):
    """One formula with its own title and reason."""

    integrand: object
    variable: object
    answer: object
    title: str
    why: str

    def eval(self):
        return self.answer

    def contains_dont_know(self):
        return False


@dataclass
class SignedRoot(Rule):
    """The root of a square: factor·|inner|, integrated where inner keeps its sign."""

    integrand: object
    variable: object
    factor: object
    inner: object
    why: str
    substep: Rule

    def eval(self):
        return self.factor * sign(self.inner) * self.substep.eval()

    def contains_dont_know(self):
        return self.substep.contains_dont_know()


# --- The entry ----------------------------------------------------------------


def lesson_rule(expr, x, depth=0):
    """A rule tree by one of the methods here, or None."""
    if depth >= _DEPTH or expr.count_ops() > 90 or not expr.has(x) or has_long_power(expr):
        return None

    def build(child, variable):
        child = _constants_out(child, variable)
        return best_rule(child, variable, depth + 1)

    constant, dependent = expr.as_independent(x, as_Add=False)
    if constant != 1:
        step = lesson_rule(dependent, x, depth + 1)
        return ConstantTimesRule(expr, x, constant, dependent, step) if step is not None else None
    for family in _FAMILIES:
        step = family(expr, x, build)
        if step is not None and not step.contains_dont_know():
            return step
    if expr.is_Add:
        parts = [(term, _termwise(term, x, depth)) for term in expr.args]
        if any(isinstance(step, tuple) for _, step in parts):
            steps = [step[0] if isinstance(step, tuple) else step for _, step in parts]
            if not any(step.contains_dont_know() for step in steps):
                return AddRule(expr, x, steps)
    return None


def has_long_power(expr) -> bool:
    """A power whose expansion would take thousands of terms, such as (1 - x)^2014."""
    return any(p.exp.is_number and abs(p.exp) > _LONGEST_POWER for p in expr.atoms(Pow))


def _termwise(term, x, depth):
    """The rule for one term; in a tuple when only a method from here gave it."""
    step = rubi_rule(term, x, depth + 1) if term.has(x) else None
    if step is not None and not step.contains_dont_know():
        return step
    step = lesson_rule(term, x, depth + 1)
    return (step,) if step is not None else integral_steps(term, x)


def best_rule(expr, x, depth):
    """The first complete tree of the Rubi families, the methods here and SymPy's."""
    for builder in (rubi_rule, lesson_rule):
        step = builder(expr, x, depth)
        if step is not None and not step.contains_dont_know():
            return step
    return integral_steps(expr, x)


def _constants_out(expr, x):
    """2/(2u² + 4) as 1/(u² + 2): no common factor stays below the line."""
    if expr.is_rational_function(x):
        top, bottom = fraction(cancel(expr))
        if bottom.has(x) and top.is_polynomial(x) and bottom.is_polynomial(x):
            a, b = Poly(top, x), Poly(bottom, x)
            if all(c.is_Rational for c in a.all_coeffs() + b.all_coeffs()):
                (m, a), (n, b) = a.primitive(), b.primitive()
                if b.LC() < 0:
                    m, b = -m, -b
                below = b.as_expr().factor()  # (u² + 8)² says more than u⁴ + 16u² + 64.
                return (m / n) * (a.as_expr() / (below if below.is_Pow else b.as_expr()))
        return cancel(expr)
    return expr


def _plain(expr):
    text = str(expr).replace("**", "^").replace("*", "·").replace("_", "")
    return text if len(text) <= 60 else text[:57] + "…"


def _identity(expr, x, rewritten, build, why, title="step_identity"):
    if rewritten == expr or not rewritten.has(x):
        return None
    return Identity(expr, x, rewritten, build(rewritten, x), title, why)


def _derivative_change(expr, x, u, g, inner, build, why=None):
    """u = g(x), when g′ dx is what the rest of the integrand supplies."""
    du = g.diff(x)
    return Change(
        expr,
        x,
        u,
        g,
        lambda u, x, g, du: (
            rf"{latex(u)}={latex(g)},\quad d{latex(u)}=\left({latex(du)}\right)\,d{latex(x)}",
            f"{u} = {g}, d{u} = ({du}) d{x}",
            why(u)
            if why
            else f"Let {u} = {_plain(g)}. Its derivative {_plain(du)} is a factor of the "
            f"integrand (up to a constant), so the integral can be written in {u} alone.",
        ),
        (g, du),
        build(inner, u),
    )


# --- Trigonometric quotients --------------------------------------------------


def _common_angle(functions, x):
    """The angle of which every other one is a whole multiple, or None."""
    angles = {f.args[0] for f in functions}
    slopes = [_affine_slope(angle, x) for angle in angles]
    if not angles or any(slope is None for slope in slopes):
        return None
    if len(angles) == 1:
        return next(iter(angles))
    ratios = [slope / slopes[0] for slope in slopes]
    if not all(ratio.is_Rational for ratio in ratios):
        return None
    base = abs(slopes[0] * gcd_list(ratios)) * x
    if all((angle / base).cancel().is_Integer and abs(angle / base) <= 4 for angle in angles):
        return base
    return None


def _in_sine_and_cosine(expr, functions, angle, s, c):
    def of(function):
        times = cancel(function.args[0] / angle)
        if times == 1:
            sine, cosine = s, c
        else:
            w = Symbol("w", real=True)
            sine, cosine = (
                expand_trig(f(times * w)).subs({sin(w): s, cos(w): c}) for f in (sin, cos)
            )
        return {
            sin: sine,
            cos: cosine,
            tan: sine / cosine,
            cot: cosine / sine,
            sec: 1 / cosine,
            csc: 1 / sine,
        }[function.func]

    return expr.xreplace({function: of(function) for function in functions})


def _even_powers(value, c, square):
    """``value`` with c² replaced by ``square``; None when an odd power of c is left."""
    top, bottom = fraction(cancel(together(value)))
    try:
        polys = [Poly(part, c) for part in (top, bottom)]
    except Exception:
        return None
    parities = [{degree % 2 for (degree,) in poly.monoms()} for poly in polys]
    if parities == [{1}, {1}]:
        polys = [Poly(cancel(part / c), c) for part in (top, bottom)]
    elif parities != [{0}, {0}]:
        return None
    top, bottom = (
        Add(*(k * square ** (degree // 2) for (degree,), k in poly.terms())) for poly in polys
    )
    return cancel(top / bottom)


def _trigonometric(expr, x, build):
    """Quotients of sin and cos: an identity first, then u = sin, cos, tan or tan(x/2)."""
    functions = expr.atoms(*_WAVES)
    angle = _common_angle(functions, x)
    if angle is None:
        return None
    slope = _affine_slope(angle, x)
    s, c, u = Dummy("s"), Dummy("c"), Dummy("u")
    value = _in_sine_and_cosine(expr, functions, angle, s, c)
    if value.has(x) or not value.is_rational_function(s, c):
        return None
    value = cancel(together(value))
    top, bottom = fraction(value)
    if not bottom.has(s, c):
        return None  # A polynomial in sin and cos; the Rubi families do these.
    named = _named_quotient(value, s, c, angle)
    if named is not None and named == expr:
        return None  # tan(x), cot(x) and their like are known integrals.
    if named is not None:
        found = _identity(expr, x, named, build, "sin/cos = tan, 1/cos = sec and 1/sin = csc.")
        if found is not None and not found.contains_dont_know():
            return found
    if len(Add.make_args(expand(bottom))) == 1:
        powers = [Poly(part, s, c).total_degree() for part in (top, bottom)]
        single = len(Add.make_args(expand(top))) == 1
        if single and (powers[1] - powers[0]) % 2:
            return None  # sec(x), sin(x)/cos(x)³ and the like have better known ways.
    found = _one_plus_wave(expr, x, value, s, c, angle, build)
    if found is not None:
        return found
    powers = value.as_powers_dict()
    # 1/(sin x·cos x) and the like: no factor to spare for dx, so tan x is the better u.
    monomial = value.is_Mul and powers.get(s, 0) < 0 and powers.get(c, 0) < 0
    both = None if monomial else _even_powers(cancel(value / (s * c)), c, 1 - s**2)
    both = None if both is None else _even_powers(both, s, u)
    if both is not None and len(Add.make_args(expand(bottom))) > 1:
        return _derivative_change(
            expr,
            x,
            u,
            sin(angle) ** 2,
            cancel(both / (2 * slope)),
            build,
            lambda u: (
                f"sin·cos goes with dx, as d(sin²) = 2 sin cos dx, and cos² = 1 − sin² turns "
                f"the rest into {u} = {_plain(sin(angle) ** 2)}."
            ),
        )
    # Odd in cos: cos x dx is the differential of sin x. Odd in sin: likewise.
    inner = None if monomial else _even_powers(value / c, c, 1 - u**2)
    if inner is not None:
        inner = cancel(inner.subs(s, u) / slope)
        return _derivative_change(
            expr,
            x,
            u,
            sin(angle),
            inner,
            build,
            lambda u: (
                f"One factor {_plain(cos(angle))} goes with dx, and cos² = 1 − sin² turns "
                f"the rest into {u} = {_plain(sin(angle))}."
            ),
        )
    inner = None if monomial else _even_powers(value / s, s, 1 - u**2)
    if inner is not None:
        inner = cancel(-inner.subs(c, u) / slope)
        return _derivative_change(
            expr,
            x,
            u,
            cos(angle),
            inner,
            build,
            lambda u: (
                f"One factor {_plain(sin(angle))} goes with dx, and sin² = 1 − cos² turns "
                f"the rest into {u} = {_plain(cos(angle))}."
            ),
        )
    found = _one_wave_below(expr, x, value, s, c, angle, slope, build)
    if found is not None:
        return found
    inner = _even_powers(value.subs(s, u * c), c, 1 / (1 + u**2))
    if inner is not None:
        return Change(
            expr,
            x,
            u,
            tan(angle),
            lambda u, x, angle: (
                rf"{latex(u)}={latex(tan(angle))},\quad d{latex(x)}="
                rf"\frac{{d{latex(u)}}}{{{latex(slope * (1 + u**2))}}},\quad "
                rf"{latex(sin(angle) ** 2)}={latex(u**2 / (1 + u**2))},\quad "
                rf"{latex(cos(angle) ** 2)}={latex(1 / (1 + u**2))}",
                f"{u} = {tan(angle)}, d{x} = d{u}/({slope * (1 + u**2)}), "
                f"{sin(angle)}^2 = {u**2 / (1 + u**2)}, {cos(angle)}^2 = {1 / (1 + u**2)}",
                "sin and cos appear only in even powers together. Dividing top and bottom by a "
                f"power of {_plain(cos(angle))} leaves only {_plain(tan(angle))}, because "
                "1 + tan² = 1/cos².",
            ),
            (angle,),
            build(cancel(inner / (slope * (1 + u**2))), u),
        )
    t = Dummy("t")
    inner = value.subs({s: 2 * t / (1 + t**2), c: (1 - t**2) / (1 + t**2)})
    inner = cancel(together(2 * inner / (slope * (1 + t**2))))
    half = tan(angle / 2)
    return Change(
        expr,
        x,
        t,
        half,
        lambda t, x, angle, half: (
            rf"{latex(t)}={latex(half)},\quad d{latex(x)}="
            rf"\frac{{2\,d{latex(t)}}}{{{latex(slope * (1 + t**2))}}},\quad "
            rf"{latex(sin(angle))}={latex(2 * t / (1 + t**2))},\quad "
            rf"{latex(cos(angle))}={latex((1 - t**2) / (1 + t**2))}",
            f"{t} = {half}, d{x} = 2 d{t}/({slope * (1 + t**2)}), "
            f"{sin(angle)} = {2 * t / (1 + t**2)}, {cos(angle)} = {(1 - t**2) / (1 + t**2)}",
            f"With {t} = tan of half the angle, sin and cos are both fractions in {t}, so any "
            "quotient of them becomes a rational function.",
        ),
        (angle, half),
        build(inner, t),
    )


def _named_quotient(value, s, c, angle):
    """k·sin^p·cos^q as tan and sec, or as cot and csc, when one of them is below the line."""
    powers = value.as_powers_dict()
    p, q = powers.get(s, S.Zero), powers.get(c, S.Zero)
    k = cancel(value / (s**p * c**q))
    if k.has(s, c) or not (p.is_Integer and q.is_Integer):
        return None
    if p >= 0 > q and p <= -q:
        return k * tan(angle) ** p * sec(angle) ** (-q - p)
    if q >= 0 > p and q <= -p:
        return k * cot(angle) ** q * csc(angle) ** (-p - q)
    return None


def _one_plus_wave(expr, x, value, s, c, angle, build):
    """k/(1 ± cos) by the half angle, k/(1 ± sin) by the conjugate."""
    top, bottom = fraction(value)
    bottom = expand(bottom)
    if len(bottom.args) != 2 or not bottom.is_Add:
        return None
    number, wave = sorted(bottom.args, key=lambda part: not part.is_number)
    k, symbol = wave.as_coeff_Mul()
    if not number.is_number or symbol not in (s, c) or abs(k) != abs(number):
        return None
    same = k == number
    if top.has(s, c):
        terms = Add.make_args(expand(top))
        if len(terms) < 2 or not any(term.is_number for term in terms):
            return None
        below = number + k * (sin(angle) if symbol == s else cos(angle))
        pieces = [term.subs({s: sin(angle), c: cos(angle)}) / below for term in terms]
        steps = [build(piece, x) for piece in pieces]
        return AddRule(expr, x, steps) if not any(q.contains_dont_know() for q in steps) else None
    scale = top / number
    if symbol == c:
        half = angle / 2
        wave = sec(half) if same else csc(half)
        formula = "1 + cos A = 2cos²(A/2)" if same else "1 − cos A = 2sin²(A/2)"
        return _identity(
            expr, x, scale * wave**2 / 2, build, f"The double-angle identity {formula}."
        )
    signs = "1 − sin" if same else "1 + sin"
    other = -1 if same else 1
    rewritten = scale * sec(angle) ** 2 + other * scale * sec(angle) * tan(angle)
    return _identity(
        expr,
        x,
        rewritten,
        build,
        f"Multiply top and bottom by the conjugate {signs}. Below the line stands "
        "1 − sin² = cos², and the fraction splits into sec² and sec·tan.",
        "step_conjugate",
    )


def _one_wave_below(expr, x, value, s, c, angle, slope, build):
    """1/(a·sin + b·cos) as one secant, when the angle it needs is a simple one."""
    top, bottom = fraction(value)
    bottom = Poly(bottom, s, c)
    if top.has(s, c) or set(bottom.monoms()) != {(1, 0), (0, 1)}:
        return None
    a, b = (bottom.coeff_monomial(part) for part in (s, c))
    shift = atan(a / b)
    if not (shift / pi).is_Rational:
        return None
    r = sqrt(a**2 + b**2) * (1 if b > 0 else -1)
    return _identity(
        expr,
        x,
        top / r * sec(angle - shift),
        build,
        f"a·sin + b·cos is one wave: here it equals {_plain(r)}·cos({_plain(angle - shift)}).",
    )


def _reciprocal_waves(expr, x, build):
    """x/cos²x as x·sec²x: a quotient by one wave is a product."""
    changed = {}
    for power in expr.atoms(Pow):
        base, n = power.as_base_exp()
        if isinstance(base, (sin, cos)) and n.is_Integer and n < 0:
            changed[power] = {sin: csc, cos: sec}[base.func](base.args[0]) ** -n
    if not changed or not expr.xreplace(dict.fromkeys(changed, S.One)).has(x):
        return None
    return _identity(expr, x, expr.xreplace(changed), build, "1/cos = sec and 1/sin = csc.")


# --- Hyperbolic functions -----------------------------------------------------


def _hyperbolic(expr, x, build):
    functions = expr.atoms(*_HYPERBOLIC)
    if not functions or expr.is_Add:
        return None
    if any(_affine_slope(f.args[0], x) is None for f in functions):
        return None
    if expr.func in _HYPERBOLIC and expr.func in (sinh, cosh, tanh, coth):
        return None
    angles = {f.args[0] for f in functions}
    if len(angles) == 1:
        found = _hyperbolic_powers(expr, x, next(iter(angles)), build)
        if found is not None:
            return found
    # A product with e^x, or of different angles: write everything with exponentials.
    rest = expr.xreplace(dict.fromkeys(functions, S.One))
    in_exponentials = expr.rewrite(exp)
    waves = [f for f in Mul.make_args(expr) if f.has(*_HYPERBOLIC)]
    if all(w.as_base_exp()[0].func in (sinh, cosh) and w.as_base_exp()[1] > 0 for w in waves) and (
        rest.has(exp) or not rest.has(x)
    ):
        return _identity(
            expr,
            x,
            _joined_exponentials(in_exponentials),
            build,
            "sinh A = (e^A − e^−A)/2 and cosh A = (e^A + e^−A)/2; the products then join into "
            "single exponentials.",
        )
    waves = expr.atoms(*_HYPERBOLIC, exp)
    if any(_affine_slope(f.args[0], x) is None for f in waves):
        return None
    angles = {f.args[0] for f in waves}
    base = _common_angle(waves, x) if len(angles) > 1 else next(iter(angles))
    if base is None or base.subs(x, 0) != 0:
        return None
    slope = _affine_slope(base, x)
    u = Dummy("u", positive=True)
    inner = cancel(together(expr.rewrite(exp).subs(x, log(u) / slope)))
    if not inner.is_rational_function(u):
        return None
    inner = cancel(inner / (slope * u))
    return Change(
        expr,
        x,
        u,
        exp(base),
        lambda u, x, base: (
            rf"{latex(u)}={latex(exp(base))},\quad d{latex(x)}="
            rf"\frac{{d{latex(u)}}}{{{latex(slope * u)}}}",
            f"{u} = {exp(base)}, d{x} = d{u}/({slope * u})",
            f"sinh and cosh are sums of e^A and e^−A, so with {u} = e^A the integrand is a "
            f"rational function of {u}.",
        ),
        (base,),
        build(inner, u),
    )


def _joined_exponentials(expr):
    from solving import powsimp

    return Add(*(powsimp(term, combine="exp") for term in Add.make_args(expand(expr))))


def _keep_one(name):
    other = {
        "cosh": "cosh² = 1 + sinh²",
        "sinh": "sinh² = cosh² − 1",
    }[name]
    return lambda u: f"Keep one {name} for d{u} = {name} dx and write the rest with {other}."


def _hyperbolic_powers(expr, x, angle, build):
    """sinh^m·cosh^n, and the squares of the other four functions."""
    slope = _affine_slope(angle, x)
    squares = {
        sech(angle) ** 2: (tanh(angle) / slope, "The derivative of tanh is sech²."),
        cosh(angle) ** -2: (tanh(angle) / slope, "The derivative of tanh is 1/cosh²."),
        csch(angle) ** 2: (-coth(angle) / slope, "The derivative of coth is −csch²."),
        sinh(angle) ** -2: (-coth(angle) / slope, "The derivative of coth is −1/sinh²."),
    }
    if expr in squares:
        return Standard(expr, x, squares[expr][0], "step_standard_integral", squares[expr][1])
    if expr == tanh(angle) ** 2:
        return _identity(expr, x, 1 - sech(angle) ** 2, build, "1 − tanh² = sech².")
    base, n = expr.as_base_exp()
    if base == tanh(angle) and n.is_Integer and 3 <= n <= 12:
        rewritten = base ** (n - 2) - base ** (n - 2) * sech(angle) ** 2
        return _identity(expr, x, rewritten, build, "tanh² = 1 − sech² lowers the power by two.")
    if expr == coth(angle) ** 2:
        return _identity(expr, x, 1 + csch(angle) ** 2, build, "coth² − 1 = csch².")
    powers = expr.as_powers_dict()
    m, n = powers.get(sinh(angle), S.Zero), powers.get(cosh(angle), S.Zero)
    if expr != sinh(angle) ** m * cosh(angle) ** n or not (m.is_Integer and n.is_Integer):
        return None
    if m < 0 or n < 0 or m + n > 12:
        return None
    u = Dummy("u")
    if m % 2 == 0 and n % 2 == 1:
        inner = expand(u**m * (1 + u**2) ** ((n - 1) / 2)) / slope
        why = _keep_one("cosh")
        return _derivative_change(expr, x, u, sinh(angle), inner, build, why)
    if m % 2 == 1:
        inner = expand(u**n * (u**2 - 1) ** ((m - 1) / 2)) / slope
        why = _keep_one("sinh")
        return _derivative_change(expr, x, u, cosh(angle), inner, build, why)
    double = cosh(2 * angle)
    rewritten = expand(((double - 1) / 2) ** (m / 2) * ((double + 1) / 2) ** (n / 2))
    return _identity(
        expr, x, rewritten, build, "cosh 2A = 2cosh²A − 1 = 1 + 2sinh²A lowers the squares."
    )


# --- Substitution of an inner function ----------------------------------------


def _inner_function(expr, x, build):
    """u = g(x) for an inner function g whose derivative is a factor of the integrand."""
    if expr.is_Add:
        return None
    inside = expr.exp if isinstance(expr, Pow) and not expr.base.has(x) else (*expr.args, x)[0]
    if not expr.is_Mul and _affine_slope(inside, x) is not None:
        return None  # e^x, sin(2x + 1) or (3x + 2)^5: a known integral, at most shifted.
    found = set()
    for node in expr.atoms(*_WAVES, *_HYPERBOLIC, *_INVERSE, log, exp):
        found.add(node)
        found.add(node.args[0])
    for power in expr.atoms(Pow):
        if power.exp.has(x):
            found.add(power.exp)
        elif not power.base.is_Symbol:
            found.add(power.base)
    found = [g for g in found if g.has(x) and not g.is_polynomial(x)]
    u = Dummy("u")
    order = sorted(
        found,
        key=lambda g: (g.has(exp) and g.diff(x).could_extract_minus_sign(), -g.count_ops(), str(g)),
    )
    for g in order[:10]:
        du = g.diff(x)
        if du.is_zero or not du.has(x):
            continue
        inner = _in_terms_of(expr / du, g, u, x)
        if inner is not None and inner.count_ops() <= expr.count_ops() + 2:
            step = _derivative_change(expr, x, u, g, inner, build)
            if not step.contains_dont_know():
                return step
    return None


def _derivative_beside(expr, x, build):
    """k·g′·gⁿ with u = g, such as sinh x/(1 + cosh x): the shortest way when it applies."""
    if expr.is_Add or expr.is_rational_function(x) or expr.has(Abs):
        return None
    u = Dummy("u")
    for factor in Mul.make_args(expr):
        g, n = factor.as_base_exp()
        if g == E or not g.has(x) or n.has(x) or _affine_slope(g, x) is not None:
            continue
        if not n.is_Rational or (n > 0 and not g.is_Add and not isinstance(g, _HYPERBOLIC)):
            continue
        ratio = constant_ratio(expr / factor, g.diff(x))
        if ratio is not None and ratio != 0:
            return _derivative_change(expr, x, u, g, ratio * u**n, build)
    return None


def _in_terms_of(quotient, g, u, x):
    """``quotient`` as a function of u = g, or None when x is left over."""
    for attempt in range(3):
        try:
            if attempt == 0:
                value = quotient
            elif attempt == 1:
                value = cancel(together(quotient))
            elif quotient.has(tan, cot, sec, csc):
                value = cancel(together(_only_sine_and_cosine(quotient)))
            else:
                break
        except Exception:
            return None
        value = value.subs(g, u)
        if value.has(x) and isinstance(g, _WAVES):
            value = _other_waves(value, g, u)
        if not value.has(x):
            return cancel(value) if value.is_rational_function(u) else value
    return None


def _only_sine_and_cosine(expr):
    changed = {}
    for f in expr.atoms(tan, cot, sec, csc):
        s, c = sin(f.args[0]), cos(f.args[0])
        changed[f] = {tan: s / c, cot: c / s, sec: 1 / c, csc: 1 / s}[f.func]
    return expr.xreplace(changed)


def _other_waves(value, g, u):
    """Even powers of the waves beside g, by sin² + cos² = 1 and 1 + tan² = sec²."""
    angle = g.args[0]
    if isinstance(g, (sin, cos)):
        other, square = (cos if isinstance(g, sin) else sin)(angle), 1 - u**2
        value = value.rewrite(cos if isinstance(g, sin) else sin) if value.has(sec, csc) else value
    elif isinstance(g, (tan, cot)):
        value = value.subs({cos(angle): 1 / sec(angle), sin(angle): 1 / csc(angle)})
        other, square = (sec if isinstance(g, tan) else csc)(angle), 1 + u**2
    else:
        return value
    c = Dummy("c", positive=True)
    value = value.subs(other, c)
    if (value.subs(c, -c) - value).expand() != 0:
        return value.subs(c, other)
    return value.subs(c, sqrt(square))


def _power_inside(expr, x, build):
    """x^(n−1)·R(x^n) with u = x^n."""
    if not expr.is_rational_function(x) or expr.is_polynomial(x):
        return None
    top, bottom = (Poly(part, x) for part in fraction(cancel(expr)))
    if bottom.degree() < 4 or len(bottom.terms()) < 2:
        return None
    exponents = {(degree + 1) for (degree,) in top.monoms()}
    below = {degree for (degree,) in bottom.monoms()}
    n = gcd_list([S(k) for k in exponents | (below - {0})])
    if n < 2 or 0 not in below:
        return None
    u = Dummy("u")
    inner = Add(*(k * u ** ((degree + 1) // n - 1) for (degree,), k in top.terms()))
    inner /= n * Add(*(k * u ** (degree // n) for (degree,), k in bottom.terms()))
    return _derivative_change(expr, x, u, x**n, cancel(inner), build)


# --- Roots --------------------------------------------------------------------


def _conjugate_roots(expr, x, build):
    """1/(√A + √B) with A − B constant: multiply by the conjugate."""
    top, bottom = fraction(expr)
    if not bottom.is_Add or len(bottom.args) != 2 or not bottom.has(x):
        return None
    first, second = bottom.args
    if not any(isinstance(part, Pow) and part.exp == S.Half for part in _factors(first, second)):
        return None
    difference = expand(first**2 - second**2)
    if difference.has(x) or difference == 0:
        return None
    rewritten = expand(top * (first - second)) / difference
    return _identity(
        expr,
        x,
        expand(rewritten),
        build,
        f"Multiply top and bottom by the conjugate {_plain(first - second)}; below the line "
        f"stands {_plain(difference)}.",
        "step_conjugate",
    )


def _factors(*terms):
    return [part for term in terms for part in Mul.make_args(term)]


def _several_roots(expr, x, build):
    """A rational function of different roots of x: x = u^n clears all of them."""
    powers = [p for p in expr.atoms(Pow) if p.base == x and p.exp.is_Rational]
    orders = {p.exp.q for p in powers} - {1}
    if len(orders) < 2:
        return None
    n = ilcm(*orders)
    if n > 30:
        return None
    u = Dummy("u", positive=True)
    inner = cancel(together(expr.subs(x, u**n) * n * u ** (n - 1)))
    if not inner.is_rational_function(u):
        return None
    return Change(
        expr,
        x,
        u,
        x ** Rational(1, n),
        lambda u, x: (
            rf"{latex(x)}={latex(u**n)},\quad d{latex(x)}={latex(n * u ** (n - 1))}\,d{latex(u)}",
            f"{x} = {u**n}, d{x} = {n * u ** (n - 1)} d{u}",
            f"{n} is a multiple of the order of every root, so {x} = {u}^{n} removes all of them.",
        ),
        (),
        build(inner, u),
    )


def _root_of_quotient(expr, x, build):
    """√((a + bx)/(c + dx)) as (a + bx)/√((a + bx)(c + dx))."""
    if not (isinstance(expr, Pow) and expr.exp in (S.Half, -S.Half)):
        return None
    top, bottom = fraction(together(expr.base))
    if any(_affine_slope(part, x) is None for part in (top, bottom)):
        return None
    if expr.exp < 0:
        top, bottom = bottom, top
    a, c = top.diff(x), bottom.diff(x)
    if a * c > 0:
        # (x + 1)/(x − 1) is positive on two sides, where the numerator has different signs.
        b, d = top.subs(x, 0), bottom.subs(x, 0)
        u = Dummy("u", positive=True)

        def x_of(u):
            return cancel((b - d * u**2) / (c * u**2 - a))

        solved = x_of(u)
        return Change(
            expr,
            x,
            u,
            sqrt(top / bottom),
            lambda u, x, root: (
                rf"{latex(u)}={latex(root)},\quad {latex(x)}={latex(x_of(u))}"
                rf",\quad d{latex(x)}={latex(cancel(x_of(u).diff(u)))}\,d{latex(u)}",
                f"{u} = {root}, {x} = {x_of(u)}, d{x} = ({cancel(x_of(u).diff(u))}) d{u}",
                f"The whole root becomes {u}. Solving {u}² = {_plain(root**2)} for {x} leaves "
                "only fractions.",
            ),
            (sqrt(top / bottom),),
            build(cancel(u * solved.diff(u)), u),
        )
    return _identity(
        expr,
        x,
        top / sqrt(expand(top * bottom)),
        build,
        f"Multiply top and bottom by the root of {_plain(top)}; only one root of a quadratic is left.",
    )


def _radical(expr, x):
    """(m, p, A, B) with expr = x^m·(A·x² + B)^p, p a half-integer; else None."""
    m, p, base = S.Zero, None, None
    for factor in Mul.make_args(expr):
        b, e = factor.as_base_exp()
        if b == x and e.is_Integer:
            m += e
        elif p is None and e.is_Rational and e.q == 2 and b.is_polynomial(x):
            base, p = b, e
        else:
            return None
    if p is None:
        return None
    poly = Poly(base, x)
    if poly.degree() != 2 or poly.coeff_monomial(x) != 0:
        return None
    a, b = poly.LC(), poly.coeff_monomial(1)
    if b == 0 or not (a.is_positive or a.is_negative) or not (b.is_positive or b.is_negative):
        return None
    return m, p, a, b


def _root_as_variable(expr, x, build):
    """u = √(Ax² + B) when an odd power of x is left beside the root."""
    parts = _radical(expr, x)
    if parts is None or parts[0] % 2 == 0 or parts[0] > 0:
        return None
    m, p, a, b = parts
    u = Dummy("u", positive=True)
    root = sqrt(a * x**2 + b)
    inner = cancel(((u**2 - b) / a) ** ((m - 1) / 2) * u ** (2 * p + 1) / a)
    return Change(
        expr,
        x,
        u,
        root,
        lambda u, x, root: (
            rf"{latex(u)}={latex(root)},\quad {latex(x**2)}={latex((u**2 - b) / a)}"
            rf",\quad {latex(x)}\,d{latex(x)}={latex(u / a)}\,d{latex(u)}",
            f"{u} = {root}, {x}^2 = {(u**2 - b) / a}, {x} d{x} = {u / a} d{u}",
            f"The root itself becomes the variable: {x}² and {x} d{x} are then free of roots.",
        ),
        (root,),
        build(inner, u),
    )


def _root_over_square(expr, x, build):
    """√(Ax² + B)/x² by parts: the root is differentiated and 1/x² integrated."""
    parts = _radical(expr, x)
    if parts is None or parts[:2] != (-2, S.Half):
        return None
    root = sqrt(parts[2] * x**2 + parts[3])
    first = integral_steps(x**-2, x)
    return PartsRule(expr, x, root, x**-2, first, build(-parts[2] / root, x))


def _right_triangle(expr, x, build):
    """x = a·sin θ, a·tan θ or a·sec θ for x^m·(quadratic)^p with a power below the line."""
    parts = _radical(expr, x)
    if parts is None or parts[0] % 2:
        return None
    m, p, a, b = parts
    if m >= 0 and p > -1 and not (a < 0 and m <= 4 and 0 < p < 3):
        return None  # A root in the numerator is short work only with x = a·sin θ.
    theta = Dummy("theta", positive=True)
    size = sqrt(abs(b / a))
    root = sqrt(a * x**2 + b)
    scale = sqrt(abs(b))
    s, c = sin(theta), cos(theta)
    if a < 0 < b:
        func, below, dx = size * s, scale * c, size * c
        back = {s: x / size, c: root / scale, theta: asin(x / size)}
        identity = "1 − sin² = cos²"
    elif a > 0 and b > 0:
        func, below, dx = size * tan(theta), scale / c, size / c**2
        hypotenuse = root / sqrt(a)
        back = {s: x / hypotenuse, c: size / hypotenuse, theta: atan(x / size)}
        identity = "1 + tan² = sec²"
    elif b < 0 < a:
        func, below, dx = size * sec(theta), scale * s / c, size * s / c**2
        back = {s: root / sqrt(a) / x, c: size / x, theta: atan(root / scale)}
        identity = "sec² − 1 = tan²"
    else:
        return None
    plain = func.subs({tan(theta): s / c, sec(theta): 1 / c})
    inner = cancel(plain**m * below ** (2 * p) * dx)
    top, bottom = fraction(inner)
    if len(Add.make_args(bottom)) != 1:
        return None
    if bottom.has(theta) and not top.has(
        theta
    ):  # sec² and csc² are shorter than 1/cos² and 1/sin².
        inner = top * bottom.subs({s: 1 / csc(theta), c: 1 / sec(theta)}) ** -1
    pairs = [
        (tan(theta), back[s] / back[c]),
        (cot(theta), back[c] / back[s]),
        (sec(theta), 1 / back[c]),
        (csc(theta), 1 / back[s]),
        (s, back[s]),
        (c, back[c]),
        (theta, back[theta]),
    ]

    def lines(angle, x, root):
        shown, root_shown = func.subs(theta, angle), below.subs(theta, angle)
        slope = shown.diff(angle)
        return (
            rf"{latex(x)}={latex(shown)},\quad d{latex(x)}={latex(slope)}\,d{latex(angle)}"
            rf",\quad {latex(root)}={latex(root_shown)}",
            f"{x} = {shown}, d{x} = ({slope}) d{angle}, {root} = {root_shown}",
            f"With {x} = {_plain(shown)} the identity {identity} removes the root.",
        )

    return Change(
        expr,
        x,
        theta,
        pairs,
        lines,
        (root,),
        build(inner, theta),
        "step_trig_substitution",
    )


def _root_of_square(expr, x, build):
    """√(1 ± cos), √(1 ± sin) and √(1 ± sin 2x): the root of a square is an absolute value."""
    if not (isinstance(expr, Pow) and expr.exp == S.Half and expr.base.is_Add):
        return None
    if len(expr.base.args) != 2:
        return None
    number, wave = sorted(expr.base.args, key=lambda part: not part.is_number)
    k, function = wave.as_coeff_Mul()
    if not number.is_positive or abs(k) != number or not isinstance(function, (sin, cos)):
        return None
    if _affine_slope(function.args[0], x) is None:
        return None
    half, same = function.args[0] / 2, k == number
    if isinstance(function, cos):
        inner, factor = (cos if same else sin)(half), sqrt(2 * number)
        formula = "1 + cos A = 2cos²(A/2)" if same else "1 − cos A = 2sin²(A/2)"
    else:
        inner, factor = sin(half) + (cos(half) if same else -cos(half)), sqrt(number)
        formula = f"1 {'+' if same else '−'} sin A = (sin(A/2) {'+' if same else '−'} cos(A/2))²"
    return SignedRoot(expr, x, factor, inner, f"The identity {formula}.", build(inner, x))


# --- Integration by parts -----------------------------------------------------


def _inverse_by_parts(expr, x, build):
    """A power of an inverse function times something that is easy to integrate."""
    if expr.is_Add:
        return None
    for factor in Mul.make_args(expr):
        base, n = factor.as_base_exp()
        if not isinstance(base, _INVERSE) or not n.is_Integer or not 1 <= n <= 4:
            continue
        dv = expr / factor
        if dv.has(*_INVERSE, log, exp, *_WAVES, *_HYPERBOLIC):
            return None
        first = build(dv, x) if dv.has(x) else integral_steps(dv, x)
        if first.contains_dont_know():
            return None
        v = first.eval()
        if v.has(log, *_INVERSE):
            return None
        rest = _tidy_roots(v * tidy_derivative(factor, x))
        if rest.is_rational_function(x):
            rest = cancel(rest)
        second = build(rest, x)
        return PartsRule(expr, x, factor, dv, first, second)
    return None


def tidy_derivative(expr, x):
    """The derivative, with √(x − 1)·√(x + 1) in acosh′ as one root."""
    return _tidy_roots(expr.diff(x))


def _tidy_roots(expr):
    roots = [p for p in Mul.make_args(expr) if isinstance(p, Pow) and p.exp == -S.Half]
    if len(roots) < 2:
        return expr
    joined = expand(Mul(*(p.base for p in roots)))
    return expr / Mul(*roots) / sqrt(joined)


def _polynomial_times_waves(expr, x, build):
    """x·f(x) by parts, for a quotient f of sin and cos that can be integrated itself."""
    if expr.is_Add:
        return None
    factors = Mul.make_args(expr)
    polynomial = Mul(*(f for f in factors if f.is_polynomial(x)))
    waves = expr / polynomial
    if not polynomial.has(x) or Poly(polynomial, x).degree() > 2:
        return None
    if waves.atoms(sin, cos, tan, cot, sec, csc) == set() or waves.replace(
        lambda f: isinstance(f, _WAVES), lambda f: S.One
    ).has(x):
        return None
    first = build(waves, x)
    if first.contains_dont_know():
        return None
    second = build(polynomial.diff(x) * first.eval(), x)
    return PartsRule(expr, x, polynomial, waves, first, second)


def _number_to_a_power(expr, x, build):
    """x·2^x: 2^x is e^(x·ln 2), and the polynomial goes by parts."""
    factors = Mul.make_args(expr)
    for factor in factors:
        if (
            isinstance(factor, Pow)
            and factor.base.is_positive
            and factor.base != E
            and _affine_slope(factor.exp, x) is not None
        ):
            polynomial = Mul(*(f for f in factors if f != factor))
            if not polynomial.is_polynomial(x) or not polynomial.has(x):
                return None
            first = integral_steps(factor, x)
            second = build(polynomial.diff(x) * first.eval(), x)
            return PartsRule(expr, x, polynomial, factor, first, second)
    return None


def _undone_product_rule(expr, x, build):
    """e^(ax)·(a·f + f′) = (e^(ax)·f)′ for a rational function f."""
    exponentials = {node for node in expr.atoms(exp) if node.has(x)}
    if len(exponentials) != 1:
        return None
    wave = next(iter(exponentials))
    a = _affine_slope(wave.args[0], x)
    quotient = cancel(together(expr / wave)) if a is not None else None
    if quotient is None or not quotient.is_rational_function(x) or quotient.is_polynomial(x):
        return None
    top, bottom = (Poly(part, x) for part in fraction(quotient))
    below = bottom.gcd(bottom.diff(x)).monic()  # Differentiating adds one to each power.
    degree = top.degree() - bottom.degree() + below.degree()
    if below.degree() < 1 or not 0 <= degree <= 8:
        return None
    from solving import linsolve, symbols

    unknowns = symbols(f"k0:{degree + 1}", cls=Dummy)
    f = Add(*(k * x**i for i, k in enumerate(unknowns))) / below.as_expr()
    top = fraction(together(a * f + f.diff(x) - quotient))[0]
    solutions = linsolve(Poly(expand(top), x).coeffs(), unknowns)
    if not solutions:
        return None
    f = cancel(f.subs(dict(zip(unknowns, next(iter(solutions)), strict=True))))
    if f.free_symbols - {x}:
        return None
    inside = "f + f′" if a == 1 else f"{_plain(a)}·f + f′"
    return Standard(
        expr,
        x,
        wave * f,
        "step_product_rule",
        f"With f = {_plain(f)} the integrand is {_plain(wave)}·({inside}), which is the "
        f"derivative of {_plain(wave)}·f by the product rule.",
    )


def _expanded_quotient(expr, x, build):
    """(x² + 1)/(x⁴ + 1): divide by x² and take u = x ∓ 1/x."""
    if not expr.is_rational_function(x):
        return None
    top, bottom = (Poly(part, x) for part in fraction(cancel(expr)))
    if top.degree() != 2 or bottom.degree() != 4:
        return None
    a, b, c = top.all_coeffs()
    p, q, r, s, t = bottom.all_coeffs()
    if b != 0 or q != 0 or s != 0 or p != t or abs(a) != abs(c) or apart(expr, x).is_Add:
        return None
    direction = -1 if a == c else 1
    u = Dummy("u")
    g = x + direction / x
    inner = a / (p * u**2 + r - 2 * direction * p)
    return _derivative_change(
        expr,
        x,
        u,
        g,
        inner,
        build,
        lambda u: (
            "Divide top and bottom by x². The top is then a multiple of the derivative of "
            f"{u} = {_plain(g)}, and x² + 1/x² = {u}² {'+' if direction < 0 else '−'} 2 below the line."
        ),
    )


_FAMILIES = (
    _root_of_square,
    _derivative_beside,
    _undone_product_rule,
    _hyperbolic,
    _trigonometric,
    _inner_function,
    _power_inside,
    _expanded_quotient,
    _conjugate_roots,
    _several_roots,
    _root_of_quotient,
    _root_as_variable,
    _root_over_square,
    _right_triangle,
    _inverse_by_parts,
    _number_to_a_power,
    _reciprocal_waves,
    _polynomial_times_waves,
)


# --- Lines on the page --------------------------------------------------------


def render_lesson(rule, steps, render, depth) -> bool:
    """Write the steps of the kinds defined here; False for any other rule."""
    x = rule.variable
    integral = Integral(rule.integrand, x)

    def equation(key, left, right, why=None):
        step = {"key": key, "latex": f"{latex(left)}={latex(right)}", "text": f"{left} = {right}"}
        if why:
            step["why"] = why
        steps.append(step)

    if isinstance(rule, Identity):
        equation(rule.title, integral, Integral(rule.rewritten, x), rule.why)
        render(rule.substep, steps, depth + 1)
        return True
    if isinstance(rule, Standard):
        equation(rule.title, integral, rule.answer, rule.why)
        return True
    if isinstance(rule, Change):
        formula, text, why = rule.lines(rule.u, x, *rule.given)
        steps.append({"key": rule.title, "latex": formula, "text": text, "why": why})
        inner = Integral(rule.substep.integrand, rule.u)
        equation("step_rewrite", integral, inner, f"The same integral, written in {rule.u} alone.")
        render(rule.substep, steps, depth + 1)
        back = (
            f"Read the functions of {rule.u} off the right triangle and return to {x}."
            if isinstance(rule.back, list)
            else f"Put {_plain(rule.back)} back in place of {rule.u}."
        )
        equation("step_back_substitute", integral, rule.eval(), back)
        return True
    if isinstance(rule, SignedRoot):
        equation(
            "step_identity",
            integral,
            Integral(rule.factor * Abs(rule.inner), x),
            rule.why + " The root of a square is an absolute value.",
        )
        render(rule.substep, steps, depth + 1)
        equation(
            "step_keep_sign",
            integral,
            rule.eval(),
            f"On an interval where {_plain(rule.inner)} keeps its sign, |A| is that sign times A, "
            "so the sign goes in front.",
        )
        return True
    return False


__all__ = [
    "Change",
    "SignedRoot",
    "best_rule",
    "has_long_power",
    "lesson_rule",
    "render_lesson",
    "tidy_derivative",
]
