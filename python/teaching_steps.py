"""Render supported rules from the manual integration tree."""

import re
from contextlib import contextmanager
from dataclasses import fields, replace
from threading import Lock
from time import monotonic

from antiderivative_rules import differentiates_back
from lesson_rules import (
    Change,
    SignedRoot,
    has_long_power,
    lesson_rule,
    render_lesson,
    tidy_derivative,
)
from rubi_teaching import RubiReduction, RubiRewrite, RubiSubstitution, rubi_rule
from time_limits import time_limit

from solving import (
    Abs,
    Basic,
    Dummy,
    Integral,
    Interval,
    Piecewise,
    Poly,
    Pow,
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
    sign,
    simplify,
    sin,
    sqrt,
    tan,
)
from solving.integrals import manualintegrate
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


def _prepared(rule, integrand, x, names):
    """The rule as it is shown: a new letter for every nested variable, and each part with
    the integrand that the line above it leaves (SymPy keeps an older one now and then).
    """
    if isinstance(rule, AlternativeRule):
        rule = rule.alternatives[0]
    if isinstance(rule, CyclicPartsRule):  # Its parts come without their variable.
        parts = [replace(part, variable=rule.variable) for part in rule.parts_rules]
        rule = replace(rule, parts_rules=parts)
    rule = _with_variable(rule, x, integrand)

    def part(child, given=None):
        given = _own_integrand(child).subs(child.variable, x) if given is None else given
        return _prepared(child, given, x, names)

    field = next((name for kind, name in _NEW_VARIABLE if isinstance(rule, kind)), None)
    if field:
        old = getattr(rule, field)
        letters = {"theta": ("theta", "phi", "psi"), "t": ("t", "s", "r")}.get(
            old.name, ("u", "v", "w", "p", "q")
        )
        name = next((name for name in letters if name not in names), old.name)
        new = Dummy(name, **old._assumptions_orig)
        changes = {field: new}
        if isinstance(rule, TrigSubstitutionRule):
            changes["func"] = rule.func.subs(old, new)
            changes["rewritten"] = below = rule.rewritten.subs(old, new)
        else:
            below = _own_integrand(rule.substep).subs(rule.substep.variable, new)
        if isinstance(rule, Change) and isinstance(rule.back, list):
            changes["back"] = [(a.subs(old, new), b) for a, b in rule.back]
        changes["substep"] = _prepared(rule.substep, below, new, names | {name})
        return replace(rule, **changes)
    if isinstance(rule, ConstantTimesRule):
        return replace(rule, substep=part(rule.substep, rule.other))
    if isinstance(rule, RewriteRule):
        return replace(rule, substep=part(rule.substep, rule.rewritten))
    if isinstance(rule, SignedRoot):
        return replace(rule, substep=part(rule.substep, rule.inner))
    if isinstance(rule, AddRule):
        return replace(rule, substeps=[part(*pair) for pair in _terms(rule)])
    if isinstance(rule, PartsRule):
        second = rule.second_step
        return replace(
            rule,
            v_step=part(rule.v_step, rule.dv),
            second_step=None if second is None else part(second),
        )
    if isinstance(rule, CyclicPartsRule):
        return replace(rule, parts_rules=[part(child) for child in rule.parts_rules])
    if isinstance(rule, PiecewiseRule):
        pieces = [(part(child), condition) for child, condition in rule.subfunctions]
        return replace(rule, subfunctions=pieces)
    if isinstance(rule, RubiReduction) and rule.tail is not None:
        return replace(rule, tail=part(rule.tail))
    if isinstance(rule, HeavisideRule):
        return replace(rule, substep=part(rule.substep))
    return rule


def _terms(rule):
    """The parts of a sum, each with its term; SymPy can hand on a part's older integrand."""
    terms = list(rule.integrand.as_ordered_terms())
    own = [_own_integrand(child).subs(child.variable, rule.variable) for child in rule.substeps]
    if len(terms) != len(own):
        return [(child, None) for child in rule.substeps]
    spare = [term for term in terms if term not in own]
    return [
        (child, given if given in terms else spare.pop(0) if spare else None)
        for child, given in zip(rule.substeps, own, strict=True)
    ]


def _own_integrand(rule):
    """The integrand of a rule; SymPy leaves a part out or in the wrong letter at times."""
    if isinstance(rule, AlternativeRule):
        return _own_integrand(rule.alternatives[0])
    if rule.integrand is None and isinstance(rule, PartsRule):
        return rule.u * rule.dv
    if isinstance(rule, URule) and rule.integrand.has(rule.u_var):
        inner = _own_integrand(rule.substep).subs(rule.u_var, rule.u_func)
        return cancel(inner * rule.u_func.diff(rule.variable))
    return rule.integrand


_NEW_VARIABLE = ((URule, "u_var"), (Change, "u"), (TrigSubstitutionRule, "theta"))


def _with_variable(rule, x, integrand):
    """``rule`` in the variable x; the rules inside it are left as they are."""
    old, changed = rule.variable, {"integrand": integrand, "variable": x}
    if old == x:
        return replace(rule, integrand=integrand)

    def in_x(value):
        if isinstance(value, Basic):
            return value.subs(old, x)
        if isinstance(value, (list, tuple)):
            return type(value)(in_x(part) for part in value)
        return value

    for field in fields(rule):
        if field.name not in changed:
            changed[field.name] = in_x(getattr(rule, field.name))
    return replace(rule, **changed)


def _shown_steps(rule, expr, variable):
    """The lines for ``rule``, or the exception that says it cannot be shown."""
    steps = []
    _render(_prepared(rule, expr, variable, frozenset({variable.name})), steps, 0)
    return [step | {"why": _spelled(step["why"])} if "why" in step else step for step in steps]


def _spelled(text):
    """A sentence with the letters of the page: u for the dummy _u, θ for theta."""
    text = re.sub(r"\b(d?)_([a-z]+)", r"\1\2", text)
    return re.sub(
        r"\b(d?)(theta|phi|psi)\b",
        lambda m: m[1] + {"theta": "θ", "phi": "φ", "psi": "ψ"}[m[2]],
        text,
    )


def _in_the_new_letter(new):
    return {"why": f"The same integral, written in {new} alone."}


def _back_again(new, meaning):
    return {"why": f"Put {_plain(meaning)} back in place of {new}."}


def _render(rule, steps, depth):
    if depth > 28 or len(steps) >= 80:
        raise ValueError("Too many steps")
    x = rule.variable
    integral = Integral(rule.integrand, x)
    if isinstance(rule, AlternativeRule):
        _render(rule.alternatives[0], steps, depth + 1)
        return
    if render_lesson(rule, steps, _render, depth):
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
        if depth and du == 1 and isinstance(rule.substep, AtomicRule):
            # x + 1 instead of x changes nothing in a formula; the substitution is not a step.
            power = isinstance(rule.substep, PowerRule)
            steps.append(
                _equation(
                    "step_power_rule" if power else "step_standard_integral", integral, rule.eval()
                )
                | {
                    "why": f"{'The power rule' if power else 'A standard integral'}, with "
                    f"{_plain(g)} in place of {_plain(x)}."
                }
            )
            return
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
        steps.append(
            _equation("step_rewrite", integral, Integral(rule.substep.integrand, u))
            | _in_the_new_letter(u)
        )
        _render(rule.substep, steps, depth + 1)
        steps.append(_equation("step_back_substitute", integral, rule.eval()) | _back_again(u, g))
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
        steps.append(
            _equation("step_rewrite", integral, Integral(rule.rewritten, theta))
            | _in_the_new_letter(theta)
        )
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
    du = tidy_derivative(rule.u, variable)
    # The usual letters, unless one of them is already the variable.
    a, b = ("p", "q") if variable.name in ("u", "v") else ("u", "v")
    steps.append(
        {
            "key": "step_parts",
            "latex": rf"{a}={latex(rule.u)},\quad d{b}=\left({latex(rule.dv)}\right)"
            rf"\,d{latex(variable)},\quad d{a}=\left({latex(du)}\right)\,d{latex(variable)}"
            rf",\quad {b}={latex(v)}",
            "text": f"{a} = {rule.u}, d{b} = ({rule.dv}) d{variable}, "
            f"d{a} = ({du}) d{variable}, {b} = {v}",
            "why": (
                f"Integration by parts, ∫{a} d{b} = {a}{b} − ∫{b} d{a}. Take {a} = "
                f"{_plain(rule.u)}, which differentiation turns into {_plain(du)}, and "
                f"d{b} = {_plain(rule.dv)} d{_plain(variable)}, which integrates to "
                f"{b} = {_plain(v)}."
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
    needed = {k for k, coef in enumerate(reversed(rule.coeffs)) if coef != 0}
    for n in range(len(terms) - 1, 1, -1):
        if n not in needed:
            continue
        needed |= {n - 2} | ({n - 1} if b != 0 else set())
        remainder = (n - 1) * a * terms[n - 2] + (2 * n - 1) * b * terms[n - 1] / 2
        steps.append(
            _equation(
                "step_reduce_radical",
                terms[n],
                (x ** (n - 1) * radical - remainder) / (n * c),
            )
        )
    if 1 in needed:
        needed |= {0} if b != 0 else set()
    if 0 in needed:
        base_rule = inverse_trig_rule(IntegralInfo(1 / radical, x), degenerate=False)
        _render(base_rule, steps, 0)
    if 1 in needed:
        steps.append(_equation("step_reduce_radical", terms[1], (radical - b * terms[0] / 2) / c))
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


def is_answer(answer, expr, variable):
    """Whether the derivative of ``answer`` is ``expr``: by numbers first, then by algebra."""
    if answer.has(Integral):
        return False
    if answer.free_symbols <= {variable} and differentiates_back(answer, expr):
        return True
    return equivalent_expressions(answer.diff(variable), expr)


_BUILDERS = (rubi_rule, lesson_rule, integral_steps)


@contextmanager
def _rule_builders():
    """One derivation at a time. SymPy counts the parts it has tried across calls, and
    would give up on e^x·sin(x) the second time.
    """
    with _RULE_LOCK:
        manualintegrate._integral_cache.clear()
        manualintegrate._parts_u_cache.clear()
        yield


def _derive_rule(expr, variable, builders=_BUILDERS):
    """Build and verify a rule tree before rendering its steps."""
    with _rule_builders():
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
                    if not is_answer(answer, expr, variable):
                        continue
                    return answer, _shown_steps(candidate, expr, variable)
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


def _on_the_positive_side(expr, variable):
    """√x + ∛x without the |x| and sign x of a real cube root: √x already needs x ≥ 0."""
    if any(p.base == variable and p.exp.is_Rational and p.exp.q % 2 == 0 for p in expr.atoms(Pow)):
        return expr.subs({Abs(variable): variable, sign(variable): 1})
    return expr


def derive_antiderivative(expr, variable):
    """Return a checked primitive and a complete supported derivation."""
    expr = _on_the_positive_side(expr, variable)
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
    if expr.count_ops() > 70 or has_long_power(expr):
        return []
    deadline = monotonic() + budget
    found, seen = [], set()

    def add(rule):
        if len(found) >= limit or monotonic() > deadline:
            return
        try:
            answer = rule.eval()
            if not is_answer(answer, expr, variable):
                return
            steps = _shown_steps(rule, expr, variable)
        except Exception:
            return
        signature = tuple(step["key"] for step in steps)
        if signature in seen:
            return
        seen.add(signature)
        found.append((answer, steps))

    with time_limit(budget), _rule_builders():
        for builder in _BUILDERS:
            try:
                rule = builder(expr, variable)
            except Exception:
                continue
            if rule is None:
                continue
            for candidate in rule.alternatives if isinstance(rule, AlternativeRule) else (rule,):
                add(candidate)
        if expr.count_ops() <= 40 and not expr.is_rational_function(variable):
            for rule in _parts_alternatives(expr, variable, deadline):
                add(rule)
    if not found:
        with time_limit(budget):
            lesson = derive_antiderivative(expr, variable)
            if lesson is not None:
                found.append(lesson)
    return found


def _parts_alternatives(expr, variable, deadline):
    """Integration by parts with each factor of a product as u."""
    constant, product = expr.as_coeff_Mul()
    if not product.is_Mul or len(product.args) > 4:
        return
    for u in product.args:
        if monotonic() > deadline:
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


def derive_quickly(expr, variable):
    """A derivation from the Rubi families and the course methods; SymPy only helps with
    short integrands, as its search can take long.
    """
    expr = _on_the_positive_side(expr, variable)
    if expr.count_ops() > 70:
        return None
    builders = _BUILDERS if expr.count_ops() <= 15 else (rubi_rule, lesson_rule)
    return _derive_rule(expr, variable, builders)


def derive_rubi_antiderivative(expr, variable):
    """Use only the ported families for the exact engine's unevaluated fallback."""
    if expr.count_ops() <= 70:
        return _derive_rule(expr, variable, (rubi_rule,))
    return None


def describe_teaching_steps(steps, labels):
    """Render the same rule steps in a plain-text history entry."""
    return [
        f"{labels[item['key']]}\n   {_readable(item['text'])}" for item in steps if "text" in item
    ]


def _readable(text):
    """ "Integral(2*_u**2, _u)" as "∫ 2*u^2 du"."""
    text = _spelled(text).replace("**", "^")
    while (start := text.find("Integral(")) >= 0:
        depth, end, comma = 1, start + 9, None
        while depth and end < len(text):
            depth += {"(": 1, ")": -1}.get(text[end], 0)
            if depth == 1 and text[end] == ",":
                comma = end
            end += 1
        if comma is None:
            break
        inside, variable = text[start + 9 : comma], text[comma + 1 : end - 1].strip()
        text = f"{text[:start]}∫ {inside} d{variable}{text[end:]}"
    return text
