"""Run one selected engine and reject candidates contradicted by the numerical check."""

from __future__ import annotations

import math
import time
from contextlib import suppress

import calculation
import verification
from fricas_engine import FriCASDiverges
from integration_engine import CalculationCancelled
from verification import real_number

SYMBOLIC_ENGINES = ("sympy", "rubi", "fricas", "giac")
# What antiderivative_difference returns when F tends to infinity at an end.
DIVERGES = "divergent"
ENGINE_NAMES = {
    "sympy": "SymPy",
    "rubi": "Rubi rules",
    "fricas": "FriCAS",
    "giac": "Giac",
}


def engine_available(engine: str) -> bool:
    """SymPy and the Rubi rules are part of the app; Giac and FriCAS need their runtimes."""
    if engine == "fricas":
        import fricas_session

        return fricas_session.fricas_command() is not None
    if engine == "giac":
        import giac_engine

        return giac_engine.giac_available()
    return engine in SYMBOLIC_ENGINES


def engine_result(engine: str, path: str, context: dict[str, str], *, timeout, cancel=None, **kw):
    """The chosen engine's answer for ``path``, checked (integral_dispatcher.run_single)."""
    import integral_dispatcher

    return integral_dispatcher.run_single(
        engine, path, context, timeout=timeout, cancel=cancel, **kw
    )


def _engine_answer(engine, path, context, *, timeout, cancel, analysis=None):
    try:
        if engine == "sympy":
            result = _sympy_result(path, context, timeout, cancel)
        else:
            form = globals()[_FORMS[engine]](path, context, timeout, cancel)
            result = None if form is None else _from_form(path, context, form)
            if result is not None and engine == "rubi" and not context["lower"]:
                result["teaching_steps"] = form.steps
    except CalculationCancelled:
        raise
    except TimeoutError:
        return _failure(engine, path, context, "timeout")
    except _NoFiniteValue:
        return _failure(engine, path, context, "no_form")
    except (_Diverges, FriCASDiverges):
        result = calculation.divergent_result(path, context)
        return {**result, "engine": engine, "engine_check": _check(path, context, result, cancel)}
    except Exception:
        if engine == "sympy":
            raise  # SymPy's errors (bad input, divergence) read as they do in Auto.
        return _failure(engine, path, context, "no_form")
    if result is None:
        return _failure(engine, path, context, "not_covered" if engine == "rubi" else "no_form")
    check = _check(path, context, result, cancel)
    unclear = [p for p in (analysis or {}).get("points") or [] if p["kind"] == "unclear"]
    if unclear and context["lower"] and check == "unchecked":
        check = "failed"  # See verification.settle.
    if check == "failed" and unclear and verification.runs_away(context, unclear, cancel):
        return {
            **calculation.divergent_result(path, context),
            "engine": engine,
            "engine_check": "unchecked",
        }
    if check == "failed":
        # Withheld from the result; the engine comparison still lists it.
        withheld = str(result["expr"] if path == "improper" else result.get("raw_result", ""))
        return {
            **_failure(engine, path, context, "check_failed"),
            "engine_check": check,
            "withheld": withheld,
        }
    return {**result, "engine": engine, "engine_check": check}


COMPARE_SECONDS = 6.0


def compare_engines(path, context, *, timeout=COMPARE_SECONDS, cancel=None, on_row=None) -> dict:
    """Every engine on one integral, each answer checked the same way.

    Returns ``{"rows": [...], "summary": text, "analysis": report}``. A row has
    the engine, its name, a verdict (verified, failed, unchecked, divergent,
    no_form, not_covered, timeout or unavailable), the answer as text (for a
    failed check, the answer that was withheld) and the time taken.
    """
    import integral_dispatcher

    analysis, results = integral_dispatcher.run_compare(
        path, context, timeout=timeout, cancel=cancel, on_row=on_row
    )
    rows = [_comparison_row(engine, path, result, seconds) for engine, result, seconds in results]
    return {"rows": rows, "summary": _agreement(path, context, rows), "analysis": analysis}


def _comparison_row(engine, path, result, seconds) -> dict:
    row = {"engine": engine, "name": ENGINE_NAMES[engine], "time": seconds, "value": None}
    failure = result.get("engine_failure")
    if failure == "check_failed":
        row.update(verdict="failed", result=result.get("withheld", ""))
        return row
    if failure:
        row.update(verdict=failure, result="", time=None if failure == "unavailable" else seconds)
        return row
    if "divergent" in (result.get("raw_type"), result.get("type")):
        verdict = "divergent (analysis)" if result.get("decided_by") == "analysis" else "divergent"
        row.update(verdict=verdict, result=calculation.DIVERGENT)
        return row
    if path == "improper":
        text = str(result.get("expr"))
        row["value"] = real_number(result["expr"]) if result.get("expr") is not None else None
    elif result.get("kind") == "indefinite":
        text = f"{result.get('raw_result', '')} + C"
    else:
        text = str(result.get("raw_result") or result.get("display_str", ""))
        row["value"] = result.get("numeric_value")
    verdict = {"passed": "verified"}.get(result.get("engine_check"), "unchecked")
    row.update(verdict=verdict, result=text.replace("**", "^"))
    return row


def _agreement(path, context, rows) -> str:
    verified = [row for row in rows if row["verdict"] == "verified"]
    names = [row["name"] for row in verified]
    if all(row["verdict"] in ("divergent (analysis)", "unavailable") for row in rows) and any(
        row["verdict"] == "divergent (analysis)" for row in rows
    ):
        return "The integral diverges."
    if any(row["verdict"] == "divergent" for row in rows):
        if verified or any(row["verdict"] == "unchecked" for row in rows):
            return "Conflicting results: finite answers and a divergence report. Check the limits."
        return "Divergence reported by an engine. No independent confirmation."
    if not verified and context.get("lower"):
        candidates = [
            row for row in rows if row["verdict"] == "unchecked" and row["value"] is not None
        ]
        if len(candidates) > 1:
            if all(
                math.isclose(row["value"], candidates[0]["value"], rel_tol=1e-10, abs_tol=1e-13)
                for row in candidates
            ):
                return f"{len(candidates)} engines agree numerically. Independent verification inconclusive."
            return "Conflicting numerical values. Independent verification inconclusive."
    if not verified:
        return "No engine gave an answer that passed the check."
    if len(verified) == 1:
        return f"Only {names[0]} gave an answer that passed the check."
    if path == "exact" and not context["lower"]:
        return (
            f"{len(verified)} engines give checked antiderivatives "
            f"({', '.join(names)}); they can differ by a constant."
        )
    values = [row["value"] for row in verified if row["value"] is not None]
    spread = max(values) - min(values) if values else 0.0
    if values and spread > 1e-9 * max(1.0, max(abs(v) for v in values)):
        return "The checked engines give different values: " + ", ".join(
            f"{row['name']} ≈ {row['value']:.12g}" for row in verified if row["value"] is not None
        )
    return f"{len(verified)} engines agree ({', '.join(names)})."


# Each engine's own answer.


def _sympy_result(path, context, timeout, cancel):
    out = calculation.exact_attempt(context, timeout=timeout, cancel=cancel)
    kind = out.get("type") if path == "improper" else out.get("raw_type")
    return out if kind in ("exact", "divergent") else None


class _NoFiniteValue(Exception):
    """The Rubi rules gave F(x), but F has no finite value at an end."""


class _Diverges(Exception):
    """The Rubi rules' F(x) tends to infinity at an end: the integral diverges."""


class _Lesson(str):
    """An antiderivative from the Rubi rules, carrying its derivation."""

    steps: list


def _rubi_form(path, context, timeout, cancel):
    from symbolic_service import BESIDE, run_isolated

    if "_reference" in context:
        run_isolated = BESIDE.run
    started = time.monotonic()
    # Before the real-root rewrite: the rules see the integrand as typed, and
    # the difference below reads odd roots on the interval's real branch.
    func = context["original_func"]
    lesson = run_isolated(calculation._derive_lesson, (func,), timeout, cancel)
    if lesson is None:
        return None
    text, steps = lesson
    if not context["lower"]:
        form = _Lesson(text)
        form.steps = steps
        return form
    remaining = None if timeout is None else timeout - (time.monotonic() - started)
    if remaining is not None and remaining <= 0:
        raise TimeoutError("The Rubi rules did not finish in time.")
    args = (text, context["lower"], context["upper"])
    value = run_isolated(antiderivative_difference, args, remaining, cancel)
    if value == DIVERGES:
        raise _Diverges
    if value is None:
        raise _NoFiniteValue
    return value


def _fricas_form(path, context, timeout, cancel):
    from fricas_engine import BUDGET_SECONDS, fricas_antiderivative, fricas_definite

    func = context["resolved_func"]
    if timeout is None:
        timeout = BUDGET_SECONDS
    if context["lower"]:
        return fricas_definite(func, context["lower"], context["upper"], cancel, timeout)
    return fricas_antiderivative(func, cancel, timeout, checked=False)


def _giac_form(path, context, timeout, cancel):
    from giac_engine import giac_integral
    from symbolic_service import run_isolated

    args = (context["original_func"], context["lower"], context["upper"], False)
    return run_isolated(giac_integral, args, timeout=timeout, cancel=cancel)


# By name, so tests can replace one engine.
_FORMS = {"rubi": "_rubi_form", "fricas": "_fricas_form", "giac": "_giac_form"}


def antiderivative_difference(form_text: str, lower_text: str, upper_text: str) -> str | None:
    """F(b) - F(a) on the real branch, with one-sided limits at infinite or singular ends.

    DIVERGES when F tends to infinity at an end (but not infinity minus
    infinity), None when an end has no finite real value otherwise. An F that
    jumps inside the interval gives a wrong difference here; the numerical
    check reports it.
    """
    from formatting import tidy_result
    from parser_utils import parse_input_to_solving, x_sym
    from real_roots import real_odd_roots

    from solving import limit, oo, sstr

    form = calculation._parse_answer(form_text)
    a, b = parse_input_to_solving(lower_text), parse_input_to_solving(upper_text)
    sign = 1
    if bool(a > b):
        a, b, sign = b, a, -1
    real = real_odd_roots(form, a, b)
    ends = []
    for end, side in ((b, "-"), (a, "+")):
        value = None
        if end.is_finite:
            with suppress(Exception):
                value = real.subs(x_sym, end)
        if not _finite_real(value):
            with suppress(Exception):
                value = limit(real, x_sym, end, side)
        if not _finite_real(value) and value not in (oo, -oo):
            return None
        ends.append(value)
    difference = ends[0] - ends[1]
    if any(end in (oo, -oo) for end in ends):
        return DIVERGES if difference in (oo, -oo) else None
    return sstr(tidy_result(sign * difference))


def _finite_real(value) -> bool:
    """Decided numerically: SymPy cannot always tell that a value such as Si(1) is real."""
    return (
        value is not None
        and not getattr(value, "free_symbols", True)
        and _real_number(value) is not None
    )


# Results in the shapes calculation.build_record reads.


def _from_form(path, context, form: str) -> dict:
    from formatting import format_result_for_display, pretty_math_str

    expr = calculation._parse_answer(str(form))
    if path == "improper":
        return {"type": "exact", "expr": expr, "numeric": None}
    if not context["lower"]:
        return {
            "kind": "indefinite",
            "shown_func": context["resolved_func"],
            "display_str": pretty_math_str(expr),
            "raw_result": str(form),
            "raw_type": "exact",
            "numeric_value": None,
            "closed_form": True,
        }
    return {
        "kind": "definite",
        "lower_text": context["lower"],
        "upper_text": context["upper"],
        "display_str": format_result_for_display(expr)["display"],
        "raw_result": str(form),
        "raw_type": "exact",
        "numeric_value": _real_number(expr),
        "numeric_err": None,
    }


def _failure(engine, path, context, failure) -> dict:
    if path == "improper":
        result = {"type": "unevaluated", "expr": None, "numeric": None}
    elif context["lower"]:
        result = {
            "kind": "definite",
            "lower_text": context["lower"],
            "upper_text": context["upper"],
            "display_str": calculation.NO_CLOSED_FORM,
            "raw_result": "",
            "raw_type": "unevaluated",
            "numeric_value": None,
            "numeric_err": None,
        }
    else:
        result = {
            "kind": "indefinite",
            "shown_func": context["resolved_func"],
            "display_str": calculation.NO_CLOSED_FORM,
            "raw_result": "",
            "raw_type": "unevaluated",
            "numeric_value": None,
            "closed_form": False,
        }
    return {**result, "engine": engine, "engine_failure": failure}


def _real_number(expr):
    return real_number(expr)


def _parsed(text):
    return verification.parsed(text)


def _check(path, context, result, cancel) -> str:
    if "_check_lock" in context:
        with context["_check_lock"]:
            return verification.verify(path, context, result, cancel)
    return verification.verify(path, context, result, cancel)


__all__ = [
    "DIVERGES",
    "ENGINE_NAMES",
    "SYMBOLIC_ENGINES",
    "antiderivative_difference",
    "compare_engines",
    "engine_available",
    "engine_result",
]
