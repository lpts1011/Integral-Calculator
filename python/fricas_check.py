"""FriCAS's definite value, computed beside the main result and compared with it.

The main result never waits for this. ``definite_answer`` runs when the
calculation starts; ``compare`` turns its answer into what the FriCAS
verification box says once the shown result is known.
"""

import math

import fricas_session
from integration_engine import CalculationCancelled

DIGITS = 30
SAME = 1e-20


def definite_answer(context, cancel=None):
    """``{"form": text}``, ``{"state": "no_form"}`` or ``{"state": "timeout"}``.

    None when FriCAS is not available. Raises CalculationCancelled.
    """
    if fricas_session.fricas_command() is None:
        return None
    from fricas_engine import FriCASDiverges, fricas_definite

    func, lower, upper = context["resolved_func"], context["lower"], context["upper"]
    try:
        form = fricas_definite(func, lower, upper, cancel)
    except CalculationCancelled:
        raise
    except FriCASDiverges:
        return {"state": "diverges"}
    except TimeoutError:
        return {"state": "timeout"}
    except Exception:
        return {"state": "no_form"}
    if not form:
        return {"state": "no_form"}
    # The shown result's own number is that result evaluated, so FriCAS is
    # judged against an independent quadrature; without it a wrong shown value
    # could never be reported.
    import restated
    from symbolic_methods import numerical_fallback

    plain, _back = restated.restated(context)
    try:
        number, _error = numerical_fallback(
            plain["resolved_func"], plain["lower"], plain["upper"], cancel=cancel
        )
    except CalculationCancelled:
        raise
    except Exception:
        number = None
    if number is not None and not math.isfinite(number):
        number = None
    return {"form": form, "number": number}


def _parse(text):
    from solving.parsing.solving_parser import parse_expr

    return parse_expr(str(text))


def _value(expr):
    value = complex(expr.evalf(DIGITS))
    if not math.isfinite(value.real) or abs(value.imag) > 1e-12 * (1 + abs(value.real)):
        raise ValueError("not a real number")
    return value.real


def _digits(value):
    return f"{value:.12g}"


def compare(answer, record):
    """What the FriCAS verification box says about ``record`` given FriCAS's answer.

    The FriCAS value must first agree with the independent quadrature in
    ``answer["number"]`` (or, when that did not converge, with the record's
    number or the shown value); otherwise it is treated as no closed form.
    Values are then compared at 30 digits.
    """
    divergent = record.get("raw_type") == "divergent"
    if answer.get("state") == "diverges":
        if divergent:
            return {"state": "agrees_diverges"}
        shown = record.get("numeric_value") is not None or record.get("raw_type") in (
            "exact",
            "recognized",
        )
        return {"state": "says_diverges" if shown else "diverges"}
    if answer.get("state") == "no_form" and divergent:
        return {"state": "no_finite"}
    if "state" in answer:
        return {"state": answer["state"]}
    from verification import agrees_with_number

    from solving import latex, sstr

    shown = None
    if record.get("raw_type") in ("exact", "recognized") and str(record.get("raw") or ""):
        try:
            shown = _parse(record["raw"])
            shown_value = _value(shown)
        except Exception:
            shown = None
    number = answer.get("number")
    if number is None:
        number = record.get("numeric_value")
    if number is None and shown is not None:
        number = shown_value
    if number is None:
        return {"state": "no_form"}
    path = "improper" if record.get("type") == "improper" else "exact"
    result = {"numeric": (number, None)} if path == "improper" else {"numeric_value": number}
    try:
        form = _parse(answer["form"])
        value = _value(form)
    except Exception:
        return {"state": "no_form"}
    if not agrees_with_number(path, result, answer["form"]):
        return {"state": "no_form"}
    if shown is None:
        return {"state": "found", "latex": latex(form), "text": sstr(form)}
    if _same_high(form, shown):
        return {"state": "agrees", "latex": None if sstr(form) == sstr(shown) else latex(form)}
    return {
        "state": "differs",
        "latex": latex(form),
        "text": sstr(form),
        "fricas_value": _digits(value),
        "shown_value": _digits(shown_value),
    }


def _same_high(first, second):
    """Agreement at 30 significant digits (floats alone keep about 16)."""
    try:
        difference = abs((first - second).evalf(DIGITS))
        scale = max(1, abs(second.evalf(DIGITS)))
        return bool(difference <= SAME * scale)
    except Exception:
        return False
