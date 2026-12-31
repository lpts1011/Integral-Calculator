"""Build rendered result summaries and symbolic integration steps."""

from __future__ import annotations

import contextlib
import math
from typing import Any

from definite_lessons import divergence, evaluated, jumps_of, split_at_signs
from formatting import display_number, explained_functions, is_unreadable
from integral_analysis import _pretty, analysis_lines
from lesson_rules import has_long_power
from parser_utils import evaluate_symbolic_function, parse_input_to_solving, x_sym
from real_roots import power_form, real_odd_roots
from symbolic_methods import indefinite_integral, real_antiderivative
from time_limits import time_limit

from solving.core.numbers import Float, Rational, oo
from solving.core.singleton import S
from solving.functions.elementary.exponential import log
from solving.functions.elementary.integers import ceiling
from solving.integrals.integrals import Integral
from solving.parsing.solving_parser import parse_expr
from solving.printing.latex import latex
from solving.printing.str import sstr
from solving.simplify.simplify import simplify

SYMBOLIC_RECORD_TYPES = {
    "definite",
    "indefinite",
    "improper",
}


def _short_number(value: float) -> str:
    """Three figures in LaTeX: 4.68e-10 as 4.68 times a power of ten."""
    digits, exponent, power = f"{value:.3g}".partition("e")
    return rf"{digits} \cdot 10^{{{int(power)}}}" if exponent else digits


def _is_unavailable(record: dict[str, Any]) -> bool:
    raw_type = str(record.get("raw_type", "")).lower()
    combined = f"{record.get('raw', '')} {record.get('display', '')}".lower()
    return (
        raw_type in ("unevaluated", "divergent")
        or "integral(" in str(record.get("raw", "")).lower()
        or "no closed-form" in combined
        or "divergent" in combined
    )


def _parse_expression(value: Any):
    if hasattr(value, "free_symbols") and hasattr(value, "evalf"):
        return value
    text = str(value).strip()
    if not text:
        raise ValueError("Empty expression")
    text = text.replace("π", "pi").replace("∞", "oo")
    if text.endswith("+ C"):
        text = text[:-3].rstrip()
    try:
        return evaluate_symbolic_function(text)
    except Exception:
        # Results the calculator produced may use special functions such as
        # fresnels or gamma, which the input parser deliberately rejects.
        return parse_expr(text)


def _numeric_value(record: dict[str, Any]) -> float | Float | None:
    record_type = str(record.get("type", ""))
    # A divergent record may retain an Integral for diagnostics. Evaluating
    # it again can produce a huge, spurious finite estimate.
    if record_type in ("indefinite", "comparison") or record.get("raw_type") == "divergent":
        return None

    candidates = [record.get("numeric_value")]
    if record_type in ("numerical", "improper", "definite"):
        candidates.append(record.get("raw"))

    for candidate in candidates:
        if candidate is None:
            continue
        try:
            if hasattr(candidate, "evalf"):
                number = display_number(candidate)
            elif isinstance(candidate, (int, float)):
                number = float(candidate)
            else:
                number = display_number(_parse_expression(candidate))
            if isinstance(number, Float) or math.isfinite(number):
                return number
        except Exception:
            continue
    return None


def _is_decimal(expr, value: float | Float) -> bool:
    """Whether the number that is shown is the exact value itself, as 0.25 is 1/4."""
    if expr is None or not expr.is_Rational or isinstance(value, Float):
        return False
    return Rational(f"{value:.12g}") == expr


def _number_latex(value: float | Float) -> str:
    if isinstance(value, Float):
        return rf"\approx {latex(value.evalf(12))}"
    digits, exponent, power = f"{value:.12g}".partition("e")
    return rf"\approx {digits}" + (rf" \cdot 10^{{{int(power)}}}" if exponent else "")


def build_result_summary(record: dict[str, Any] | None) -> dict[str, Any]:
    """Return a cheap, serializable summary for the result workspace."""
    if not record:
        return {
            "has_result": False,
            "exact": {"text_key": "no_result"},
            "result": {"text_key": "no_result"},
            "elapsed": None,
            "analysis": [],
            "steps": [],
            "hidden": ["result"],
            "steps_state": "hidden",
        }

    record_type = str(record.get("type", ""))
    unavailable = _is_unavailable(record)
    exact: dict[str, str]
    result: dict[str, str]
    numeric = _numeric_value(record)
    exact_expr = None

    if record_type in ("numerical", "comparison") or unavailable:
        exact = {"text_key": "not_available"}
    else:
        try:
            exact_expr = _parse_expression(record.get("raw"))
            if (
                record.get("raw_type") != "recognized"
                and numeric is not None
                and record.get("rule") != "_reciprocal_wave"
                and is_unreadable(exact_expr)
            ):
                exact = {"text_key": "exact_too_complex"}
            else:
                exact_latex = latex(exact_expr)
                if record_type == "indefinite":
                    exact_latex += r" + C"
                exact = {"latex": exact_latex}
                if names := explained_functions(exact_expr):
                    exact["explained"] = [f"function_{name}" for name in names]
        except Exception:
            exact = {"text": str(record.get("raw") or record.get("display", ""))}

    if record.get("by_symmetry"):
        exact["note_key"] = "symmetry_note"
    elif record.get("raw_type") == "recognized":
        exact["note_key"] = "recognized_note"
    elif record.get("unchecked") and record.get("raw_type") == "exact" and not record.get("engine"):
        exact.update(note_key="verification_inconclusive", note_class="warning")
    elif (source := record.get("exact_source")) in ("giac", "fricas", "rules"):
        exact["note_key"] = f"{source}_note"
    elif record.get("engine") and not record.get("engine_failure"):
        exact.update(_engine_note(record))

    if numeric is not None:
        result = {"latex": _number_latex(numeric)}
        estimate = record.get("error")
        if estimate is not None and math.isfinite(float(estimate)) and float(estimate) > 0:
            result["latex"] += rf" \quad (\pm {_short_number(float(estimate))})"
        if "latex" in exact and _is_decimal(exact_expr, numeric):
            result = {"latex": f"= {numeric:.12g}"}
        diagnostics = record.get("diagnostics") or {}
        if diagnostics:
            result["detail"] = (
                f"{diagnostics.get('method', record.get('method', ''))}; "
                f"{diagnostics.get('status', 'unknown')}; "
                f"{diagnostics.get('evaluations', 0)} evaluations; "
                f"{diagnostics.get('error_kind', 'estimated error')}"
                f"{_steps_used(record) if record.get('mode') == 'complex' else ''}"
            )
    elif record_type == "indefinite" and "latex" in exact:
        result = {"latex": rf"F(x) = {exact['latex']}"}
    elif record_type == "comparison":
        result = {"text_key": "comparison_complete"}
    elif record.get("raw_type") == "divergent":
        notes = ("note_key", "note_class", "engine")
        result = {"text_key": "divergent", **{k: exact.pop(k) for k in notes if k in exact}}
    elif unavailable:
        result = {"text_key": "not_available"}
    else:
        result = dict(exact)
    if record.get("exact_pending"):
        # Auto shows the number while it keeps looking for an exact form.
        exact = {"text_key": "exact_searching"}
    if failure := record.get("engine_failure"):
        # Complex mode asked one engine, and it gave nothing: say why, in both boxes.
        exact = {"text_key": f"engine_{failure}", "engine": _engine_name(record)}
        result = dict(exact)

    if record.get("engine_check") == "failed":
        exact = {"text_key": "not_available", **_engine_note(record)}
        result = {"text_key": "not_available"}

    elapsed = record.get("elapsed")
    try:
        elapsed = float(elapsed) if elapsed is not None else None
    except (TypeError, ValueError):
        elapsed = None

    summary = {
        "has_result": True,
        "exact": exact,
        "result": result,
        "elapsed": elapsed,
        "analysis": analysis_lines(record.get("analysis")),
        "steps": [],
        # Rows of the table that have nothing of their own to say.
        "hidden": _hidden_rows(record, exact, result, exact_expr),
        "steps_state": (
            "loading"
            if supports_symbolic_steps(record) or record.get("exact_pending")
            else "hidden"
        ),
    }
    if record_type == "indefinite" and exact_expr is not None and "latex" in exact:
        summary["analysis"] = [*summary["analysis"], *_where_it_holds(record, exact_expr)]
    if _has_principal_value(record):
        # Beside Divergent, never in place of it.
        summary["principal_value"] = {
            "latex": principal_value_latex(record["principal_value"]),
            "note_key": "principal_value_note",
        }
    return summary


# Between these limits an antiderivative is searched for jumps, and farther for slow waves.
_JUMP_WINDOW = 7
_MOST_WINDOW = 400


def _where_it_holds(record, primitive) -> list[dict[str, str]]:
    """What a reader has to know before F(b) − F(a) is used: jumps of F where the integrand
    is continuous, and logarithms of negative numbers."""
    lines = []
    with time_limit(1.5), contextlib.suppress(Exception):
        integrand = evaluate_symbolic_function(str(_integrand(record)))
        places = [
            point
            for point in _breaks(primitive, integrand)
            if integrand.subs(x_sym, point).is_finite is not False and _jumps_at(primitive, point)
        ]
        if places:
            shown = ", ".join(f"x = {_pretty(sstr(point))}" for point in places[:3])
            lines.append(
                f"This formula jumps at {shown}, where the integrand is continuous. It holds between "
                "two jumps. Across one, add the parts: F(b) − F(a) alone is wrong there."
            )
        if any(_negative_somewhere(part.args[0], integrand) for part in primitive.atoms(log)):
            lines.append("Where the argument of a logarithm is negative, read ln(u) as ln|u|.")
    return [{"text": text, "class": "plain"} for text in lines]


def _breaks(primitive, integrand) -> list:
    """Points where F may jump: poles of tan and the like, zeros of g in sign(g) and |g|,
    zeros of every denominator, and the steps of floor(g)."""
    from integral_analysis import common_period
    from numeric_methods import find_symbolic_singularities

    from solving import Abs, Pow, atan, floor, pi, sin

    period = common_period(integrand)
    reach = _JUMP_WINDOW if period is None else max(_JUMP_WINDOW, 1.1 * float(period))
    reach = min(reach, _MOST_WINDOW)
    end = ceiling(reach)
    found = list(jumps_of(primitive, x_sym, -end, end) or [])
    inner = [part.args[0] for part in primitive.atoms(atan)]
    inner += [1 / part.args[0] for part in primitive.atoms(Abs)]
    # (x^4 + x^2)^(3/2)/(3 x^3) and |sin(x)|/tan(x), where the integrand is continuous.
    inner += [
        1 / part.base for part in primitive.atoms(Pow) if part.exp.is_negative and part.has(x_sym)
    ]
    # sin(pi*g) is 0 where g is whole.
    inner += [1 / sin(pi * part.args[0]) for part in primitive.atoms(floor, ceiling)]
    for part in inner:
        with contextlib.suppress(Exception):
            found += find_symbolic_singularities(part, -reach, reach, symbolic=True)
    places: dict = {}
    for point in found:
        places.setdefault(round(float(point), 9), point)
    return [places[key] for key in sorted(places, key=lambda x: (abs(x), x))][:12]


def _jumps_at(primitive, point) -> bool:
    """Whether F has two different values beside the point, from 60 digits."""
    import own_precision

    mpmath = own_precision.context(60)
    try:
        function = own_precision.function(x_sym, primitive, 60)
        place = mpmath.mpf(str(point.evalf(60)))
        left, right = (function(place + side * mpmath.mpf(10) ** -25) for side in (-1, 1))
        return bool(abs(right - left) > mpmath.mpf(10) ** -9 * (1 + abs(left)))
    except Exception:
        return False


def _negative_somewhere(argument, integrand) -> bool:
    for place in ("-7.3", "-3.1", "-1.2", "-0.4", "0.3", "0.8", "1.7", "3.6", "8.2"):
        values = [form.subs(x_sym, Float(place)).evalf() for form in (argument, integrand)]
        if values[0].is_negative and values[1].is_real:
            return True
    return False


def _hidden_rows(record, exact, result, exact_expr) -> list[str]:
    if exact.get("text_key") and exact.get("text_key") == result.get("text_key"):
        if len(exact) >= len(result):
            return ["result"]  # The first row has the note.
        return ["exact"]
    if "text_key" in exact and (
        record.get("raw_type") == "divergent"
        or str(record.get("type")) in ("numerical", "comparison")
    ):
        return ["exact"]  # There is no such value, or nobody looked for one.
    if "latex" in exact and (
        str(record.get("type")) == "indefinite" or getattr(exact_expr, "is_Integer", False)
    ):
        return ["result"]  # It would be the same again.
    return []


def _engine_name(record: dict[str, Any]) -> str:
    from engine_choice import ENGINE_NAMES

    return ENGINE_NAMES.get(str(record.get("engine")), str(record.get("engine")))


def _engine_note(record: dict[str, Any]) -> dict[str, str]:
    """Complex mode names the engine; a failed check is shown as a warning."""
    check = record.get("engine_check")
    if check == "failed":
        return {
            "note_key": "engine_check_failed",
            "engine": _engine_name(record),
            "note_class": "warning",
        }
    if record.get("decided_by") == "analysis":
        return {"note_key": "analysis_divergent_note", "engine": _engine_name(record)}
    if record.get("raw_type") == "divergent":
        return {"note_key": "engine_divergent", "engine": _engine_name(record)}
    if check == "unchecked":
        return {"note_key": "engine_check_unavailable", "engine": _engine_name(record)}
    return {"note_key": "engine_note", "engine": _engine_name(record), "note_class": "ok"}


def _steps_used(record: dict[str, Any]) -> str:
    """Complex mode's detail: the subintervals or samples used, over every piece of a split interval."""
    pieces = [
        (segment.get("diagnostics") or {}).get("parameters")
        for segment in record.get("segments") or []
    ] or [(record.get("diagnostics") or {}).get("parameters")]
    pieces = [piece for piece in pieces if isinstance(piece, dict)]
    if pieces and all("intervals" in piece for piece in pieces):
        n = sum(int(piece["intervals"]) for piece in pieces)
        steps = {f"{piece['step']:.6g}" for piece in pieces}
        return f"; n = {n}" + (f", Δx = {steps.pop()}" if len(steps) == 1 else "")
    if pieces and all("samples" in piece for piece in pieces):
        return f"; {sum(int(piece['samples']) for piece in pieces)} samples"
    return ""


def supports_symbolic_steps(record: dict[str, Any] | None) -> bool:
    if not record or str(record.get("type", "")) not in SYMBOLIC_RECORD_TYPES:
        return False
    if record.get("raw_type") == "divergent":
        return bool(record.get("lower") and record.get("upper"))
    return record.get("engine_check") != "failed" and not _is_unavailable(record)


def _has_principal_value(record: dict[str, Any]) -> bool:
    return record.get("raw_type") == "divergent" and bool(record.get("principal_value"))


def principal_value_latex(pv: dict[str, Any]) -> str:
    """0, log(2) or ≈ 0.04506123812: the recognised form, else the number to 10 figures."""
    if pv.get("raw"):
        with contextlib.suppress(Exception):
            return latex(_parse_expression(pv["raw"]))
    return rf"\approx {float(pv['value']):.10g}"


def _step(key: str, formula: str, detail_key: str | None = None) -> dict[str, str]:
    item = {"key": key, "latex": formula}
    if detail_key:
        item["detail_key"] = detail_key
    return item


def _matches_exact_result(record, value):
    """Use the original exact form if possible, with numeric checking for old history."""
    raw = record.get("raw")
    if raw is not None:
        expected = _parse_expression(raw)
        if expected.is_number and not expected.has(Float):
            from teaching_steps import equivalent_expressions

            with contextlib.suppress(Exception):
                size = abs(complex(expected.evalf(30))) or 1.0
                gap = abs(complex((value - expected).evalf(30, maxn=60))) / size
                if gap < 1e-25 or gap > 1e-9:
                    return gap < 1e-25
            return equivalent_expressions(value, expected)
    from step_explainer import ftc_matches_result

    return ftc_matches_result(record, value)


_DERIVE = object()


def _definite_steps(record, *, require_derivation=False, lesson=_DERIVE):
    from teaching_steps import derive_antiderivative

    func = record.get("resolved_func") or record.get("func", "")
    expr = evaluate_symbolic_function(str(func))
    displayed_expr = power_form(expr)
    lower = parse_input_to_solving(str(record.get("lower", "")))
    upper = parse_input_to_solving(str(record.get("upper", "")))
    if lesson is _DERIVE:
        lesson = derive_antiderivative(displayed_expr, x_sym)
    teaching = []
    if lesson is not None:
        candidate, steps = lesson
        candidate = _with_real_logarithms(candidate, lower, upper)
        real = real_odd_roots(candidate, lower, upper) if displayed_expr != expr else candidate
        singular = _infinite_inside(record, lower, upper)
        hi = simplify(real.subs(x_sym, upper))
        lo = simplify(real.subs(x_sym, lower))
        pieces = None
        if displayed_expr == expr or singular:
            low, high = sorted((lower, upper), key=_position)
            pieces = evaluated(real, displayed_expr, low, high, x_sym, singular, candidate)
            if pieces is not None and low != lower:
                pieces = _turned_around(pieces, displayed_expr, lower, upper)
        if pieces is not None and _matches_exact_result(record, pieces[0]):
            return [_definite_setup(displayed_expr, lower, upper), *steps, *pieces[1]]
        if all(value.is_finite is True for value in (hi, lo)) and _matches_exact_result(
            record, hi - lo
        ):
            shown = candidate
            upper_value, lower_value = hi, lo
            teaching = steps
    if not teaching:
        parts = split_at_signs(
            displayed_expr, lower, upper, x_sym, lambda f: derive_antiderivative(f, x_sym)
        )
        if parts is not None and _matches_exact_result(record, parts[0]):
            return [_definite_setup(displayed_expr, lower, upper), *parts[1]]
        if require_derivation:
            return []
        if record.get("antiderivative"):
            shown = antiderivative = evaluate_symbolic_function(record["antiderivative"])
        else:
            shown, antiderivative = real_antiderivative(str(func), lower, upper)
        if antiderivative.has(Integral):
            return []
        upper_value = simplify(antiderivative.subs(x_sym, upper))
        lower_value = simplify(antiderivative.subs(x_sym, lower))
    result = simplify(upper_value - lower_value)
    from step_explainer import ftc_matches_result

    if not ftc_matches_result(record, result) or result.is_finite is False:
        return []  # For example, the primitive jumps on the interval.
    return [
        _definite_setup(displayed_expr, lower, upper),
        *teaching,
        _step(
            "step_antiderivative",
            rf"F(x)={latex(shown)}",
            None if teaching else "derivation_unavailable",
        ),
        _step(
            "step_bounds",
            rf"F\!\left({latex(upper)}\right)-F\!\left({latex(lower)}\right)",
            "fundamental_theorem",
        ),
        _step("step_substitute", rf"{latex(upper_value)}-\left({latex(lower_value)}\right)"),
        _step("step_simplify", rf"= {latex(result)}"),
    ]


def _position(end) -> float:
    return float("inf") if end == oo else float("-inf") if end == -oo else float(end)


def _turned_around(pieces, expr, lower, upper):
    """The steps of the integral from the smaller to the larger limit, for the other one."""
    value, lines = pieces
    first = _step(
        "step_setup",
        rf"\int_{{{latex(lower)}}}^{{{latex(upper)}}} {latex(expr)}\,dx="
        rf"-\int_{{{latex(upper)}}}^{{{latex(lower)}}} {latex(expr)}\,dx",
    )
    last = _step("step_simplify", rf"-\left({latex(value)}\right)={latex(-value)}")
    return -value, [first, *lines, last]


def _infinite_inside(record, lower, upper) -> list:
    """The points inside the interval where the integrand is infinite and integrable."""
    points = (record.get("analysis") or {}).get("points") or []
    found = [parse_input_to_solving(p["text"]) for p in points if p.get("kind") == "integrable"]
    low, high = sorted((float(lower), float(upper)))
    return [point for point in found if low < float(point) < high]


def _with_real_logarithms(primitive, lower, upper):
    """log(x - 4) as log(4 - x) on [-3, 1]: the same slope, and no i*pi in both values."""
    if not (lower.is_finite and upper.is_finite):
        return primitive
    ends = lower, (lower + upper) / 2, upper

    def real(argument):
        values = [argument.subs(x_sym, end).evalf() for end in ends]
        return log(-argument if all(value.is_negative for value in values) else argument)

    return primitive.replace(log, real) if primitive.has(log) else primitive


def _definite_setup(expr, lower, upper):
    return _step("step_setup", rf"\int_{{{latex(lower)}}}^{{{latex(upper)}}} {latex(expr)}\,dx")


def _integrand(record):
    return record.get("resolved_func") or record.get("func", "")


def _proof(record):
    """A derivation that ends at a value found by its digits, or []."""
    builder = {"definite": _definite_steps, "improper": _improper_steps}.get(record.get("type"))
    steps = []
    with time_limit(QUICK_SECONDS), contextlib.suppress(Exception):
        if builder and (lesson := _quick_lesson(record)):
            steps = builder(record, require_derivation=True, lesson=lesson)
    return steps


def _quick_lesson(record):
    """A derivation without SymPy's own search, which the calculator's rules came before."""
    from teaching_steps import derive_quickly

    return derive_quickly(evaluate_symbolic_function(str(_integrand(record))), x_sym)


def _divergence_steps(record):
    """Why a divergent integral has no finite value."""
    from teaching_steps import derive_antiderivative

    expr = power_form(evaluate_symbolic_function(str(_integrand(record))))
    lower, upper = (parse_input_to_solving(str(record[end])) for end in ("lower", "upper"))
    points = (record.get("analysis") or {}).get("points") or []
    poles = [parse_input_to_solving(p["text"]) for p in points if p.get("kind") == "pole"]
    if not poles:  # An older record without its analysis.
        ends = [end for end in (lower, upper) if end not in (oo, -oo)]
        poles = [end for end in ends if expr.subs(x_sym, end).is_finite is not True]
    return divergence(expr, lower, upper, x_sym, poles, lambda f: derive_antiderivative(f, x_sym))


def _indefinite_steps(record, *, require_derivation=False, lesson=_DERIVE):
    from teaching_steps import derive_antiderivative, equivalent_expressions, is_answer

    func = record.get("resolved_func") or record.get("func", "")
    expr = evaluate_symbolic_function(str(func))
    antiderivative = (
        _parse_expression(record["raw"]) if record.get("raw") else indefinite_integral(str(func))
    )
    if antiderivative.has(Integral):
        return []
    teaching = []
    cached = record.get("teaching_steps")
    if lesson is not _DERIVE:
        lesson = lesson and (lesson[0], list(lesson[1]))
    elif cached:
        # The calculation already derived this answer; its steps end at record["raw"].
        lesson = (antiderivative, list(cached))
    else:
        lesson = derive_antiderivative(expr, x_sym)
    if lesson is not None:
        candidate, steps = lesson
        if equivalent_expressions(candidate, antiderivative):
            difference = S.Zero
        else:
            difference = simplify(candidate - antiderivative)
        if difference.has(x_sym):
            from solving import Piecewise, Symbol, piecewise_fold

            if candidate.has(Piecewise):
                real = Symbol(x_sym.name, real=True)
                difference = simplify(
                    piecewise_fold(difference.xreplace({x_sym: real}).rewrite(Piecewise))
                )
        if (
            not difference.free_symbols
            and difference.is_real is True
            and difference.is_finite is True
        ):
            teaching = steps
            if difference != 0:
                equivalent = _step(
                    "step_equivalent_primitive",
                    rf"\left({latex(candidate)}\right)-\left({latex(antiderivative)}\right)={latex(difference)}",
                )
                equivalent["text"] = f"({candidate}) − ({antiderivative}) = {difference}"
                teaching.append(equivalent)
            elif candidate != antiderivative:
                equivalent = _step(
                    "step_rewrite_primitive", rf"{latex(candidate)}={latex(antiderivative)}"
                )
                equivalent["text"] = f"{candidate} = {antiderivative}"
                teaching.append(equivalent)
        elif is_answer(antiderivative, expr, x_sym):
            # Different logarithmic or inverse-trigonometric branches can have
            # different constants on different connected intervals.
            teaching = steps
            equivalent = _step(
                "step_compare_primitives",
                rf"\frac{{d}}{{dx}}\left[\left({latex(candidate)}\right)-"
                rf"\left({latex(antiderivative)}\right)\right]=0",
            )
            equivalent["text"] = (
                "Both antiderivatives have the same derivative on each common interval."
            )
            teaching.append(equivalent)
    if require_derivation and not teaching:
        return []
    setup = _step("step_setup", rf"\int {latex(expr)}\,dx")
    if teaching and teaching[-1]["key"] not in _STEPS_NOT_ENDING_AT_THE_ANSWER:
        # The derivation's last line already reads "integral = answer".
        final = {**teaching[-1], "latex": teaching[-1]["latex"] + " + C"}
        if "text" in final:
            final["text"] += " + C"
        return [setup, *teaching[:-1], final]
    return [
        setup,
        *teaching,
        _step(
            "step_antiderivative",
            rf"F(x) = {latex(antiderivative)} + C",
            None if teaching else "derivation_unavailable",
        ),
    ]


# Lines that compare two antiderivatives instead of ending at the shown one.
_STEPS_NOT_ENDING_AT_THE_ANSWER = ("step_equivalent_primitive", "step_compare_primitives")


def _continuous_on(expr, interval):
    from solving import S, erf, erfc, erfi, fresnelc, fresnels
    from solving.calculus.util import continuous_domain

    if expr.is_Add or expr.is_Mul or expr.func in (erf, erfc, erfi, fresnelc, fresnels):
        return all(_continuous_on(arg, interval) for arg in expr.args)
    return interval.is_subset(continuous_domain(expr, x_sym, S.Reals)) is True


def _improper_steps(record, *, require_derivation=False, lesson=_DERIVE):
    from teaching_steps import derive_antiderivative

    from solving import Interval, limit

    func = record.get("resolved_func") or record.get("func", "")
    expr = evaluate_symbolic_function(str(func))
    lower = parse_input_to_solving(str(record.get("lower", "")))
    upper = parse_input_to_solving(str(record.get("upper", "")))
    result = _parse_expression(record.get("raw"))
    setup = [
        _step("step_setup", rf"\int_{{{latex(lower)}}}^{{{latex(upper)}}} {latex(expr)}\,dx"),
        _step("step_improper_limit", _improper_limit_latex(expr, lower, upper)),
    ]
    if lesson is _DERIVE:
        lesson = derive_antiderivative(expr, x_sym)
    if lesson is not None:
        primitive, rules = lesson
        lo, hi = sorted((lower, upper))
        interval = Interval.open(lo, hi)
        try:
            # A single difference of limits is valid only on a continuous branch.
            if all(_continuous_on(f, interval) for f in (expr, primitive)):
                forward = lower == lo
                left_dir, right_dir = ("+", "-") if forward else ("-", "+")
                a = limit(primitive, x_sym, lower, dir=left_dir)
                b = limit(primitive, x_sym, upper, dir=right_dir)
                if (
                    a.is_finite is True
                    and b.is_finite is True
                    and _matches_exact_result(record, b - a)
                ):
                    upper_point = (
                        latex(upper) if upper in (oo, -oo) else f"{latex(upper)}^{{{right_dir}}}"
                    )
                    lower_point = (
                        latex(lower) if lower in (oo, -oo) else f"{latex(lower)}^{{{left_dir}}}"
                    )
                    evaluated = _step(
                        "step_evaluate_limits",
                        rf"\lim_{{x\to {upper_point}}}F(x)-\lim_{{x\to {lower_point}}}F(x)"
                        rf"={latex(b)}-\left({latex(a)}\right)",
                    )
                    evaluated["text"] = f"Upper limit of F minus lower limit of F = {b} − ({a})"
                    return [
                        *setup,
                        *rules,
                        _step("step_antiderivative", rf"F(x)={latex(primitive)}"),
                        evaluated,
                        _step("step_simplify", rf"={latex(result)}"),
                    ]
        except (ValueError, TypeError, NotImplementedError):
            pass
    parts = split_at_signs(expr, lower, upper, x_sym, lambda f: derive_antiderivative(f, x_sym))
    if parts is not None and _matches_exact_result(record, parts[0]):
        return [setup[0], *parts[1]]
    if require_derivation:
        return []
    return [*setup, _step("step_calculated_value", latex(result), "derivation_unavailable")]


def _improper_limit_latex(expr, lower, upper) -> str:
    """Write each infinite limit as a limit, whichever end and sign it has."""
    integrand = latex(expr)
    lower_infinite, upper_infinite = lower in (oo, -oo), upper in (oo, -oo)
    if lower_infinite and upper_infinite:
        return (
            rf"\lim_{{a\to{latex(lower)}}}\int_a^0 {integrand}\,dx"
            rf"+\lim_{{b\to{latex(upper)}}}\int_0^b {integrand}\,dx"
        )
    if lower_infinite:
        return rf"\lim_{{a\to{latex(lower)}}}\int_a^{{{latex(upper)}}} {integrand}\,dx"
    return rf"\lim_{{b\to{latex(upper)}}}\int_{{{latex(lower)}}}^b {integrand}\,dx"


def build_symbolic_steps(record: dict[str, Any]) -> list[dict[str, str]]:
    """Build human-readable formulas for records with a symbolic result."""
    if not supports_symbolic_steps(record):
        return []
    record_type = str(record.get("type", ""))
    try:
        if record.get("raw_type") == "divergent":
            steps = _divergence_steps(record)
            return steps or (_pv_steps(record) if _has_principal_value(record) else [])
        if record.get("by_symmetry"):
            return _symmetry_steps(record, "odd")
        if record.get("raw_type") == "recognized":
            if steps := _proof(record):
                return steps
            return [
                _step("step_recognized", latex(_parse_expression(record["raw"])), "recognized_note")
            ]
        sub = record.get("substitution")
        if sub:
            steps = [
                _step("step_substitution", sub["change"]),
                _step(
                    "step_transformed",
                    sub["integral"]
                    + "="
                    + sub["value"]
                    + (r" + C" if record_type == "indefinite" else ""),
                ),
            ]
            extra = sub.get("expansion")
            if extra:
                steps[1]["latex"] = sub["integral"]
                steps.append(_step("step_substitution", extra["change"]))
                steps.append(_step("step_simplify", extra["terms"] + "=" + sub["value"]))
            if record_type == "indefinite":
                steps.append(
                    _step("step_simplify", latex(_parse_expression(record["raw"])) + r" + C")
                )
            return steps
        builder = {
            "definite": _definite_steps,
            "indefinite": _indefinite_steps,
            "improper": _improper_steps,
        }[record_type]
        source = record.get("exact_source") or record.get("engine")
        if source == "rules":
            from rule_answers import METHODS

            # A textbook derivation, when there is one, says more than the rule's name.
            if not has_long_power(evaluate_symbolic_function(str(_integrand(record)))) and (
                steps := builder(record, require_derivation=True, lesson=_quick_lesson(record))
            ):
                return steps
            step = _step("step_rules", latex(_parse_expression(record["raw"])))
            if record_type == "indefinite":
                step["latex"] += r" + C"
            if method := METHODS.get(record.get("rule")):
                step["why"] = method
            return [step]
        if source in ("giac", "fricas"):
            return builder(record, require_derivation=True) or engine_step(record)
        return builder(record)
    except Exception:
        return []
    return []


def _pv_steps(record):
    """PV ∫ f dx: a symmetric gap around each pole, then the gap shrinks to 0."""
    func = record.get("resolved_func") or record.get("func", "")
    f = latex(power_form(evaluate_symbolic_function(str(func))))
    lower = parse_input_to_solving(str(record.get("lower", "")))
    upper = parse_input_to_solving(str(record.get("upper", "")))
    a, b = latex(lower), latex(upper)
    points = (record.get("analysis") or {}).get("points") or []
    poles = [parse_input_to_solving(p["text"]) for p in points if p.get("kind") == "pole"]
    ascending = bool(lower < upper)
    poles = sorted(poles, key=float, reverse=not ascending)
    near, far = ("-", "+") if ascending else ("+", "-")
    ends = [a]
    for pole in poles:
        c = latex(pole)
        ends.extend([rf"{c}{near}\varepsilon", rf"{c}{far}\varepsilon"])
    ends.append(b)
    pieces = "+".join(
        rf"\int_{{{ends[i]}}}^{{{ends[i + 1]}}} {f}\,dx" for i in range(0, len(ends), 2)
    )
    pv = rf"\operatorname{{PV}}\int_{{{a}}}^{{{b}}} {f}\,dx"
    return [
        _step("step_setup", rf"\int_{{{a}}}^{{{b}}} {f}\,dx"),
        _step("step_pv_definition", rf"{pv}=\lim_{{\varepsilon \to 0^{{+}}}}\left({pieces}\right)"),
        _step(
            "step_pv_result",
            pv
            + ("=" if record["principal_value"].get("raw") else "")
            + principal_value_latex(record["principal_value"]),
        ),
    ]


def _symmetry_steps(record, kind):
    """∫ from −a to a of an odd (0) or even (twice the right half) integrand."""
    func = record.get("resolved_func") or record.get("func", "")
    expr = power_form(evaluate_symbolic_function(str(func)))
    upper = parse_input_to_solving(str(record.get("upper", "")))
    lower = parse_input_to_solving(str(record.get("lower", "")))
    if lower != -upper or kind not in ("odd", "even"):
        return []
    from solving import Symbol

    t = Symbol("t")
    a, f = latex(upper), latex(expr)
    reflected = latex(expr.subs(x_sym, t))
    sign = "-" if kind == "odd" else ""
    steps = [
        _step("step_setup", rf"\int_{{{latex(lower)}}}^{{{a}}} {f}\,dx"),
        _step(
            "step_symmetry_check",
            rf"f(-x)={latex(expr.subs(x_sym, -x_sym))}={sign}f(x)",
        ),
        _step(
            "step_symmetry_split",
            rf"\int_{{{latex(lower)}}}^{{{a}}} f\,dx=\int_{{{latex(lower)}}}^{{0}} f\,dx"
            rf"+\int_{{0}}^{{{a}}} f\,dx",
        ),
        _step(
            "step_symmetry_reflect",
            rf"\int_{{{latex(lower)}}}^{{0}} f(x)\,dx={sign}\int_{{0}}^{{{a}}} {reflected}\,dt",
        ),
    ]
    if kind == "odd":
        steps.append(_step("step_symmetry_result", r"\int_{-a}^{a} f\,dx = 0"))
        return steps
    try:
        value = _parse_expression(record.get("raw"))
    except Exception:
        return []
    steps.append(_step("step_symmetry_result", rf"2\int_{{0}}^{{{a}}} {f}\,dx={latex(value)}"))
    return steps


NUMERIC_PANELS = 200
QUICK_SECONDS = 2.0  # For an answer that already has the name of its rule.
STEP_SECONDS = 8.0  # For one derivation; without it a hard integral would never show any.


def _numeric_steps(record):
    """The composite Simpson rule with NUMERIC_PANELS subintervals, beside the exact value."""
    from numeric_methods import build_numeric_callable

    import calengine as np

    func = record.get("resolved_func") or record.get("func", "")
    expr = evaluate_symbolic_function(str(func))
    lower = parse_input_to_solving(str(record.get("lower", "")))
    upper = parse_input_to_solving(str(record.get("upper", "")))
    a, b = float(lower), float(upper)
    if not (math.isfinite(a) and math.isfinite(b)) or a == b:
        return []
    n = NUMERIC_PANELS
    nodes = np.linspace(a, b, n + 1)
    values = np.asarray(build_numeric_callable(expr)(nodes), dtype=float).reshape(-1)
    if values.shape[0] != n + 1 or not np.all(np.isfinite(values)):
        return []
    h = (b - a) / n
    estimate = (
        h / 3 * (values[0] + values[-1] + 4 * values[1:-1:2].sum() + 2 * values[2:-1:2].sum())
    )
    steps = [
        _step(
            "step_numeric_rule",
            rf"S_{{{n}}}=\frac{{h}}{{3}}\left[f(x_0)+4f(x_1)+2f(x_2)+\cdots+f(x_{{{n}}})\right],"
            rf"\quad h=\frac{{{latex(upper)}-\left({latex(lower)}\right)}}{{{n}}}",
        ),
        _step("step_numeric_value", rf"S_{{{n}}}\approx {float(estimate):.12g}"),
    ]
    exact = _numeric_value(record)
    if exact is not None:
        steps.append(
            _step(
                "step_numeric_error",
                rf"\left|S_{{{n}}}-I\right|\approx {abs(float(estimate) - float(exact)):.3g}",
            )
        )
    return steps


METHOD_COUNT = 5


def engine_step(record):
    """The answer of Giac or FriCAS where there is no derivation."""
    return [
        _step(
            f"step_{record['exact_source']}",
            latex(_parse_expression(record["raw"])),
            "external_derivation_unavailable",
        )
    ]


def build_methods(
    record: dict[str, Any] | None,
    *,
    alternatives=True,
    primary=None,
    seconds=None,
    on_timeout=None,
) -> list[dict[str, Any]]:
    """Every way shown to reach the result, each ``{"label", "steps"}``, explained.

    The first is the derivation ``build_symbolic_steps`` gives. Then come other
    checked derivations, the symmetry argument when it applies, and a numerical
    approximation for a definite integral over a finite interval. ``seconds`` is what
    the first derivation may take instead of STEP_SECONDS; ``on_timeout`` is called when
    it was not enough. ``primary`` is that derivation when it is known already.
    """
    from step_explanations import explain_steps, method_label

    if not supports_symbolic_steps(record):
        return []
    if primary is None:
        primary = []
        quick = record is not None and (
            record.get("exact_source") == "rules" or record.get("raw_type") == "recognized"
        )
        budget = STEP_SECONDS if seconds is None else seconds
        with time_limit(min(budget, QUICK_SECONDS) if quick else budget) as limit:
            primary = build_symbolic_steps(record)
        if limit.reached and not quick and on_timeout:
            on_timeout()
        if limit.reached and record.get("type") == "indefinite":
            with contextlib.suppress(Exception):
                by_engine = record.get("exact_source") in ("giac", "fricas")
                primary = (
                    engine_step(record) if by_engine else _indefinite_steps(record, lesson=None)
                )
    methods, seen = [], set()
    # A detour much longer than the shown derivation teaches little.
    longest = max(12, 2 * len(primary))

    def add(steps, label=None):
        if not steps or len(methods) >= METHOD_COUNT:
            return
        label = label or method_label(steps)
        signature = tuple(step["key"] for step in steps)
        for method in methods:
            # The same way twice. The one that names u and dv teaches more.
            if method["label"] == label and "step_parts" in signature:
                if all(step["key"] != "step_parts" for step in method["steps"]):
                    method["steps"] = explain_steps(steps)
                return
        if signature in seen or label in seen or (methods and len(steps) > longest):
            return
        seen.update((signature, label))
        methods.append({"label": label, "steps": explain_steps(steps)})

    if record.get("raw_type") == "divergent":
        add(primary, "Why it diverges" if primary[-1:] and _shows_divergence(primary) else None)
        if _has_principal_value(record):
            with contextlib.suppress(Exception):
                add(_pv_steps(record), "Principal value")
        return methods
    add(primary)
    if not primary or record.get("substitution") or record.get("raw_type") == "recognized":
        return methods
    record_type = str(record.get("type", ""))
    try:
        for lesson in _alternative_lessons(record) if alternatives else ():
            builder = {
                "definite": _definite_steps,
                "indefinite": _indefinite_steps,
                "improper": _improper_steps,
            }[record_type]
            add(builder(record, require_derivation=True, lesson=lesson))
    except Exception:
        pass
    analysis = record.get("analysis") or {}
    if record_type == "definite" and not record.get("by_symmetry"):
        symmetry = analysis.get("symmetry")
        if (symmetry == "odd" and analysis.get("zero_by_symmetry")) or (
            symmetry == "even" and analysis.get("convergence") == "convergent"
        ):
            with contextlib.suppress(Exception):
                add(_symmetry_steps(record, symmetry), "Symmetry")
    if record_type == "definite":
        with contextlib.suppress(Exception):
            add(_numeric_steps(record), "Numerical approximation")
    return methods


def _shows_divergence(steps):
    return any(step["key"] == "step_diverges" for step in steps)


def _alternative_lessons(record):
    from teaching_steps import derive_methods

    func = record.get("resolved_func") or record.get("func", "")
    expr = evaluate_symbolic_function(str(func))
    if str(record.get("type")) == "definite":
        expr = power_form(expr)
    return derive_methods(expr, x_sym)


__all__ = [
    "build_methods",
    "build_result_summary",
    "build_symbolic_steps",
    "engine_step",
    "supports_symbolic_steps",
]
