"""What the solver worker calls: the engine's web_api, with a few additions.

An indefinite integral also gives its antiderivative as JavaScript and a fixed
rule the pieces it used, so that the page can draw them. Errors are cut to the
one line that fits under a formula.
"""

from __future__ import annotations

import math

import mpmath
import web_api
from exact_points import exact_points
from js_printer import NotDrawable, to_js
from parser_utils import SAFE_LOCALS

from solving import Abs, Symbol, lambdify, log
from solving.core.function import AppliedUndef
from solving.parsing.solving_parser import parse_expr

__all__ = ["exact_points"]

LIMIT_SECONDS = 20
# Points where the slope of an antiderivative is compared with the function.
_POINTS = [-7.3, -2.6, -1.37, -0.71, -0.23, 0.19, 0.58, 0.83, 1.29, 2.4, 6.7]


def _short(error: str) -> str:
    return error.removeprefix(web_api.ERROR_PREFIX).split("\n")[0].strip()


def start(request: dict) -> dict:
    """See web_api.start. The page's request has the four parts of an integral, and
    ``method`` and ``delta`` when it is not to be solved by Auto."""
    started = web_api.start({**request, "limit_seconds": LIMIT_SECONDS})
    for key in ("error", "timeout_error"):
        if started.get(key):
            started[key] = _short(started[key])
    return started


def _number(function, point):
    """The real value at a point, or None."""
    try:
        value = mpmath.mpmathify(function(point))
    except (ArithmeticError, ValueError, TypeError):
        return None
    real = mpmath.isfinite(value) and abs(mpmath.im(value)) <= 1e-12 * (1 + abs(value))
    return mpmath.re(value) if real else None


def _slope_fits(form, function, variable, *, everywhere: bool) -> bool:
    """Whether the form's slope is the function, at every point that can tell.

    With ``everywhere`` the form must also be real wherever the function is."""
    value = lambdify([variable], form, "mpmath")
    wanted = lambdify([variable], function, "mpmath")
    step, told = mpmath.mpf("1e-8"), False
    with mpmath.workdps(25):
        for point in map(mpmath.mpf, _POINTS):
            slope = _number(wanted, point)
            before, after = _number(value, point - step), _number(value, point + step)
            if slope is None:
                continue
            if before is None or after is None:
                if everywhere:
                    return False
                continue
            if abs((after - before) / (2 * step) - slope) > 1e-6 * (1 + abs(slope)):
                return False
            told = True
    return told


def antiderivative(function: str, display: str, variable: str) -> str | None:
    """The antiderivative with C = 0 as JavaScript in x, or None when it has no
    real form that can be drawn. ``function`` and ``display`` are the engine's text."""
    if not display.endswith("+ C"):
        return None
    try:
        letter = Symbol(variable, real=True)
        names = {**SAFE_LOCALS, variable: letter}
        form = parse_expr(display.removesuffix("+ C").strip(), local_dict=names)
        wanted = parse_expr(function.replace("^", "**"), local_dict=names)
        if form.atoms(AppliedUndef) or form.free_symbols - {letter}:
            return None
        # ln(x) is ln|x| for a real function, unless its square and the like occur.
        both_sides = form.replace(log, lambda *a: log(Abs(a[0])) / (log(a[1]) if a[1:] else 1))
        # A form that is right but not real everywhere is still drawn, with gaps.
        for candidate, everywhere in ((both_sides, True), (form, False)):
            if _slope_fits(candidate, wanted, letter, everywhere=everywhere):
                return to_js(candidate, variable)
        return None
    except (NotDrawable, ArithmeticError, SyntaxError, TypeError, ValueError, NameError):
        return None


def _shapes(plot) -> dict | None:
    """The rectangles, trapezoids or parabola pieces of a fixed rule."""
    if not plot or len(plot) < 5:
        return None
    polygons, (xs, ys, *_), note = plot[4]
    points = [[x, y] for x, y in zip(xs, ys, strict=True) if math.isfinite(x) and math.isfinite(y)]
    return {
        "polygons": [
            [[float(x), float(y)] for x, y in zip(*polygon, strict=True)] for polygon in polygons
        ],
        "points": points,
        "note": note,
    }


_shown: dict = {}
_build_summary = web_api.build_result_summary


def _noted_summary(record):
    """The summary as ever; the record is kept for _plain_answer."""
    _shown.clear()
    _shown.update(record or {})
    return _build_summary(record)


web_api.build_result_summary = _noted_summary


def _plain_answer(variable: str) -> str:
    """The exact answer of the last summary as plain text, for copying. What is
    displayed can be a rounded number, although an exact form was recognised."""
    text = str(_shown.get("raw") or "") if _shown.get("raw_type") in ("exact", "recognized") else ""
    if _shown.get("type") == "indefinite":
        text = str(_shown["display_value"])
        if not text.endswith("+ C"):
            return ""
    return web_api.swap_math(text, variable)


def _finished(result: dict, context: dict) -> dict:
    # The page draws the graph itself. This one can hold infinite limits, which
    # JSON does not know.
    result["shapes"] = _shapes(result.pop("plot", None))
    if result.get("error"):
        result["error"] = _short(result["error"])
    elif "model" in result:
        result["plain"] = _plain_answer(context.get("variable", "x"))
        indefinite = not context.get("lower") and not context.get("upper")
        variable = context.get("variable", "x")
        result["antiderivative"] = (
            antiderivative(
                web_api.swap_math(context["resolved_func"], variable), result["display"], variable
            )
            if indefinite
            else None
        )
    return result


def exact(context: dict, path: str) -> dict:
    return _finished(web_api.exact(context, path), context)


def fallback(context: dict, path: str, final: bool = False) -> dict:
    return _finished(web_api.fallback(context, path, final), context)


def numerical(context: dict, method: str) -> dict:
    return _finished(web_api.numerical(context, method), context)


def _duration(text: str) -> str:
    """0.000152541994 s as 0.153 ms."""
    try:
        seconds = float(text.removesuffix(" s"))
    except ValueError:
        return text
    return f"{seconds:.3g} s" if seconds >= 1 else f"{seconds * 1000:.3g} ms"


def compare(context: dict, path: str) -> dict:
    """The table of web_api.compare: the ten methods, or the engines for ``exact``."""
    table = web_api.compare(context, path)
    if table.get("error"):
        table["error"] = _short(table["error"])
    elif "rows" in table:
        column = table["columns"].index("Time")
        for row in table["rows"]:
            row[column] = _duration(row[column])
    return table


def methods() -> dict:
    return {
        "names": web_api.methods(),
        "fixed": sorted(web_api.FIXED),
        "descriptions": web_api.info.METHOD_INFO,
    }


def recognize(context: dict, candidate: dict):
    found = web_api.recognize(context, candidate)
    if found:
        found["plain"] = _plain_answer(context.get("variable", "x"))
    return found


def alternatives() -> list:
    return web_api.alternatives()


def labels() -> dict:
    return web_api.labels()
