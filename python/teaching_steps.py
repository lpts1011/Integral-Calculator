"""Render supported rules from the manual integration tree."""

from solving import Integral, Piecewise, apart, latex, simplify
from solving.integrals.manualintegrate import (
    AddRule,
    AlternativeRule,
    AtomicRule,
    ConstantTimesRule,
    PartsRule,
    PowerRule,
    RewriteRule,
    URule,
    integral_steps,
)


def _equation(key, left, right):
    return {"key": key, "latex": f"{latex(left)}={latex(right)}", "text": f"{left} = {right}"}


def _render(rule, steps, depth):
    if depth > 8 or len(steps) >= 16:
        raise ValueError("Too many steps")
    x = rule.variable
    integral = Integral(rule.integrand, x)
    if isinstance(rule, AlternativeRule):
        _render(rule.alternatives[0], steps, depth + 1)
        return
    if isinstance(rule, URule):
        u = rule.u_var
        g = rule.u_func
        du = g.diff(x)
        steps.append(
            {
                "key": "step_substitution",
                "latex": rf"{latex(u)}={latex(g)},\quad d{latex(u)}=\left({latex(du)}\right)\,d{latex(x)}",
                "text": f"{u} = {g}, d{u} = ({du}) d{x}",
            }
        )
        steps.append(_equation("step_rewrite", integral, Integral(rule.substep.integrand, u)))
        _render(rule.substep, steps, depth + 1)
        steps.append(_equation("step_back_substitute", integral, rule.eval()))
        return
    if isinstance(rule, PartsRule) and rule.second_step is not None:
        v = rule.v_step.eval()
        steps.append(
            {
                "key": "step_parts",
                "latex": rf"u={latex(rule.u)},\quad dv=\left({latex(rule.dv)}\right)\,d{latex(x)}"
                rf",\quad du=\left({latex(rule.u.diff(x))}\right)\,d{latex(x)},\quad v={latex(v)}",
                "text": f"u = {rule.u}, dv = ({rule.dv}) d{x}, du = ({rule.u.diff(x)}) d{x}, v = {v}",
            }
        )
        _render(rule.v_step, steps, depth + 1)
        steps.append(
            _equation(
                "step_parts_formula", integral, rule.u * v - Integral(rule.second_step.integrand, x)
            )
        )
        _render(rule.second_step, steps, depth + 1)
        steps.append(_equation("step_simplify", integral, rule.eval()))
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
        key = "step_rewrite"
        if rule.rewritten.expand().is_Add and rule.integrand.is_rational_function(x):
            _, denominator = rule.integrand.as_numer_denom()
            if denominator.has(x) and apart(rule.integrand, x).expand() == rule.rewritten.expand():
                key = "step_partial_fractions"
        steps.append(_equation(key, integral, Integral(rule.rewritten, x)))
        _render(rule.substep, steps, depth + 1)
        return
    if isinstance(rule, AtomicRule):
        key = "step_power_rule" if isinstance(rule, PowerRule) else "step_standard_integral"
        value = rule.eval()
        if value.has(Integral, Piecewise):
            raise ValueError("Unsupported formula")
        steps.append(_equation(key, integral, value))
        return
    raise ValueError("Unsupported rule")


def derive_antiderivative(expr, variable):
    """Return a checked primitive and a complete supported derivation."""
    if expr.count_ops() > 30:
        return None
    try:
        rule = integral_steps(expr, variable)
        if rule.contains_dont_know():
            return None
        answer = rule.eval()
        if answer.has(Integral, Piecewise) or simplify(answer.diff(variable) - expr) != 0:
            return None
        steps = []
        _render(rule, steps, 0)
        if len(steps) > 16:
            return None
        return answer, steps
    except Exception:
        return None


def describe_teaching_steps(steps, labels):
    """Render the same rule steps in a plain-text history entry."""
    return [f"{labels[item['key']]}\n   {item['text']}" for item in steps if "text" in item]
