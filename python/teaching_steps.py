"""Render supported rules from the manual integration tree."""

from threading import Lock

from rubi_teaching import RubiReduction, RubiRewrite, RubiSubstitution, rubi_rule

from solving import (
    Abs,
    Dummy,
    Integral,
    Interval,
    Piecewise,
    Poly,
    S,
    Symbol,
    apart,
    cancel,
    cos,
    cot,
    csc,
    exp,
    expand,
    latex,
    piecewise_fold,
    sec,
    simplify,
    sin,
    sqrt,
    tan,
)
from solving.integrals.manualintegrate import (
    AddRule,
    AlternativeRule,
    AtomicRule,
    CompleteSquareRule,
    ConstantTimesRule,
    CyclicPartsRule,
    HeavisideRule,
    IntegralInfo,
    PartsRule,
    PiecewiseRule,
    PowerRule,
    RewriteRule,
    SqrtQuadraticDenomRule,
    SqrtQuadraticRule,
    TrigSubstitutionRule,
    URule,
    integral_steps,
    inverse_trig_rule,
    sqrt_quadratic_rule,
)

# The rule builder shares recursion state across calls.
_RULE_LOCK = Lock()


def _equation(key, left, right):
    return {"key": key, "latex": f"{latex(left)}={latex(right)}", "text": f"{left} = {right}"}


def _render(rule, steps, depth):
    if depth > 28 or len(steps) >= 80:
        raise ValueError("Too many steps")
    x = rule.variable
    integral = Integral(rule.integrand, x)
    if isinstance(rule, AlternativeRule):
        _render(rule.alternatives[0], steps, depth + 1)
        return
    if isinstance(rule, RubiReduction):
        steps.append(_equation(rule.title, integral, rule.formula()))
        if rule.tail is not None:
            _render(rule.tail, steps, depth + 1)
            steps.append(_equation("step_simplify", integral, rule.eval()))
        return
    if isinstance(rule, URule):
        u = rule.u_var
        g = rule.u_func
        du = g.diff(x)
        steps.append(
            {
                "key": rule.title if isinstance(rule, RubiSubstitution) else "step_substitution",
                "latex": rf"{latex(u)}={latex(g)},\quad d{latex(u)}=\left({latex(du)}\right)\,d{latex(x)}",
                "text": f"{u} = {g}, d{u} = ({du}) d{x}",
                "why": (
                    f"Let {_plain(u)} = {_plain(g)}. Its derivative {_plain(du)} is a factor of "
                    f"the integrand (up to a constant), so the integral can be written in "
                    f"{_plain(u)} alone."
                ),
            }
        )
        steps.append(_equation("step_rewrite", integral, Integral(rule.substep.integrand, u)))
        _render(rule.substep, steps, depth + 1)
        steps.append(_equation("step_back_substitute", integral, rule.eval()))
        return
    if isinstance(rule, PartsRule) and rule.second_step is not None:
        _render_parts(rule, x, steps, depth)
        _render(rule.second_step, steps, depth + 1)
        steps.append(_equation("step_simplify", integral, rule.eval()))
        return
    if isinstance(rule, CyclicPartsRule):
        products = []
        for index, part in enumerate(rule.parts_rules):
            value = _render_parts(part, x, steps, depth)
            products.append((-1) ** index * part.u * value)
        remaining = rule.coefficient * integral
        steps.append(_equation("step_cycle_returns", integral, sum(products) + remaining))
        steps.append(
            _equation("step_isolate_integral", (1 - rule.coefficient) * integral, sum(products))
        )
        steps.append(_equation("step_simplify", integral, rule.eval()))
        return
    if isinstance(rule, TrigSubstitutionRule):
        theta = rule.theta
        derivative = rule.func.diff(theta)
        steps.append(
            {
                "key": "step_trig_substitution",
                "latex": rf"{latex(x)}={latex(rule.func)},\quad d{latex(x)}={latex(derivative)}\,d{latex(theta)}",
                "text": f"{x} = {rule.func}, d{x} = ({derivative}) d{theta}",
                "why": (
                    f"With {x} = {_plain(rule.func)} the square root of the quadratic becomes a "
                    "single trigonometric function, by sin² + cos² = 1 or 1 + tan² = sec²."
                ),
            }
        )
        steps.append(_equation("step_rewrite", integral, Integral(rule.rewritten, theta)))
        _render(rule.substep, steps, depth + 1)
        steps.append(_equation("step_back_substitute", integral, rule.eval()))
        return
    if isinstance(rule, PiecewiseRule):
        for substep, condition in rule.subfunctions:
            steps.append(
                {
                    "key": "step_piecewise",
                    "latex": latex(condition),
                    "text": str(condition),
                }
            )
            _render(substep, steps, depth + 1)
        steps.append(_equation("step_combine_cases", integral, rule.eval()))
        return
    if isinstance(rule, HeavisideRule):
        _render(rule.substep, steps, depth + 1)
        steps.append(_equation("step_piecewise_join", integral, rule.eval()))
        return
    if isinstance(rule, SqrtQuadraticRule):
        expanded = sqrt_quadratic_rule(IntegralInfo(rule.integrand, x), degenerate=False)
        _render(expanded, steps, depth + 1)
        return
    if isinstance(rule, SqrtQuadraticDenomRule):
        _render_quadratic_reduction(rule, steps)
        return
    if isinstance(rule, AddRule):
        steps.append(
            _equation(
                "step_linearity", integral, sum(Integral(r.integrand, x) for r in rule.substeps)
            )
        )
        for term in rule.substeps:
            _render(term, steps, depth + 1)
        return
    if isinstance(rule, ConstantTimesRule):
        steps.append(
            _equation("step_constant_factor", integral, rule.constant * Integral(rule.other, x))
        )
        _render(rule.substep, steps, depth + 1)
        return
    if isinstance(rule, RewriteRule):
        key = "step_complete_square" if isinstance(rule, CompleteSquareRule) else "step_rewrite"
        if isinstance(rule, RubiRewrite):
            key = rule.title
        if (
            key == "step_rewrite"
            and rule.rewritten.expand().is_Add
            and rule.integrand.is_rational_function(x)
        ):
            _, denominator = rule.integrand.as_numer_denom()
            if denominator.has(x) and apart(rule.integrand, x).expand() == rule.rewritten.expand():
                key = "step_partial_fractions"
        if rule.rewritten != rule.integrand:
            steps.append(_equation(key, integral, Integral(rule.rewritten, x)))
        _render(rule.substep, steps, depth + 1)
        return
    if isinstance(rule, AtomicRule):
        key = "step_power_rule" if isinstance(rule, PowerRule) else "step_standard_integral"
        value = rule.eval()
        if value.has(Integral):
            raise ValueError("Unsupported formula")
        steps.append(_equation(key, integral, value))
        return
    raise ValueError("Unsupported rule")


def _render_parts(rule, variable, steps, depth):
    v = rule.v_step.eval()
    du = rule.u.diff(variable)
    steps.append(
        {
            "key": "step_parts",
            "latex": rf"u={latex(rule.u)},\quad dv=\left({latex(rule.dv)}\right)\,d{latex(variable)}"
            rf",\quad du=\left({latex(du)}\right)\,d{latex(variable)},\quad v={latex(v)}",
            "text": f"u = {rule.u}, dv = ({rule.dv}) d{variable}, du = ({du}) d{variable}, v = {v}",
            "why": (
                f"Integration by parts, ∫u dv = uv − ∫v du. Take u = {_plain(rule.u)}, which "
                f"differentiation simplifies to {_plain(du)}, and dv = {_plain(rule.dv)} d{variable}, "
                f"which integrates to v = {_plain(v)}."
            ),
        }
    )
    _render(rule.v_step, steps, depth + 1)
    left = Integral(rule.u * rule.dv, variable)
    remaining = Integral(v * du, variable)
    steps.append(_equation("step_parts_formula", left, rule.u * v - remaining))
    return v


def _render_quadratic_reduction(rule, steps):
    x = rule.variable
    a, b, c = rule.a, rule.b, rule.c
    radical = sqrt(a + b * x + c * x**2)
    terms = [Integral(x**degree / radical, x) for degree in range(len(rule.coeffs))]
    steps.append(
        _equation(
            "step_linearity",
            Integral(rule.integrand, x),
            sum(coef * term for coef, term in zip(reversed(rule.coeffs), terms, strict=True)),
        )
    )
    # Differentiate x^(n-1) sqrt(a+b*x+c*x²) and isolate the degree-n term.
    for n in range(len(terms) - 1, 1, -1):
        remainder = (n - 1) * a * terms[n - 2] + (2 * n - 1) * b * terms[n - 1] / 2
        steps.append(
            _equation(
                "step_reduce_radical",
                terms[n],
                (x ** (n - 1) * radical - remainder) / (n * c),
            )
        )
    base_rule = inverse_trig_rule(IntegralInfo(1 / radical, x), degenerate=False)
    _render(base_rule, steps, 0)
    steps.append(
        _equation(
            "step_reduce_radical",
            terms[1],
            (radical - b * terms[0] / 2) / c,
        )
    )
    steps.append(_equation("step_simplify", Integral(rule.integrand, x), rule.eval()))


def _plain(expr):
    """A short readable form of an expression for an explanation sentence."""
    text = str(expr).replace("**", "^").replace("*", "·").replace("_", "")
    return text if len(text) <= 60 else text[:57] + "…"


def equivalent_expressions(first, second):
    """Prove equality, including different harmonic and power trigonometric forms."""
    difference = first - second
    if difference == 0:
        return True
    angles = {node.args[0] for node in difference.atoms(sin, cos, tan, cot, sec, csc)}
    if angles and difference.count_ops() <= 220:
        if len(angles) == 1:
            angle = next(iter(angles))
            a, b = Dummy("sine"), Dummy("cosine")
            rational = difference.xreplace(
                {
                    sin(angle): a,
                    cos(angle): b,
                    tan(angle): a / b,
                    cot(angle): b / a,
                    sec(angle): 1 / b,
                    csc(angle): 1 / a,
                }
            )
            if rational.is_rational_function(a, b):
                numerator, _ = cancel(rational).as_numer_denom()
                return Poly(numerator, a, b).rem(Poly(a**2 + b**2 - 1, a, b)).is_zero
        if expand(difference.rewrite(exp)) == 0:
            return True
    return simplify(piecewise_fold(difference)) == 0


def _derive_rule(expr, variable, builders=(rubi_rule, integral_steps)):
    """Build and verify a rule tree before rendering its steps."""
    with _RULE_LOCK:
        for builder in builders:
            try:
                rule = builder(expr, variable)
            except Exception:
                continue
            if rule is None:
                continue
            candidates = rule.alternatives if isinstance(rule, AlternativeRule) else (rule,)
            for candidate in candidates:
                try:
                    answer = candidate.eval()
                    if answer.has(Integral) or not equivalent_expressions(
                        answer.diff(variable), expr
                    ):
                        continue
                    steps = []
                    _render(candidate, steps, 0)
                    return answer, steps
                except Exception:
                    continue


def _derive_absolute_value(expr, variable):
    """Split a real integrand at its absolute-value breakpoints and join its primitives."""
    from solving.calculus.util import continuous_domain

    if not expr.has(Abs):
        return None
    real = Symbol(variable.name, real=True)
    folded = piecewise_fold(expr.xreplace({variable: real}).rewrite(Piecewise))
    if not isinstance(folded, Piecewise):
        return None
    pairs = sorted(folded.as_expr_set_pairs(S.Reals), key=lambda pair: pair[1].inf)
    if len(pairs) > 6 or not all(isinstance(domain, Interval) for _, domain in pairs):
        return None

    parts = []
    steps = []
    previous = None
    for integrand, domain in pairs:
        interior = Interval.open(domain.start, domain.end)
        lesson = _derive_rule(integrand, real)
        if lesson is None or not interior.is_subset(continuous_domain(integrand, real, S.Reals)):
            return None
        primitive, derivation = lesson
        condition = domain.as_relational(real)
        steps.append(
            {"key": "step_piecewise", "latex": latex(condition), "text": f"For {condition}"}
        )
        steps.extend(derivation)
        if previous is not None:
            point = domain.start
            offset = simplify(previous.subs(real, point) - primitive.subs(real, point))
            if offset.is_finite is not True:
                return None
            if offset != 0:
                steps.append(
                    _equation("step_piecewise_join", primitive + Symbol("C"), primitive + offset)
                )
                primitive += offset
        parts.append((primitive, condition))
        previous = primitive

    answer = Piecewise(*parts)
    if simplify(piecewise_fold(answer.diff(real) - folded)) != 0 or len(steps) > 80:
        return None
    steps.append(_equation("step_combine_cases", Integral(expr, variable), answer))
    return answer.xreplace({real: variable}), steps


def derive_antiderivative(expr, variable):
    """Return a checked primitive and a complete supported derivation."""
    if expr.count_ops() > 70:
        return None
    lesson = _derive_rule(expr, variable)
    if lesson is not None:
        return lesson
    try:
        return _derive_absolute_value(expr, variable)
    except (ValueError, TypeError, NotImplementedError):
        return None


METHOD_LIMIT = 4
METHOD_SECONDS = 3.0


def derive_methods(expr, variable, *, limit=METHOD_LIMIT, budget=METHOD_SECONDS):
    """Different checked derivations of ∫expr, the one derive_antiderivative gives first.

    Alternatives come from the Rubi tree, each way SymPy's rule tree offers, and
    integration by parts with each factor as u. Two derivations count as the same
    method when their steps are the same kinds of step.
    """
    import time

    if expr.count_ops() > 70:
        return []
    deadline = time.monotonic() + budget
    found, seen = [], set()

    def add(rule):
        if len(found) >= limit or time.monotonic() > deadline:
            return
        try:
            answer = rule.eval()
            if answer.has(Integral) or not equivalent_expressions(answer.diff(variable), expr):
                return
            steps = []
            _render(rule, steps, 0)
        except Exception:
            return
        signature = tuple(step["key"] for step in steps)
        if signature in seen:
            return
        seen.add(signature)
        found.append((answer, steps))

    with _RULE_LOCK:
        for builder in (rubi_rule, integral_steps):
            try:
                rule = builder(expr, variable)
            except Exception:
                continue
            if rule is None:
                continue
            for candidate in rule.alternatives if isinstance(rule, AlternativeRule) else (rule,):
                add(candidate)
        if expr.count_ops() <= 40:
            for rule in _parts_alternatives(expr, variable, deadline):
                add(rule)
    if not found:
        lesson = derive_antiderivative(expr, variable)
        if lesson is not None:
            found.append(lesson)
    return found


def _parts_alternatives(expr, variable, deadline):
    """Integration by parts with each factor of a product as u."""
    import time

    constant, product = expr.as_coeff_Mul()
    if not product.is_Mul or len(product.args) > 4:
        return
    for u in product.args:
        if time.monotonic() > deadline:
            return
        if not u.has(variable):
            continue
        dv = cancel(product / u)
        try:
            v_step = integral_steps(dv, variable)
            if v_step.contains_dont_know():
                continue
            v = v_step.eval()
            second = integral_steps(simplify(v * u.diff(variable)), variable)
            if second.contains_dont_know():
                continue
        except Exception:
            continue
        rule = PartsRule(product, variable, u, dv, v_step, second)
        if constant != 1:
            rule = ConstantTimesRule(expr, variable, constant, product, rule)
        yield rule


def derive_rubi_antiderivative(expr, variable):
    """Use only the ported families for the exact engine's unevaluated fallback."""
    if expr.count_ops() <= 70:
        return _derive_rule(expr, variable, (rubi_rule,))
    return None


def describe_teaching_steps(steps, labels):
    """Render the same rule steps in a plain-text history entry."""
    return [f"{labels[item['key']]}\n   {item['text']}" for item in steps if "text" in item]
