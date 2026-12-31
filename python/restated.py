"""The same integral in a form that can be calculated, worked out exactly.

1/(x - 10^16) from 10^16 + 1 to 10^16 + 2 is the logarithm of 2, but as ordinary numbers its
two limits are the same. Moved to 0, and stretched when the interval is tiny, it is
1/(t + 1) from 0 to 1. Decimals become fractions, because 0.878 as a float is not the
place where (x - 0.878)^4 is 0. And sin(x)^2/(1 + cos(x)) is 1 - cos(x) but for single points, which
no integral notices: written so, it has no holes.

The analysis and all engines work on the new form. The number and the exact value are the
same; the points of the report are written in x again.
"""

from __future__ import annotations

import contextlib

# The interval counts as far away when its distance from 0 is this many times its length,
FAR = 10**6
# and an endless one when it begins beyond this.
FAR_BEGINNING = 10**9


def restated(context: dict) -> tuple[dict, dict | None]:
    """(context to calculate with, how to go back); (context, None) when nothing changes."""
    if not str(context.get("lower") or "").strip() or not str(context.get("upper") or "").strip():
        return context, None
    from parser_utils import evaluate_symbolic_function, parse_input_to_solving

    from solving import Float, nsimplify, sstr

    try:
        expr = evaluate_symbolic_function(context["resolved_func"])
        ends = [parse_input_to_solving(context[key]) for key in ("lower", "upper")]
        exact = [nsimplify(e, rational=True) if e.has(Float) else e for e in (expr, *ends)]
        exact[1:] = [_shortest(end) for end in exact[1:]]
        plain = _without_holes(exact[0])
        move = _move(*exact[1:])
        if plain == expr and move is None and exact[1:] == ends:
            return context, None
        if move is None:
            changed = {"resolved_func": sstr(plain)}
            for key, end, given in zip(("lower", "upper"), exact[1:], ends, strict=True):
                if end != given:
                    changed[key] = sstr(end)
        else:
            plain, lower, upper = _moved(plain, *exact[1:], *move)
            changed = {"resolved_func": sstr(plain), "lower": sstr(lower), "upper": sstr(upper)}
        # Everything after this reads the text again.
        evaluate_symbolic_function(changed["resolved_func"])
    except Exception:
        return context, None
    back = {"context": context, "move": None if move is None else [sstr(part) for part in move]}
    if "original_func" in context:
        changed["original_func"] = changed["resolved_func"]
    return {**context, **changed}, back


def _shortest(end):
    """ln(2e) - ln(2) as 1 and sqrt(5 + 2 sqrt(6)) as sqrt(2) + sqrt(3), so that a limit that
    is a singular point is seen to be one."""
    from solving import Pow, simplify, sqrtdenest

    if end.is_Atom or not end.is_finite or end.count_ops() > 40:
        return end
    nested = any(part.base.has(Pow) for part in end.atoms(Pow) if not part.exp.is_Integer)
    if not nested and end.count_ops() < 4:
        return end
    form = sqrtdenest(simplify(end))
    return form if form.count_ops() < end.count_ops() or nested else end


def _move(a, b):
    """(start, scale) for x = start + scale*t, or None when the numbers are fine as they are."""
    from solving import Integer, oo

    finite = [end for end in (a, b) if end not in (oo, -oo)]
    if not finite or a == b:
        return None
    if len(finite) == 1:
        return (finite[0], Integer(1)) if bool(abs(finite[0]) > FAR_BEGINNING) else None
    width = abs(b - a)
    if not bool(max(abs(a), abs(b)) > FAR * width):
        return None
    start = a if bool(a < b) else b
    ordinary = bool(width > Integer(1) / 1000) and bool(width < 1000)
    return start, (Integer(1) if ordinary else width)


def _moved(expr, a, b, start, scale):
    from parser_utils import x_sym

    from solving import cancel, oo

    def end(value):
        return value if value in (oo, -oo) else ((value - start) / scale).expand()

    # The inner differences, such as 10^16 + t - 10^16, have to be worked out.
    new = expr.subs(x_sym, start + scale * x_sym)
    new = new.replace(lambda part: part.is_Add, lambda part: part.expand())
    new = scale * new
    return cancel(new) if new.is_rational_function(x_sym) else new, end(a), end(b)


def _without_holes(expr):
    """sin(u)^2/(1 + cos(u)) and the like without the common factor."""
    from parser_utils import x_sym

    from solving import Dummy, Pow, cancel, cos, sin

    for wave in expr.atoms(cos, sin):
        inside = wave.args[0]
        partner = (sin if isinstance(wave, cos) else cos)(inside)
        if not inside.has(x_sym) or not expr.has(partner):
            continue
        mark = Dummy("c")
        marked = expr.replace(
            lambda part, partner=partner: (
                isinstance(part, Pow)
                and part.base == partner
                and part.exp.is_Integer
                and part.exp > 1
                and part.exp % 2 == 0
            ),
            lambda part, mark=mark: (1 - mark**2) ** (part.exp / 2),
        ).xreplace({wave: mark})
        if marked.has(partner):
            continue
        below = marked.as_numer_denom()[1]
        if not any(below.subs(mark, value) == 0 for value in (1, -1)):
            continue
        with contextlib.suppress(Exception):
            shorter = cancel(marked)
            left = shorter.as_numer_denom()[1]
            if not any(left.subs(mark, value) == 0 for value in (1, -1)):
                return shorter.xreplace({mark: wave})
    return expr


def in_x(report: dict | None, back: dict | None) -> dict | None:
    """The report of the analysis with its points in x again."""
    if report is None or back is None or back["move"] is None:
        return report
    from parser_utils import parse_input_to_solving

    from solving import sstr

    start, scale = (parse_input_to_solving(part) for part in back["move"])
    points = []
    for point in report.get("points") or []:
        with contextlib.suppress(Exception):
            place = (start + scale * parse_input_to_solving(point["text"])).expand()
            point = {**point, "text": sstr(place), "x": float(place)}
        points.append(point)
    # The symmetry and the period belong to the other variable, and so do the gaps.
    kept = {"points": points, "gaps": [], "symmetry": None, "period": None, "periods": None}
    if report.get("gaps"):
        kept["undetermined"] = True
    return {**report, **kept}


def for_the_question(result: dict, back: dict | None) -> dict:
    """The result with the limits that were asked for."""
    if back is None:
        return result
    context = back["context"]
    texts = {"lower_text": context["lower"], "upper_text": context["upper"]}
    if "shown_func" in result:
        texts["shown_func"] = context["resolved_func"]
    return {**result, **{key: text for key, text in texts.items() if key in result}}


__all__ = ["for_the_question", "in_x", "restated"]
