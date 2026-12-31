"""The one scheduler every symbolic calculation goes through, without Qt.

    input → analysis → plan → run each stage → verify its answer → choose

1. ``integral_analysis`` looks at the integral first. A pole in the interval
   decides "divergent" and an odd integrand on a symmetric interval decides 0
   before any engine runs.
2. ``auto_plan`` lists the stages for Auto from the kind of integral and the
   kind of integrand, cheapest likely success first: the teaching rules, SymPy,
   FriCAS and Giac for an antiderivative (SymPy at once for a rational
   function, which it always integrates); SymPy, Giac and value recognition for
   a definite or improper integral. Engines that are not installed are left out.
   For a definite integral FriCAS runs beside the plan instead (``runs_beside``):
   its value fills the FriCAS verification row and, once checked, an exact
   result the plan did not find, so the answer never waits for it.
   The calculator's own rules start in a second process when SymPy has not
   answered within ``RULES_START`` seconds, so their answer is ready, or
   nearly, when SymPy gives up.
3. Every stage's answer is judged by ``verification``: an antiderivative must
   differentiate back to the integrand on the real branch, a definite value
   must agree with an independent numerical value. Auto takes the first answer
   that passes and goes on to the next stage otherwise.
4. Complex Mode runs a plan of one stage, the engine the user chose
   (``run_single``), and reports why it gave nothing; Compare engines runs every
   engine after one shared analysis (``run_compare``).

The engines themselves live elsewhere: SymPy's attempt and the numerical value
in ``calculation``, the Rubi, FriCAS and Giac adapters in ``engine_choice``.
They are looked up when a stage runs, so tests can replace any one of them.
"""

from __future__ import annotations

import contextlib
import re
import threading
import time
from dataclasses import dataclass

import calculation
from integration_engine import CalculationCancelled
from symbolic_methods import SymbolicTimeoutError

TEACHING = "teaching"
RECOGNITION = "recognition"
RULES = "rules"
REST = None  # A stage that takes whatever time is left.


@dataclass(frozen=True)
class Stage:
    engine: str
    seconds: float | None = REST
    # Only run when an earlier SymPy stage ran out of time.
    after_timeout: bool = False


# Classifying the integrand.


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


def _available(engine: str) -> bool:
    if engine in ("sympy", TEACHING, RECOGNITION, RULES, "rubi"):
        return True
    import engine_choice

    return engine_choice.engine_available(engine)


def auto_plan(path: str, context: dict[str, str], kinds: frozenset[str] | None = None):
    """Auto's stages, in order, for this integral."""
    if kinds is None:
        kinds = features(context)
    import rule_answers

    own = Stage(RULES, rule_answers.SECONDS)
    early = rule_answers.wanted_first(context)
    if path == "exact" and not context["lower"]:
        if "rational" in kinds:
            # SymPy's rational integration always succeeds: no need to wait for FriCAS.
            plan = [Stage(TEACHING, calculation.TEACHING_SECONDS), Stage("sympy")]
            plan += [own, Stage("fricas", calculation.INDEFINITE_FRICAS_SECONDS), Stage("giac")]
        else:
            plan = [
                Stage(TEACHING, calculation.TEACHING_SECONDS),
                Stage("sympy", calculation.QUICK_SYMPY_SECONDS),
                own,
                Stage("fricas", calculation.INDEFINITE_FRICAS_SECONDS),
                # SymPy keeps the time it had before FriCAS was asked: a slow
                # FriCAS, as in the first minutes after an install, must not
                # cost an answer.
                Stage("sympy", REST, after_timeout=True),
                Stage("giac"),
            ]
    else:
        plan = [
            Stage("sympy", calculation.DEFINITE_SYMPY_SECONDS),
            Stage("giac"),
            own,
            Stage(RECOGNITION),
            Stage("sympy", REST, after_timeout=True),
        ]
    # Give real-root substitution and special functions an early chance.
    if not early and context["lower"] and "odd_root" in kinds:
        plan = [plan[0], own, *(stage for stage in plan[1:] if stage is not own)]
    if "special" in kinds and not context["lower"] and not early:
        plan = [stage for stage in plan if stage.engine != TEACHING]
        plan.insert(1, Stage(TEACHING, calculation.TEACHING_SECONDS))
    if early:
        plan = [own, *(stage for stage in plan if stage is not own)]
    return [stage for stage in plan if _available(stage.engine)]


def runs_beside(path: str, context: dict[str, str]) -> bool:
    """Whether FriCAS computes this integral beside the plan (definite and improper)."""
    return (
        path in ("exact", "improper")
        and bool(context.get("lower") and context.get("upper"))
        and _available("fricas")
    )


# The calculator's own rules, beside SymPy.

# Most integrals are done by then, and the second process never starts.
RULES_START = 0.4


class _AnySet:
    """A cancel flag that is set when any of the given ones is."""

    def __init__(self, *flags):
        self._flags = [flag for flag in flags if flag is not None]

    def is_set(self):
        return any(flag.is_set() for flag in self._flags)


class _RulesBeside:
    """The rules' answer, worked out while the other stages of the plan run."""

    def __init__(self, plan, context, timeout, cancel):
        self._context, self._timeout, self._cancel = context, timeout, cancel
        self._abandoned = threading.Event()
        self._start = threading.Lock()  # Taken once, by the timer or by ``get``.
        self._found = None
        # Set when there is an answer, so that a slow stage can stop.
        self.answered = threading.Event()
        self._timer = None
        if timeout is not None and any(stage.engine == RULES for stage in plan[1:]):
            self._timer = threading.Timer(RULES_START, self._run)
            self._timer.daemon = True
            self._timer.start()

    def _run(self):
        import rule_answers

        if not self._start.acquire(blocking=False):
            return
        cancel = _AnySet(self._cancel, self._abandoned)
        with contextlib.suppress(CalculationCancelled):
            self._found = rule_answers.ask(
                self._context, timeout=self._timeout, cancel=cancel, beside=True
            )
        if self._found:
            self.answered.set()

    def get(self):
        """The answer or None: of the run that has begun, or else of one made now."""
        import rule_answers

        if self._start.acquire(blocking=False):
            return rule_answers.ask(self._context, timeout=self._timeout, cancel=self._cancel)
        while self._timer.is_alive():
            self._timer.join(0.02)
            if self._cancel is not None and self._cancel.is_set():
                raise CalculationCancelled("Calculation cancelled.")
        return self._found

    def close(self):
        """Nobody needs the answer any more."""
        if self._timer is not None:
            self._timer.cancel()
        self._abandoned.set()


# Auto.


class _Budget:
    """Share one wall-clock deadline across workers and their queue waits."""

    def __init__(self, cancel, seconds):
        self.cancel = cancel
        self.end = time.monotonic() + seconds

    def is_set(self):
        return (self.cancel is not None and self.cancel.is_set()) or time.monotonic() >= self.end


def run_auto(path, context, *, timeout, cancel=None):
    if timeout is None:
        return _auto(path, context, timeout=None, cancel=cancel)
    budget = _Budget(cancel, 2 * timeout + 4)
    try:
        return _auto(path, context, timeout=timeout, cancel=budget)
    except CalculationCancelled:
        if time.monotonic() < budget.end or (cancel is not None and cancel.is_set()):
            raise
        raise SymbolicTimeoutError("The combined integration time limit was reached.") from None


def _auto(path: str, context: dict[str, str], *, timeout: float | None, cancel=None) -> dict:
    """Auto's answer: the analysis, then the plan's first verified answer, else the number."""
    import integral_analysis
    import restated

    context, back = restated.restated(context)

    progress = context.get("_progress")
    if progress:
        progress("Analyzing convergence…")
    analysis = integral_analysis.analyze(context, cancel=cancel)
    result = calculation.analysis_decision(path, context, analysis)
    route = ["analysis"] if result is not None else []
    if result is None:
        plan = auto_plan(path, context)
        rules = _RulesBeside(plan, context, timeout, cancel)
        try:
            if path == "exact" and not context["lower"]:
                result = _antiderivative(plan, context, timeout, cancel, route, rules)
            else:
                result = _definite(plan, path, context, timeout, cancel, route, rules, analysis)
        finally:
            rules.close()
        import verification

        settled = verification.settle(path, context, result, analysis, cancel)
        if settled is not result:
            route.append("settled")
            result = settled
    result = {**result, "route": route}
    if route == ["analysis"]:
        _attach_principal_value(result, path, context, analysis, cancel)
    if analysis is not None:
        result["analysis"] = restated.in_x(analysis, back)
    return restated.for_the_question(result, back)


def _attach_principal_value(result, path, context, analysis, cancel):
    """A Divergent result decided by interior poles also carries their principal value."""
    import principal_value

    if path != "exact" or not _divergent(result):
        return
    found = principal_value.principal_value(context, analysis, cancel=cancel)
    if found is not None:
        result["principal_value"] = found


def _antiderivative(plan, context, timeout, cancel, route, rules):
    unevaluated = calculation.no_closed_form(context)
    timeout_error = None
    sympy_spent = 0.0
    sympy_unevaluated = None
    special = None  # A hypergeometric answer, kept while a plainer one is looked for.
    for stage in plan:
        if stage.after_timeout and timeout_error is None:
            continue
        if context.get("_progress"):
            context["_progress"](f"Finding an antiderivative · {stage.engine}…")
        if stage.engine == TEACHING:
            answer = _teaching(context, timeout, stage, cancel)
        elif stage.engine == RULES:
            answer = _own_antiderivative(rules, unevaluated)
        elif stage.engine == "sympy":
            seconds = _seconds(stage, timeout, sympy_spent)
            if seconds is not None and seconds <= 0:
                continue
            try:
                out = calculation.exact_attempt(context, timeout=seconds, cancel=cancel)
                timeout_error = None
            except SymbolicTimeoutError as exc:
                timeout_error, out = exc, None
            # SymPy's stages share one limit: each uses up the time it was given.
            sympy_spent += seconds or 0.0
            answer = None
            if out and out.get("raw_type") == "exact":
                answer = _checked_answer(context, out)
            elif out and out.get("raw_type") == "unevaluated":
                sympy_unevaluated = out
        else:
            form = _external_form(stage.engine, context, cancel)
            answer = None
            if form:
                candidate = calculation._with_external_answer(
                    "exact", unevaluated, form, stage.engine
                )
                answer = _checked_answer(context, candidate)
        if answer is not None and special is None and _hypergeometric(answer["raw_result"]):
            route.append(f"{stage.engine}:special")
            special = answer
            continue
        route.append(f"{stage.engine}:{'answer' if answer else 'none'}")
        if answer is not None:
            return answer
    if special is not None:
        route.append("special:answer")
        return special
    if timeout_error is not None:
        raise timeout_error
    return sympy_unevaluated or unevaluated


def _hypergeometric(text: str) -> bool:
    return any(name in str(text) for name in ("hyper(", "meijerg(", "exp_polar("))


def _own_antiderivative(rules, unevaluated):
    found = rules.get()
    if not found or not found["form"]:
        return None
    answer = calculation._with_external_answer("exact", unevaluated, found["form"], RULES)
    return {**answer, "rule": found["rule"]}


def own_answer(path, context):
    """An answer from the calculator's own rules, or None: what the Canvas page asks for on
    a spare worker when the exact attempt took too long."""
    import rule_answers

    rules = _RulesBeside([], context, rule_answers.SECONDS, None)
    if not context["lower"]:
        return _own_antiderivative(rules, calculation.no_closed_form(context))
    return _own_value(path, context, rules)


def _own_value(path, context, rules):
    """The rules' definite value: exact, or a number when its form is too long."""
    found = rules.get()
    if not found:
        return None
    result = calculation.number_result(context, path, found["number"], 0.0)
    if found["form"]:
        result = calculation._with_external_answer(path, result, found["form"], RULES)
    return {**result, "rule": found["rule"]}


def _seconds(stage, timeout, spent):
    if timeout is None:
        return None
    if stage.seconds is REST:
        return timeout - spent
    return stage.seconds


def _teaching(context, timeout, stage, cancel):
    from formatting import pretty_math_str
    from symbolic_service import run_isolated

    func = context["resolved_func"]
    try:
        if timeout is None:
            lesson = calculation._derive_lesson(func)
        else:
            lesson = run_isolated(calculation._derive_lesson, (func,), stage.seconds, cancel)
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


def _external_form(engine, context, cancel):
    if engine == "fricas":
        import fricas_engine

        return fricas_engine.fricas_integrate(
            context, cancel, timeout=calculation.INDEFINITE_FRICAS_SECONDS
        )
    if engine == "giac":
        import giac_engine

        return giac_engine.giac_integrate(context, cancel)
    return None


def _checked_answer(context, candidate):
    """An antiderivative passes the shared check; one that cannot be checked
    passes only when no odd root makes its real branch doubtful."""
    import verification

    if context.get("_progress"):
        context["_progress"]("Checking the derivative…")
    verdict = verification.verify("exact", context, candidate)
    if verdict == "unchecked" and calculation._real_branch_ok(
        context["resolved_func"], str(candidate["raw_result"])
    ):
        return {**candidate, "unchecked": True}
    return candidate if verdict == "passed" else None


def _definite(plan, path, context, timeout, cancel, route, rules, analysis=None):
    result = None
    with_i = None  # A right answer written with i, kept while a real form is looked for.
    timeout_error = None
    no_number = None  # Why the numerical value is missing; an exact answer can still come.
    sympy_spent = 0.0
    asked_rules = False
    converges = bool(analysis) and analysis.get("convergence") == "convergent"

    def own_value():
        nonlocal asked_rules
        if asked_rules:
            return None
        asked_rules = True
        found = _own_value(path, context, rules)
        route.append(f"{RULES}:{'answer' if found else 'none'}")
        return found

    for stage in plan:
        if stage.after_timeout and timeout_error is None:
            continue
        if cancel is not None and cancel.is_set():
            if (
                result is not None
                and isinstance(cancel, _Budget)
                and time.monotonic() >= cancel.end
            ):
                return with_i or result
            raise CalculationCancelled("Calculation cancelled.")
        if context.get("_progress"):
            context["_progress"](f"Searching for an exact value · {stage.engine}…")
        if stage.engine == RULES:
            found = own_value()
            if found is not None and (not _unevaluated(found) or result is None):
                return found
        elif stage.engine == "sympy":
            seconds = _seconds(stage, timeout, sympy_spent)
            if seconds is not None and seconds <= 0:
                continue
            # SymPy's stages share one limit: each uses up the time it was given.
            sympy_spent += seconds or 0.0
            try:
                out = calculation.exact_attempt(context, timeout=seconds, cancel=cancel)
            except SymbolicTimeoutError as exc:
                timeout_error = exc
                # The number is calculated once, after the first timeout.
                if result is None and calculation.falls_back_on_timeout(path, context):
                    try:
                        result = calculation.numerical_fallback_result(context, path, cancel=cancel)
                    except ValueError as error:
                        no_number = error
                route.append("sympy:timeout")
                continue
            except ValueError as error:
                # No exact value and no number either; the other stages may know better.
                timeout_error, no_number = None, error
                route.append("sympy:none")
                continue
            timeout_error = None
            if _divergent(out) and converges:
                # SymPy can also say nan or oo for an integral that converges. The analysis
                # only samples, so a converged number must back it: 1/(x*log(x)) has none.
                with contextlib.suppress(ValueError):
                    out = calculation.numerical_fallback_result(context, path, cancel=cancel)
            if path == "improper" and out["type"] == "unevaluated":
                # The rules need no number, which can take seconds here.
                found = own_value()
                if found is not None and not _unevaluated(found):
                    route.insert(-1, "sympy:none")
                    return found
            # SymPy's definite value has already been compared with an
            # independent quadrature inside compute_tab1_result.
            try:
                result = calculation.finish_exact(path, context, out, cancel=cancel)
            except ValueError as error:
                no_number = error
                route.append("sympy:none")
                continue
            route.append("sympy:" + ("none" if _unevaluated(result) else "answer"))
            if not _unevaluated(result):
                if out.get("unchecked") and (found := own_value()) and not _unevaluated(found):
                    # No number could confirm SymPy's value: a theorem decides.
                    return found
                if not calculation.hard_to_read(path, result):
                    return result
                with_i = result
                try:
                    result = calculation.numerical_fallback_result(context, path, cancel=cancel)
                except ValueError:
                    return with_i
        elif result is None:
            continue  # Timed out with no number to compare an answer with.
        elif stage.engine == "giac":
            import giac_engine

            # Giac stops when the rules, which are running beside it, have an answer.
            try:
                form = giac_engine.giac_integrate(context, _AnySet(cancel, rules.answered))
            except CalculationCancelled:
                if cancel is not None and cancel.is_set():
                    raise
                form = None
                found = own_value()
                if found is not None and not _unevaluated(found):
                    return found
            if with_i is not None and form and "I" in re.findall(r"\w+", form):
                form = None
            if form and calculation._matches_the_number(path, result, form, context):
                route.append("giac:answer")
                return calculation._with_external_answer(path, result, form, "giac")
            route.append("giac:none")
        elif stage.engine == RECOGNITION:
            if not context["lower"]:
                continue
            from value_recognition import recognize_value

            value = result["numeric"][0] if path == "improper" else result["numeric_value"]
            form = recognize_value(context, value, cancel)
            route.append(f"recognition:{'answer' if form else 'none'}")
            if form:
                return {**_sharpened(result, form), "recognized": form}
    if result is None and no_number is not None:
        raise no_number
    if result is None and timeout_error is not None:
        raise timeout_error
    return result if with_i is None else with_i


def _sharpened(result, form) -> dict:
    """The number of a recognised form, which has more correct digits than the quadrature."""
    from calculation import _parse_answer

    try:
        value = float(_parse_answer(form).evalf(25))
    except Exception:
        return result
    if result.get("numeric") is not None:
        return {**result, "numeric": (value, result["numeric"][1])}
    if result.get("numeric_value") is not None:
        shown = f"≈ {value:.10g}"
        return {**result, "numeric_value": value, "display_str": shown}
    return result


def _unevaluated(result) -> bool:
    return result.get("raw_type", result.get("type")) == "unevaluated"


# Complex Mode and Compare engines.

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
        import integral_analysis

        analysis = integral_analysis.analyze(context, cancel=cancel)
    decided = calculation.analysis_decision(path, context, analysis)
    if decided is not None and _divergent(decided):
        # A pole in the interval: no engine's F(b) − F(a) may stand for this integral.
        result = {
            **decided,
            "engine": engine,
            "engine_check": "unchecked",
            "decided_by": "analysis",
        }
        if principal:
            _attach_principal_value(result, path, context, analysis, cancel)
    else:
        result = engine_choice._engine_answer(
            engine, path, context, timeout=timeout, cancel=cancel, analysis=analysis
        )
    if analysis is not None:
        result["analysis"] = restated.in_x(analysis, back)
    return restated.for_the_question(result, back)


def _divergent(result) -> bool:
    return result.get("raw_type", result.get("type")) == "divergent"


def run_compare(path, context, *, timeout, cancel=None, on_row=None):
    """Stream finished rows, then return them in the stable engine order."""
    from concurrent.futures import ThreadPoolExecutor, as_completed
    from functools import lru_cache

    import engine_choice
    import integral_analysis
    import restated
    import verification

    context, back = restated.restated(context)
    budget = _Budget(cancel, 2 * timeout + integral_analysis.ANALYSIS_SECONDS)
    analysis = integral_analysis.analyze(context, cancel=cancel)
    reference = lru_cache(maxsize=1)(lambda: verification.reference_number(context, budget))
    # mpmath precision is process-wide. Serialize checks, not the isolated engines.
    shared = dict(context, _reference=reference, _check_lock=threading.Lock())

    def run(engine):
        started = time.monotonic()
        try:
            result = run_single(
                engine,
                path,
                shared,
                timeout=timeout,
                cancel=budget,
                analysis=analysis,
                principal=False,
            )
        except CalculationCancelled:
            if cancel is not None and cancel.is_set():
                raise
            result = engine_choice._failure(engine, path, context, "timeout")
        except (ValueError, ArithmeticError, RuntimeError):
            result = engine_choice._failure(engine, path, context, "no_form")
        return engine, result, time.monotonic() - started

    results = {}
    with ThreadPoolExecutor(max_workers=3) as pool:
        futures = [pool.submit(run, engine) for engine in engine_choice.SYMBOLIC_ENGINES]
        for future in as_completed(futures):
            engine, result, seconds = future.result()
            results[engine] = (engine, result, seconds)
            if on_row:
                on_row(engine_choice._comparison_row(engine, path, result, seconds))
    return restated.in_x(analysis, back), [
        results[engine] for engine in engine_choice.SYMBOLIC_ENGINES
    ]


__all__ = [
    "Stage",
    "auto_plan",
    "features",
    "own_answer",
    "run_auto",
    "run_compare",
    "run_single",
    "runs_beside",
]
