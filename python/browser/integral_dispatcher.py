"""Browser dispatch. The page controls cancellation and worker deadlines.

This module stands in for the desktop's integral_dispatcher, which runs its engines in
processes beside each other. Here one worker does everything in turn."""

import contextlib
import math
import time

import calculation
import giac_engine
import integral_analysis
import verification
from integration_engine import CalculationCancelled, FriCASNotLoaded
from time_limits import time_limit

# A computer in the browser is slower than the desktop engine on the same one.
ANALYSIS_SECONDS = 4.0
# The derivation with steps gets this long before the calculator's own rules are asked,
# and no more than this part of the page's time limit, so that there is always an answer.
STEP_SECONDS = 8.0
STEP_SHARE = 0.4
# The same for a definite integral, where the derivation only decides who goes first.
LESSON_SECONDS = 1.5
# SymPy gets this long for a definite integral; then the number is shown and recognised.
SYMPY_SECONDS = 2.0
SUBSTITUTION_SECONDS = 10.0
# A second turn, when the first ran out and nobody else has an exact form. What the first
# has loaded and cached is there, so a slow phone gets what a fast one had at once.
SECOND_SYMPY_SECONDS = 4.0
RULE_SECONDS = 5.0
# FriCAS is asked last for an antiderivative, within what is left of the page's limit.
FRICAS_SECONDS = 4.0


def run_auto(path, context, *, timeout=None, cancel=None):
    import restated
    import rule_answers

    context, back = restated.restated(context)
    analysis = _analyze(context)
    result = calculation.analysis_decision(path, context, analysis)
    early = result is None and (rule_answers.wanted_first(context) or _without_steps(context))
    if early:
        result = own_answer(path, context)
    if result is None and not context["lower"]:
        result = _antiderivative(path, context, timeout, cancel, early)
    if result is None:
        result = _definite(path, context, timeout, cancel, early, analysis)
    result = verification.settle(path, context, result, analysis, cancel)
    result = _with_principal_value({**result, "analysis": analysis}, context)
    result["analysis"] = restated.in_x(analysis, back)
    return restated.for_the_question(result, back)


def _analyze(context):
    return integral_analysis.analyze(context, timeout=ANALYSIS_SECONDS)


def _with_principal_value(result, context):
    """A divergent integral also carries its principal value, where there is one."""
    if _divergent(result):
        from principal_value import principal_value

        # A failed optional computation cannot change the divergence verdict.
        with contextlib.suppress(Exception):
            result["principal_value"] = principal_value(context, result.get("analysis"))
    return result


def _nested_roots(context):
    """A root within a root: one substitution leaves a rational function."""
    from parser_utils import evaluate_symbolic_function
    from root_substitution import nested_roots

    with contextlib.suppress(Exception):
        return nested_roots(evaluate_symbolic_function(context["resolved_func"]))
    return False


def _without_steps(context):
    """A definite integral whose integrand no textbook rule integrates.

    SymPy can take all its time on such an integral, so the calculator's own
    rules are asked first. Not for nested roots, where a substitution answers at once.
    """
    if not context["lower"] or _nested_roots(context):
        return False
    try:
        with time_limit(LESSON_SECONDS):
            return calculation._derive_lesson(context["resolved_func"]) is None
    except Exception:
        return True
    return True  # Out of time.


def own_answer(path, context):
    """An answer from the calculator's own rules, or None."""
    import rule_answers

    found = None
    with time_limit(RULE_SECONDS):
        found = rule_answers.ask(context, timeout=None)
    if not found:
        return None
    if not context["lower"]:
        result = calculation.no_closed_form(context)
    else:
        error = None if found["rule"] == "_reciprocal_wave" else 0.0
        result = calculation.number_result(context, path, found["number"], error)
    if found["form"]:
        result = calculation._with_external_answer(path, result, found["form"], "rules")
    if found["rule"] == "_reciprocal_wave":
        result["display_str"] = found["form"]
    return {**result, "rule": found["rule"]}


def features(context: dict[str, str]) -> frozenset[str]:
    """What kind of integrand this is: rational, odd_root, radical, special."""
    from parser_utils import evaluate_symbolic_function, x_sym

    from solving import Function, Pow

    found = set()
    try:
        expr = evaluate_symbolic_function(context["resolved_func"])
    except Exception:
        return frozenset()
    if expr.is_rational_function(x_sym):
        found.add("rational")
        denominator = expr.as_numer_denom()[1].as_poly(x_sym)
        if denominator is not None and denominator.degree() >= 6:
            found.add("large_denominator")
    for power in expr.atoms(Pow):
        if power.base.has(x_sym) and not power.exp.is_Integer:
            found.add("radical")
            if power.exp.is_Rational and power.exp.q % 2:
                found.add("odd_root")
    elementary = {"exp", "log", "sin", "cos", "tan", "cot", "sec", "csc", "asin", "acos"}
    elementary |= {"atan", "acot", "sinh", "cosh", "tanh", "coth", "asinh", "acosh"}
    elementary |= {"atanh", "Abs", "sign", "Piecewise", "Heaviside"}
    if any(type(f).__name__ not in elementary for f in expr.atoms(Function)):
        found.add("special")
    return frozenset(found)


def _lesson_seconds(context):
    limit = context.get("limit_seconds")
    return min(STEP_SECONDS, STEP_SHARE * limit) if limit else STEP_SECONDS


def _antiderivative(path, context, timeout, cancel, asked):
    kinds = features(context)
    # Like desktop Auto, give SymPy a short first pass, before the lesson for
    # special functions and after it otherwise. Keep Giac's real logarithms
    # for high-degree denominators, which cost more than a browser time slice.
    special = "special" in kinds and not asked
    quick = "large_denominator" not in kinds

    def symbolic():
        out = calculation.exact_attempt(context, timeout=timeout, cancel=cancel)
        if out.get("raw_type") == "exact" and _trusted(context, out["raw_result"]):
            return out
        return None

    if context.get("only_fricas"):
        # The second call, with FriCAS loaded: everything before it had no answer.
        if result := _fricas_primitive(context):
            return {**result, "lesson_pending": context["lesson_pending"]}
        return symbolic() or calculation.no_closed_form(context)

    first = None
    completed = False

    def first_pass():
        nonlocal first, completed
        with time_limit(1.0):
            first = symbolic()
            completed = True
            # Keep a verified special-function form as a fallback while looking
            # for an elementary real answer from the rule engine or Giac.
            if first:
                from solving import I, hyper, meijerg

                if not calculation._parse_answer(first["raw_result"]).has(I, hyper, meijerg):
                    return first
        return None

    if special and (result := first_pass()):
        return result
    with time_limit(_lesson_seconds(context)) as limit:
        if result := _teaching(context):
            return result
    # Giac needs only a moment. The page asks for the derivation again after the answer.
    if limit.reached and (result := _giac_primitive(context)):
        return {**result, "lesson_pending": True}
    if not special and quick and not limit.reached and (result := first_pass()):
        return result
    if not asked and (result := own_answer(path, context)):
        return result
    if not limit.reached and (result := _giac_primitive(context)):
        return result
    # Before SymPy's unlimited attempt: FriCAS decides whether there is an elementary answer.
    if first is None:
        try:
            result = _fricas_primitive(context)
        except FriCASNotLoaded as error:
            error.again = {"only_fricas": True, "lesson_pending": limit.reached}
            raise
        if result:
            return {**result, "lesson_pending": limit.reached}
    if limit.reached and (result := _teaching(context)):
        return result
    return (first if completed else symbolic()) or calculation.no_closed_form(context)


def _giac_primitive(context):
    form = giac_engine.giac_integrate(context)
    if not form:
        return None
    return calculation._with_external_answer(
        "exact", calculation.no_closed_form(context), form, "giac"
    )


def _fricas_primitive(context):
    import fricas_engine

    left = context.get("ends_at", math.inf) - time.monotonic()
    if left < 0.5:
        return None
    form = fricas_engine.fricas_integrate(context, timeout=min(FRICAS_SECONDS, left))
    if not form:
        return None
    return calculation._with_external_answer(
        "exact", calculation.no_closed_form(context), form, "fricas"
    )


def _giac_value(path, context, result):
    """The numerical result completed with Giac's exact value, or None."""
    from formatting import KNOWN_VALUES, is_complicated

    form = giac_engine.giac_integrate(context)
    if not form or is_complicated(calculation._parse_answer(form), KNOWN_VALUES):
        return None  # The page may still recognise the number as something shorter.
    if verification.agrees_with_number(path, result, form, context):
        return calculation._with_external_answer(path, result, form, "giac")
    return None


def _definite(path, context, timeout, cancel, asked, analysis):
    def exact_or_number():
        out = calculation.exact_attempt(context, timeout=timeout, cancel=cancel)
        if _divergent(out) and analysis and analysis.get("convergence") == "convergent":
            # SymPy can say nan for an integral that converges; a number must back that.
            with contextlib.suppress(ValueError):
                out = calculation.numerical_fallback_result(context, path, cancel=cancel)
        return calculation.finish_exact(path, context, out, cancel=cancel), out.get("unchecked")

    failure, result, unchecked = None, None, False
    # The substitution is sure to answer, and no other engine does. On a slow phone it
    # takes more than SymPy's first turn.
    with time_limit(SUBSTITUTION_SECONDS if _nested_roots(context) else SYMPY_SECONDS):
        try:
            result, unchecked = exact_or_number()
        except ValueError as error:
            failure = error
    unevaluated = result is None or result.get("raw_type", result.get("type")) == "unevaluated"
    # A verified Giac form precedes the fallback rules except on real odd roots.
    tried_giac = result is not None and unevaluated and "odd_root" not in features(context)
    if tried_giac and (found := _giac_value(path, context, result)):
        return found
    if (unevaluated or unchecked) and not asked:
        found = own_answer(path, context)
        if found is not None and (result is None or found.get("exact_source")):
            return found
    if result is None and failure is None:
        with contextlib.suppress(ValueError), time_limit(SECOND_SYMPY_SECONDS):
            result, unchecked = exact_or_number()
    if result is None and failure is None:
        # SymPy ran out of time. The page tries to recognise this number.
        result = calculation.numerical_fallback_result(context, path, cancel=cancel)
    if result is None:
        raise failure
    if result.get("raw_type", result.get("type")) == "unevaluated":
        return result if tried_giac else _giac_value(path, context, result) or result
    if calculation.hard_to_read(path, result):
        return _real_form(path, context, result, cancel)
    return result


def _real_form(path, context, result, cancel):
    """A real value that SymPy wrote with i or a Meijer function, as a known constant when it is one."""
    from value_recognition import _identify

    try:
        number = calculation.numerical_fallback_result(context, path, cancel=cancel)
    except ValueError:
        return result
    if found := _giac_value(path, context, number):
        return found
    value = number["numeric"][0] if path == "improper" else number["numeric_value"]
    try:
        form = _identify(context["resolved_func"], context["lower"], context["upper"], value)
    except Exception:
        form = None
    return {**number, "recognized": form} if form else result


def _teaching(context):
    from formatting import pretty_math_str

    func = context["resolved_func"]
    try:
        lesson = calculation._derive_lesson(func)
    except CalculationCancelled:
        raise
    except Exception:
        lesson = None
    # The derivation is checked as it is built; odd roots are checked on their real branch.
    if lesson is None or not calculation._real_branch_ok(func, lesson[0]):
        return None
    text, steps = lesson
    return {
        "kind": "indefinite",
        "shown_func": func,
        "display_str": pretty_math_str(calculation._parse_answer(text)),
        "raw_result": text,
        "raw_type": "exact",
        "numeric_value": None,
        "closed_form": True,
        "teaching_steps": steps,
    }


def _trusted(context, form_text: str) -> bool:
    """An antiderivative passes the shared check; one that cannot be checked
    passes only when no odd root makes its real branch doubtful."""
    verdict = verification.verify(
        "exact", context, {"kind": "indefinite", "raw_result": str(form_text)}
    )
    if verdict == "unchecked":
        return calculation._real_branch_ok(context["resolved_func"], str(form_text))
    return verdict == "passed"


_ANALYZE = object()


def run_single(
    engine, path, context, *, timeout, cancel=None, analysis=_ANALYZE, principal=True
) -> dict:
    """A plan of one stage, the engine the user chose: its verified answer or why it has none."""
    import engine_choice

    if not engine_choice.engine_available(engine):
        return engine_choice._failure(engine, path, context, "unavailable")
    import restated

    context, back = restated.restated(context)
    if analysis is _ANALYZE:
        analysis = _analyze(context)
    decided = calculation.analysis_decision(path, context, analysis)
    if decided is not None and _divergent(decided):
        # A pole in the interval: no engine's F(b) − F(a) may stand for this integral.
        result = {
            **decided,
            "engine": engine,
            "engine_check": "unchecked",
            "decided_by": "analysis",
        }
    else:
        result = engine_choice._engine_answer(
            engine, path, context, timeout=timeout, cancel=cancel, analysis=analysis
        )
    if analysis is not None:
        result["analysis"] = analysis
    if principal:
        result = _with_principal_value(result, context)
    if analysis is not None:
        result["analysis"] = restated.in_x(analysis, back)
    return restated.for_the_question(result, back)


def _divergent(result) -> bool:
    return result.get("raw_type", result.get("type")) == "divergent"


def run_compare(
    path, context, *, timeout, cancel=None, on_row=None
) -> tuple[dict, list[tuple[str, dict, float]]]:
    """Every engine after one shared analysis: (analysis, [(engine, result, seconds)])."""
    import engine_choice
    import restated

    context, back = restated.restated(context)
    analysis = _analyze(context)
    results = []
    for engine in engine_choice.SYMBOLIC_ENGINES:
        started = time.monotonic()
        result = run_single(
            engine,
            path,
            context,
            timeout=timeout,
            cancel=cancel,
            analysis=analysis,
            principal=False,
        )
        results.append((engine, result, time.monotonic() - started))
        if on_row:
            on_row(engine_choice._comparison_row(engine, path, *results[-1][1:]))
    return restated.in_x(analysis, back), results
