import contextlib
import math
import multiprocessing
import threading
import warnings
from collections import OrderedDict
from functools import lru_cache
from itertools import pairwise

import own_precision
from formatting import format_result_for_display, pretty_math_str, tidy_result
from numeric_methods import (
    build_numeric_callable,
    numeric_integrate_with_error,
    validate_numeric_integrand,
)
from parser_utils import (
    evaluate_symbolic_function,
    has_complete_limits,
    parse_input_to_float,
    parse_input_to_solving,
    x_sym,
)

from solving.calculus.accumulationbounds import AccumBounds
from solving.core.numbers import Float, Integer, nan, oo, zoo
from solving.core.power import Pow
from solving.integrals.integrals import Integral, integrate
from solving.printing.str import sstr
from solving.simplify.simplify import nsimplify

SYMBOLIC_TIMEOUT_SECONDS = 8
RESULT_CACHE_SIZE = 384
# An exact value and a numerical one further apart than this, relative to their
# size, contradict each other.
CHECK_TOLERANCE = 1e-6


class SymbolicTimeoutError(TimeoutError):
    pass


def symbolic_timeout_message(seconds) -> str:
    """The message of a symbolic attempt that ran out of time."""
    return (
        f"Symbolic integration exceeded {seconds} seconds."
        " Try numerical integration or simplify the input."
    )


def _run_symbolic_with_timeout(target, args, timeout=SYMBOLIC_TIMEOUT_SECONDS, cancel=None):
    if multiprocessing.current_process().daemon or timeout is None or timeout <= 0:
        return target(*args)

    # Bounded polynomial work avoids process startup for common school inputs.
    if args and isinstance(args[0], str) and len(args[0]) < 1200:
        try:
            expr = evaluate_symbolic_function(args[0])
            if expr.is_polynomial(x_sym) and expr.as_poly(x_sym).degree() <= 128:
                return target(*args)
        except Exception:
            pass
    from symbolic_service import run_isolated

    try:
        return run_isolated(target, args, timeout, cancel)
    except TimeoutError as exc:
        raise SymbolicTimeoutError(str(exc)) from exc


_result_cache = OrderedDict()
_result_cache_lock = threading.Lock()


def _run_symbolic_cached(target, args, timeout, cancel=None):
    """Run a symbolic request once and reuse its answer.

    The answer does not depend on the time allowed or on who may cancel it, so
    the cache key is the request alone. Show Steps and Compare methods then
    reuse what the calculator screen already worked out.
    """
    key = (target, args)
    with _result_cache_lock:
        if key in _result_cache:
            _result_cache.move_to_end(key)
            return _result_cache[key]
    if cancel is not None and cancel.is_set():
        from integration_engine import CalculationCancelled

        raise CalculationCancelled("Calculation cancelled.")
    result = _run_symbolic_with_timeout(target, args, timeout, cancel)
    with _result_cache_lock:
        _result_cache[key] = result
        while len(_result_cache) > RESULT_CACHE_SIZE:
            _result_cache.popitem(last=False)
    return result


@lru_cache(maxsize=128)
def _fraction_exponents(expr):
    """expr with each decimal exponent written as a fraction: ^0.5 becomes ^(1/2)."""
    return expr.replace(
        lambda part: part.is_Pow and part.exp.is_Float,
        lambda part: Pow(part.base, nsimplify(part.exp, rational=True)),
    )


def safe_integrate(expr, *limits, substitution=None):
    """integrate(), without the symbolic engine's internal errors.

    The engine can stop with an internal error on a decimal exponent:
    1/(1 - x^2)^0.5 raised "expr not of form a*x**b", while ^(1/2) works. On
    an error the integral is tried again with fraction exponents; if that
    fails too, it is returned unevaluated, so the numerical engine answers.
    Formulas with floor or ceil are integrated between their jumps.
    """
    if len(limits) == 1 and limits[0] != x_sym:
        from step_functions import integrate_steps

        with contextlib.suppress(Exception):
            pieces = integrate_steps(expr, *limits[0][1:], safe_integrate)
            if pieces is not None:
                return pieces
        from root_substitution import nested_roots, substitute_roots

        with contextlib.suppress(Exception):
            if nested_roots(expr) and (found := substitute_roots(expr, limits[0])):
                if substitution is not None:
                    substitution.update(found[1])
                return found[0]
    try:
        result = integrate(expr, *limits)
    except Exception:
        result = Integral(expr, *limits)
        exact = _fraction_exponents(expr)
        if exact != expr:
            with contextlib.suppress(Exception):
                result = integrate(exact, *limits)
    if result.has(Integral) and len(limits) == 1:
        from root_substitution import substitute_roots

        # Unsupported substitutions must leave the original fallback intact.
        with contextlib.suppress(Exception):
            found = substitute_roots(expr, limits[0])
            if found is not None:
                answer, steps = found
                if substitution is not None:
                    substitution.update(steps)
                return answer
        if limits[0] == x_sym:
            from teaching_steps import derive_rubi_antiderivative

            if lesson := derive_rubi_antiderivative(expr, x_sym):
                return lesson[0]
    return result


def indefinite_integral(func_str):
    """Antiderivative of a function text, shared by the result panel and Show Steps."""
    return safe_integrate(evaluate_symbolic_function(func_str), x_sym)


def real_antiderivative(func_str, lower=None, upper=None):
    """``(shown, real)``: an antiderivative to show, and the same one to evaluate.

    An odd root on an interval through 0 is written Abs(x)**(1/3)*sign(x) so it
    takes real values, and SymPy finds no antiderivative for that form. The
    function is then integrated as the user wrote it, x**(1/3), and the result
    is evaluated with real roots. Callers still check F(b) - F(a) numerically.
    """
    from real_roots import power_form, real_odd_roots

    expr = evaluate_symbolic_function(func_str)
    found = safe_integrate(expr, x_sym)
    readable = power_form(expr)
    if not found.has(Integral) or readable == expr:
        return found, found
    shown = safe_integrate(readable, x_sym)
    if shown.has(Integral):
        return found, found
    return shown, real_odd_roots(shown, lower, upper)


def _diverges(result):
    # sin(x) on (-oo, oo) gives AccumBounds(-2, 2): the values it swings between,
    # not a value of the integral.
    return result in (oo, -oo, zoo, nan) or result.has(oo, -oo, zoo, nan, AccumBounds)


def _agree(first, second):
    if not (math.isfinite(first) and math.isfinite(second)):
        return False
    # Relative, so that 0 does not pass for 1e-6. A sum that is exactly 0 leaves some rounding.
    return abs(first - second) <= max(CHECK_TOLERANCE * max(abs(first), abs(second)), 1e-10)


DIVERGENT_MESSAGE = "The integral diverges: its value grows without bound near the limits."


class DivergenceSuspected(ValueError):
    """The checked numerical engine shows that an integral the symbolic engine
    gave a finite value for grows without bound."""

    def __init__(self, message=DIVERGENT_MESSAGE):
        super().__init__(message)


# Integrals over [a + δ, b − δ] for these δ, as fractions of b − a. The steeper
# the integrand, the sooner quadrature itself gives up (at 1e-6 for 1/x³, at
# 1e-5 for 1/x⁴), so the check uses the truncations before the first failure.
_TRUNCATIONS = (1e-2, 1e-3, 1e-4, 1e-5, 1e-6)
# Fewer converged truncations than this give no verdict.
_MIN_TRUNCATIONS = 3
# Each step away from the exact value must be at least this fraction of the
# step before. A divergent integral grows like log(1/δ) (equal steps) or a
# power of 1/δ (growing steps); a convergent one settles, its steps shrinking.
_STEP_RATIO = 0.8
# Time for all truncations together, within the symbolic time limit.
_TRUNCATION_SECONDS = 3.0


def _check_options(cancel):
    return {"cancel": cancel, "max_seconds": 1.0, "max_evaluations": 50000}


def _grows_without_bound(expr, f_num, lower, upper, exact_value, cancel):
    """True when the integral moves steadily away from ``exact_value`` as the
    interval is widened toward its limits.

    For a divergent integral such as sqrt(1 + 1/x^4) on [0, 1] the integrals
    over [a + δ, b − δ] grow like 1/δ, or like log(1/δ) for 1/x. For a
    convergent one they settle on the integral's value, so their distance from
    a wrong exact value stops growing: each step adds less than the one before.

    Quadrature gives up close to a steep pole (sqrt(1 + 1/x^6) fails at
    δ = 1e-6 after growing 10,000-fold per step), so the truncations stop at
    the first failure and the verdict uses those before it. Fewer than
    _MIN_TRUNCATIONS converged truncations count as no evidence.
    """
    import time

    from integration_engine import CalculationCancelled
    from tab2_logic import compute_segmented_numerical_integral

    width = upper - lower
    gaps = []
    started = time.monotonic()
    for fraction in _TRUNCATIONS:
        if time.monotonic() - started > _TRUNCATION_SECONDS:
            break
        delta = width * fraction
        try:
            value, _, segments = compute_segmented_numerical_integral(
                expr,
                "Auto",
                f_num,
                lower + delta,
                upper - delta,
                options=_check_options(cancel),
            )
        except CalculationCancelled:
            raise
        except Exception:
            break
        if any(part["diagnostics"]["status"] != "converged" for part in segments):
            break
        gaps.append(abs(value - exact_value))
    if len(gaps) < _MIN_TRUNCATIONS:
        return False
    steps = [later - earlier for earlier, later in pairwise(gaps)]
    if any(step <= 0 for step in steps):
        return False
    if any(later < _STEP_RATIO * earlier for earlier, later in pairwise(steps)):
        return False
    return gaps[-1] > 1e-3 * max(1.0, abs(exact_value))


def _gauss_kronrod(expr, f_num, lower, upper, cancel):
    """(value, error) of the app's own quadrature, or None when it does not converge."""
    from tab2_logic import compute_segmented_numerical_integral

    value, error, segments = compute_segmented_numerical_integral(
        expr, "Auto", f_num, lower, upper, options=_check_options(cancel)
    )
    if any(part["diagnostics"]["status"] != "converged" for part in segments):
        return None
    return value, error


def tanh_sinh(expr, lower, upper):
    """(value, error) by a second, independent rule; None when it cannot decide.

    Tanh-sinh quadrature at 20 digits. It never samples the ends of a piece, so
    it takes the integrable singularities the closed rules cannot. The interval
    is split at every kink, jump and singular point; the limits may be infinite.
    """
    import time

    import mpmath
    from landmarks import divisions
    from special_points import kinks, split_points
    from step_functions import has_unlisted_jumps

    from solving import lambdify

    lo, hi = sorted((lower, upper))
    if _waves_run_away(expr, lo, hi) or has_unlisted_jumps(expr, lo, hi):
        return None
    window = max(lo, -_WINDOW), min(hi, _WINDOW)
    try:
        cuts = {*split_points(expr, *window), *kinks(expr, *window), *divisions(expr, lo, hi)}
        cuts = sorted(point for point in cuts if lo < point < hi)
        if len(cuts) > 80:
            return None
        if lo == -math.inf and hi == math.inf and not cuts:
            cuts = [0.0]
        plain = lambdify(x_sym, expr, "mpmath")
        deadline = time.monotonic() + _TANH_SINH_SECONDS

        def function(x):
            if time.monotonic() > deadline:
                raise TimeoutError
            return plain(x)

        with mpmath.mp.workdps(20):
            value, error = own_precision.quad(
                mpmath.mp, function, [lo, *cuts, hi], error=True, maxdegree=7
            )
            if mpmath.im(value) or not (mpmath.isfinite(value) and mpmath.isfinite(error)):
                return None
            value, error = float(value), float(error)
    except Exception:
        return None
    if error > 1e-10 * max(1.0, abs(value)):
        return None
    return (value if lower <= upper else -value), error


def _waves_run_away(expr, lo, hi):
    """sin(2^x) towards infinity: one value near that end would need millions of digits."""
    from solving.functions.elementary.trigonometric import TrigonometricFunction

    for end, side in ((lo, 1), (hi, -1)):
        if math.isfinite(end):
            # sin(exp(1/x)) towards 0
            far = end + side * 1e-4 * min(1.0, abs(hi - lo))
        else:
            far = Integer(1000 if end > 0 else -1000)
        for wave in expr.atoms(TrigonometricFunction):
            size = abs(wave.args[0].subs(x_sym, far).evalf(5))
            if size.is_infinite or size > 10**60:
                return True
    return False


_TANH_SINH_SECONDS = 2.5
# Special points are looked for this far out on an infinite interval.
_WINDOW = 100.0


def contradicting_numeric_value(expr, lower, upper, exact_value, *, cancel=None, ends=None):
    """A checked (value, error estimate) that contradicts ``exact_value``, or None.

    The symbolic engine can return a wrong closed form. For |sin(x)| on [0, 10]
    it gives cos(10) + 3, about 2.16; the integral is about 6.16. An exact value
    is rejected only when two different quadrature rules both converge, agree
    with each other and disagree with it. Both split the interval at holes,
    jumps and integrable singularities, so atan(tan(x)) on [0, 4], given as
    8 − 4π, and exp(-|x|)/sqrt(|x|) on [-2, 1] are checked too.

    It can also give a finite value for a divergent integral: 0.847 for
    sqrt(1 + 1/x^4) on [0, 1]. When the first rule does not converge, the
    integral is checked for growing without bound near the limits, and
    DivergenceSuspected is raised if it does. Otherwise, if either rule fails,
    the exact value stands. ``ends`` are the limits as SymPy numbers: sqrt(2) as a float is
    not where 1/|x - sqrt(2)|^0.99 is infinite.
    """
    if not all(math.isfinite(value) for value in (lower, upper, exact_value)) or lower == upper:
        return None
    if expr.is_polynomial(x_sym):
        return None
    from integration_engine import CalculationCancelled

    first = None
    try:
        f_num = build_numeric_callable(expr)
        first = _gauss_kronrod(expr, f_num, lower, upper, cancel)
    except CalculationCancelled:
        raise
    except Exception:
        first = None
    if first is None:
        try:
            f_num = build_numeric_callable(expr)
        except ValueError:
            return None
        if _grows_without_bound(expr, f_num, lower, upper, exact_value, cancel):
            raise DivergenceSuspected()
        # Two other rules can do without the first, which samples too near a hole.
        third = tanh_sinh(expr, lower, upper)
        if third is None or _agree(third[0], exact_value):
            return None
        second = _second_opinion(expr, f_num, lower, upper, cancel)
        # The second opinion can be tanh-sinh itself, which proves nothing more.
        independent = second is not None and second[0] != third[0]
        return third if independent and _agree(second[0], third[0]) else None
    if _agree(first[0], exact_value):
        if abs(exact_value) >= 1e-9:
            return None
        # Both rules can miss a narrow peak, and then a wrong 0 looks confirmed.
        careful = _careful(expr, *(ends or _exact_ends(lower, upper)))
        return None if careful is None or _agree(careful[0], exact_value) else careful
    second = _second_opinion(expr, f_num, lower, upper, cancel)
    return first if second is not None and _agree(first[0], second[0]) else None


def corrected_small_part(expr, lower, upper, form):
    """The right (value, error) when an exact ``form`` misses what is small in a sum, else None.

    The integral of 1 + exp(-(10^7 x - 1)^6) over [0, 1] is 1.0000001855, and 1 agrees with
    that to six digits. So the terms with a narrow peak are calculated by themselves, and so
    are all that are no polynomials, and compared with what the form has beyond the others.
    """
    from landmarks import landmarks

    from solving import Add, sympify

    lower, upper = sympify(lower), sympify(upper)
    if not (lower.is_finite and upper.is_finite) or lower == upper:
        return None
    parts = Add.make_args(expr)
    length = abs(float(upper - lower))

    def is_narrow(part):
        marks = landmarks(part, float(lower), float(upper))
        return any(width < length / 100 for _centre, width in marks)

    peaks = [part for part in parts if part.has(x_sym) and is_narrow(part)]
    others = [part for part in parts if not part.is_polynomial(x_sym)]
    for small in (peaks, others):
        plain = Add(*(part for part in parts if part not in small))
        if not small or plain == 0:
            continue
        try:
            if plain.is_polynomial(x_sym):
                whole = integrate(plain, (x_sym, lower, upper))
                left, base = float((form - whole).evalf(30, maxn=300)), float(whole)
                rounding = 0.0
            else:
                found = _careful(plain, lower, upper)
                if found is None:
                    continue
                left, base = float((form - Float(found[0], 30)).evalf(30, maxn=300)), found[0]
                rounding = 4e-16 * abs(base) + found[1]
            number = _careful(Add(*small), lower, upper)
        except Exception:
            continue
        if number is None or abs(number[0]) > 1e-3 * abs(base):
            continue
        if abs(left - number[0]) > 1e-7 * abs(number[0]) + 10 * number[1] + 10 * rounding:
            return base + number[0], number[1] + rounding
        return None
    return None


def _careful(expr, lower, upper):
    """(value, error) by the rule for difficult ends (endpoint_quadrature), or None.
    The limits are SymPy numbers."""
    import endpoint_quadrature

    return endpoint_quadrature.number(expr, lower, upper)


def _exact_ends(lower, upper):
    return [
        nsimplify(end, rational=True) if math.isfinite(end) else (oo if end > 0 else -oo)
        for end in (lower, upper)
    ]


def _was_checked(expr, lower, upper, value, ends=None):
    """Whether a number confirms the value that ``contradicting_numeric_value`` let pass."""
    if lower == upper or expr.is_polynomial(x_sym):
        return True
    try:
        found = _gauss_kronrod(expr, build_numeric_callable(expr), lower, upper, None)
    except Exception:
        found = None
    if found is not None and _agree(found[0], value):
        return True
    for rule, limits in ((tanh_sinh, (lower, upper)), (_careful, ends)):
        second = rule(expr, *(limits or _exact_ends(lower, upper)))
        if second is not None and _agree(second[0], value):
            return True
    return False


def _second_opinion(expr, f_num, lower, upper, cancel):
    """(value, error) by adaptive Simpson, or by tanh-sinh where Simpson cannot go."""
    from integration_engine import CalculationCancelled
    from tab2_logic import compute_segmented_numerical_integral

    try:
        value, error, segments = compute_segmented_numerical_integral(
            expr, "Adaptive Simpson", f_num, lower, upper, options=_check_options(cancel)
        )
        if all(part["diagnostics"]["status"] == "converged" for part in segments):
            return value, error
    except CalculationCancelled:
        raise
    except Exception:
        pass
    return tanh_sinh(expr, lower, upper)


def _is_complex_value(expr) -> bool:
    """Whether a closed form's value has an imaginary part (beyond rounding)."""
    try:
        value = complex(expr.evalf(30))
    except (TypeError, ValueError, OverflowError):
        return False
    return abs(value.imag) > 1e-12 * (1 + abs(value.real))


def _real_number_instead(func_str, lower_text, upper_text):
    """(value, error) of a real integral, or None when it has no real value either.

    SymPy sometimes takes the wrong branch of a logarithm or polylogarithm and
    gives a real integral a complex form: ln(x)/(1 + x) on [0, 1] is -pi^2/12.
    A complex integrand, such as sqrt(x) on [-1, 0], keeps its complex form.
    """
    try:
        return numerical_fallback(func_str, lower_text, upper_text)
    except Exception:
        return None


def _checked_real_part(expr, number):
    """The real part of a complex form, when it is a closed form equal to ``number``."""
    from solving import I, expand_complex, re

    try:
        form = re(expand_complex(expr))
        if form.has(I, re) or form.atoms(re):
            return None
        return form if _agree(float(form.evalf(30)), number) else None
    except Exception:
        return None


def _compute_tab1_result_direct(func_str, lower_text, upper_text):
    substitution = {}
    shown_func = func_str
    expr = evaluate_symbolic_function(func_str)

    if has_complete_limits(lower_text, upper_text):
        lower = parse_input_to_solving(lower_text)
        upper = parse_input_to_solving(upper_text)
        res = safe_integrate(expr, (x_sym, lower, upper), substitution=substitution)

        def divergent(raw):
            return {
                "kind": "definite",
                "shown_func": shown_func,
                "lower_text": lower_text,
                "upper_text": upper_text,
                "display_str": "Divergent",
                "raw_result": raw,
                "raw_type": "divergent",
                "numeric_value": None,
                "numeric_err": None,
                "antiderivative": None,
            }

        if not res.has(Integral) and _diverges(res):
            # 1/x on [0, 1] gives oo and on [-1, 1] gives nan; neither is a value.
            return divergent(sstr(res))
        if not res.has(Integral):
            res = tidy_result(res)
        antiderivative = safe_integrate(expr, x_sym) if expr.is_polynomial(x_sym) else None
        info = format_result_for_display(res, symbolic_len_limit=50)
        raw_result = info["raw"]
        raw_type = info["type"]
        numeric_value = info["numeric"]
        numeric_err = None
        display_str = info["display"]

        if info["type"] == "unevaluated":
            numeric_value, numeric_err = numerical_fallback(func_str, lower_text, upper_text)
            display_str = f"≈ {numeric_value:.10g}"

        if numeric_value is None:
            with contextlib.suppress(Exception):
                numeric_value = float(res.evalf())

        if raw_type == "exact" and numeric_value is None and _is_complex_value(res):
            number = _real_number_instead(func_str, lower_text, upper_text)
            real = None if number is None else _checked_real_part(res, number[0])
            if real is not None:
                info = format_result_for_display(tidy_result(real), symbolic_len_limit=50)
                raw_result, display_str = info["raw"], info["display"]
                numeric_value = float(real.evalf())
            elif number is not None:
                numeric_value, numeric_err = number
                raw_result = sstr(Integral(expr, (x_sym, lower, upper)))
                raw_type = "unevaluated"
                display_str = f"≈ {numeric_value:.10g}"
                antiderivative = None

        unchecked = False
        if raw_type == "exact" and numeric_value is not None:
            try:
                checked = contradicting_numeric_value(
                    expr,
                    parse_input_to_float(lower_text),
                    parse_input_to_float(upper_text),
                    numeric_value,
                    ends=(lower, upper),
                )
            except DivergenceSuspected:
                return divergent(sstr(Integral(expr, (x_sym, lower, upper))))
            ends = [parse_input_to_float(end) for end in (lower_text, upper_text)]
            unchecked = checked is None and not _was_checked(
                expr, *ends, numeric_value, (lower, upper)
            )
            if unchecked or checked is not None:
                # Two of the ordinary rules can miss the same peak, and none of them takes
                # sin(1/x)/x. This one decides when it has an answer.
                careful = _careful(expr, lower, upper)
                if careful is not None:
                    right = _agree(careful[0], numeric_value)
                    checked, unchecked = (None if right else careful), False
            if checked is None:
                checked = corrected_small_part(expr, lower, upper, res)
            if checked is not None:
                numeric_value, numeric_err = checked
                raw_result = sstr(Integral(expr, (x_sym, lower, upper)))
                raw_type = "unevaluated"
                display_str = f"≈ {numeric_value:.10g}"
                antiderivative = None

        return {
            "kind": "definite",
            "shown_func": shown_func,
            "lower_text": lower_text,
            "upper_text": upper_text,
            "display_str": display_str,
            "raw_result": raw_result,
            "raw_type": raw_type,
            "substitution": substitution if raw_type == "exact" else None,
            "numeric_value": numeric_value,
            "numeric_err": numeric_err,
            "antiderivative": sstr(antiderivative) if antiderivative is not None else None,
            "unchecked": unchecked,
        }

    ind = safe_integrate(expr, x_sym, substitution=substitution)
    if isinstance(ind, Integral) or ind.has(Integral):
        return {
            "kind": "indefinite",
            "shown_func": shown_func,
            "display_str": "(no closed-form)",
            "raw_result": sstr(ind),
            "raw_type": "unevaluated",
            "numeric_value": None,
            "closed_form": False,
        }

    ind = tidy_result(ind)
    return {
        "kind": "indefinite",
        "shown_func": shown_func,
        "display_str": pretty_math_str(ind),
        "raw_result": sstr(ind),
        "raw_type": "exact",
        "numeric_value": None,
        "closed_form": True,
        "substitution": substitution,
    }


def compute_tab1_result(
    func_str, lower_text, upper_text, timeout=SYMBOLIC_TIMEOUT_SECONDS, cancel=None
):
    return dict(
        _run_symbolic_cached(
            _compute_tab1_result_direct,
            (func_str, lower_text, upper_text),
            timeout,
            cancel,
        )
    )


def _compute_general_integral_direct(func_str, lower_text, upper_text):
    f = evaluate_symbolic_function(func_str)
    lower_norm = lower_text.strip().lower()
    upper_norm = upper_text.strip().lower()
    L = -oo if lower_norm in ("-inf", "-oo") else parse_input_to_solving(lower_text)
    U = oo if upper_norm in ("inf", "+inf", "oo", "+oo") else parse_input_to_solving(upper_text)
    if L == U:
        return {"type": "exact", "expr": Integer(0)}

    res = safe_integrate(f, (x_sym, L, U))
    if isinstance(res, Integral) or res.has(Integral):
        return {"type": "unevaluated", "expr": res}
    if _diverges(res):
        return {"type": "divergent", "expr": res}
    finite = res.is_finite
    if finite is False:
        return {"type": "divergent", "expr": res}
    if finite is None:
        # The engine cannot always tell whether a special function is finite:
        # exp(-x)/(1 + x^3) on [0, oo) gives a meijerg form, worth about 0.628.
        # Keep the symbolic exponent range. A finite 10^310 would overflow
        # if converted to a Python float or complex here.
        try:
            value = res.evalf()
            finite = value.is_finite
        except Exception:
            return {"type": "unevaluated", "expr": res}
        if finite is False or _diverges(value):
            return {"type": "divergent", "expr": res}
        if finite is None:
            return {"type": "unevaluated", "expr": res}
    if _is_complex_value(res):
        number = _real_number_instead(func_str, lower_text, upper_text)
        if number is not None:
            res = _checked_real_part(res, number[0])
            if res is None:
                return {"type": "unevaluated", "expr": Integral(f, (x_sym, L, U))}
    else:
        wrong = _improper_value_is_wrong(func_str, f, lower_text, upper_text, res)
        if wrong:
            return {"type": "unevaluated", "expr": Integral(f, (x_sym, L, U))}
        if wrong is None:
            return {"type": "exact", "expr": tidy_result(res), "unchecked": True}
    return {"type": "exact", "expr": tidy_result(res)}


def _improper_value_is_wrong(func_str, expr, lower_text, upper_text, form):
    """Whether two independent rules agree on a number that ``form`` does not equal.

    None when no number could be found to compare it with.
    """
    try:
        exact = float(form.evalf(30))
    except Exception:
        return False
    try:
        number, _error = numerical_fallback(func_str, lower_text, upper_text)
    except Exception:
        return None
    if not math.isfinite(exact) or _agree(number, exact):
        return False
    second = tanh_sinh(expr, parse_input_to_float(lower_text), parse_input_to_float(upper_text))
    return second is not None and _agree(number, second[0])


def compute_general_integral(
    func_str, lower_text, upper_text, timeout=SYMBOLIC_TIMEOUT_SECONDS, cancel=None
):
    return dict(
        _run_symbolic_cached(
            _compute_general_integral_direct,
            (func_str, lower_text, upper_text),
            timeout,
            cancel,
        )
    )


NOT_CONVERGED_MESSAGE = (
    "No exact value was found and the numerical value did not converge; the integral may diverge."
)


def transformed_number(expr, lower, upper):
    """Independent quadrature in a variable that resolves the tail."""
    from parser_utils import x_sym
    from rule_answers import reciprocal_wave

    from solving import cos, exp, sin, sympify

    lo, hi = sorted((lower, upper))
    sign = 1 if lower < upper else -1
    if hi == 0 and math.isfinite(lo) and reciprocal_wave(expr, sympify(lo), sympify(0)):
        # The same area, seen from the other side of 0.
        mirrored = transformed_number(expr.subs(x_sym, -x_sym), 0.0, -lo)
        return None if mirrored is None else (sign * mirrored[0], mirrored[1])
    if lo != 0 or not hi > 0:
        return None
    if math.isfinite(hi):
        wave = reciprocal_wave(expr, sympify(0), sympify(hi))
        if wave is None:
            return None
        trig, power, start, factor = wave
        factor = float(factor)
        start = float(start)
        if not 1e-5 <= start <= 1e5:
            return None
        weight = "sin" if trig == sin else "cos"
        exponent = float(power) - 2
        from scipy.integrate import quad

        output = quad(
            lambda t: t**exponent,
            start,
            math.inf,
            weight=weight,
            wvar=1.0,
            epsabs=1e-11,
            full_output=True,
        )
        if len(output) == 3 and output[1] < 1e-9:
            return sign * factor * output[0], abs(factor) * output[1]
    elif expr.func == exp:
        slope = expr.args[0].coeff(x_sym)
        if slope.is_negative and expr.args[0] == slope * x_sym:
            from scipy.integrate import quad

            rate = -float(slope)
            if 0 < rate < math.inf:
                value, error = quad(lambda t: math.exp(-t), 0, math.inf, epsrel=1e-12, epsabs=1e-12)
                return sign * value / rate, error / rate
    elif expr in (sin(x_sym**2), cos(x_sym**2)):
        from scipy.integrate import quad

        # t=x² away from zero, where the Jacobian is bounded.
        sine = expr.func == sin
        trig = math.sin if sine else math.cos
        head, error = quad(lambda x: trig(x * x), 0, 1)
        tail = quad(
            lambda t: 0.5 / math.sqrt(t),
            1,
            math.inf,
            weight="sin" if sine else "cos",
            wvar=1.0,
            epsabs=1e-11,
            full_output=True,
        )
        if len(tail) == 3 and tail[1] < 1e-9:
            return sign * (head + tail[0]), error + tail[1]
    return None


def numerical_fallback(func_str, lower_text, upper_text, *, cancel=None):
    """Value and error estimate when no exact form is found, or not found in time.

    Where ordinary floating point fails, as exp(x) does on [0, inf) and x^2022
    beyond 1, two tanh-sinh sums at 20 digits that agree give the value.
    """
    from integration_engine import CalculationCancelled

    try:
        if cancel is not None and cancel.is_set():
            raise CalculationCancelled("Calculation cancelled.")
        if _is_crowded(func_str, lower_text, upper_text):
            raise _TooManyPeaks(NOT_CONVERGED_MESSAGE)
        if any(name in func_str for name in ("sin(", "cos(", "exp(")):
            transformed = transformed_number(
                evaluate_symbolic_function(func_str),
                parse_input_to_float(lower_text),
                parse_input_to_float(upper_text),
            )
            if transformed is not None:
                return transformed
        waves = _waves_added_up(func_str, lower_text, upper_text)
        if waves is not None:
            return waves
        if (_loses_digits(func_str, lower_text, upper_text) or _is_very_narrow(func_str)) and (
            found := _careful_number(func_str, lower_text, upper_text)
        ):
            return found
        found = _floating_point_number(func_str, lower_text, upper_text, cancel=cancel)
        if math.isnan(found[0]) or math.isnan(found[1] or 0.0):
            raise ValueError(NOT_CONVERGED_MESSAGE)
        if _confirmed(func_str, lower_text, upper_text, found[0]):
            return found
        # A peak between the samples makes this rule report a wrong number as converged.
        careful = _careful_number(func_str, lower_text, upper_text)
        if careful is None and _has_endless_waves_inside(func_str, lower_text, upper_text):
            # The sum over the periods had no time, and this rule sees the first few only.
            raise ValueError(NOT_CONVERGED_MESSAGE)
        return careful or found
    except (CalculationCancelled, _TooManyPeaks):
        raise
    except Exception:
        found = _careful_number(func_str, lower_text, upper_text) or _high_precision_number(
            func_str, lower_text, upper_text
        )
        if found is None:
            raise
        return found


class _TooManyPeaks(ValueError):
    """Every rule divides at the same narrow places, so all would miss the same others."""


def _is_crowded(func_str, lower_text, upper_text) -> bool:
    from landmarks import crowded

    ends = parse_input_to_float(lower_text), parse_input_to_float(upper_text)
    return all(map(math.isfinite, ends)) and crowded(evaluate_symbolic_function(func_str), *ends)


def _has_endless_waves_inside(func_str, lower_text, upper_text) -> bool:
    import wave_sums

    ends = parse_input_to_float(lower_text), parse_input_to_float(upper_text)
    return any(map(math.isinf, ends)) and wave_sums.wanted(evaluate_symbolic_function(func_str))


def _waves_added_up(func_str, lower_text, upper_text):
    """(value, error) for waves inside a formula, up to infinity (wave_sums), or None."""
    import wave_sums

    return wave_sums.number(
        evaluate_symbolic_function(func_str),
        parse_input_to_solving(lower_text),
        parse_input_to_solving(upper_text),
    )


def _is_very_narrow(func_str) -> bool:
    """A peak in which ordinary numbers have only a few places: one of width 1e-9 at 0.4."""
    from landmarks import landmarks

    return any(
        width < 1e-3 * max(1.0, abs(centre))
        for centre, width in landmarks(evaluate_symbolic_function(func_str))
    )


def _loses_digits(func_str, lower_text, upper_text) -> bool:
    import endpoint_quadrature

    expr = evaluate_symbolic_function(func_str)
    ends = parse_input_to_solving(lower_text), parse_input_to_solving(upper_text)
    return endpoint_quadrature.loses_digits(expr, *ends)


def _confirmed(func_str, lower_text, upper_text, value) -> bool:
    expr = evaluate_symbolic_function(func_str)
    if expr.is_polynomial(x_sym):
        return True
    if abs(value) < 1e-9:
        return False  # Both rules can miss the same peak, and then both say 0.
    second = tanh_sinh(expr, parse_input_to_float(lower_text), parse_input_to_float(upper_text))
    return second is not None and _agree(second[0], value)


def _careful_number(func_str, lower_text, upper_text):
    """(value, error) by the rule for difficult ends (endpoint_quadrature), or None."""
    import endpoint_quadrature

    expr = evaluate_symbolic_function(func_str)
    return endpoint_quadrature.number(
        expr, parse_input_to_solving(lower_text), parse_input_to_solving(upper_text)
    )


def _high_precision_number(func_str, lower_text, upper_text):
    expr = evaluate_symbolic_function(func_str)
    lower, upper = parse_input_to_float(lower_text), parse_input_to_float(upper_text)
    first = tanh_sinh(expr, lower, upper)
    if first is None:
        return None
    lo, hi = sorted((lower, upper))
    if math.isfinite(lo) and math.isfinite(hi):
        middle = lo + 0.37 * (hi - lo)
    elif math.isfinite(lo):
        middle = lo + 1.37
    else:
        middle = (hi if math.isfinite(hi) else 0.0) - 1.37
    parts = [tanh_sinh(expr, lo, middle), tanh_sinh(expr, middle, hi)]
    if None in parts:
        return None
    second = (parts[0][0] + parts[1][0]) * (1 if lower <= upper else -1)
    gap = abs(first[0] - second)
    if gap > 1e-9 * max(1e-3, abs(first[0])):
        return None
    return first[0], max(gap, first[1])


def _floating_point_number(func_str, lower_text, upper_text, *, cancel=None):
    """(value, error) in ordinary floating point. The tolerance follows the size of the
    value: 1e-8 says nothing about an integral of 1e-6."""
    found = _floating_point_estimate(func_str, lower_text, upper_text, cancel=cancel)
    if 0 < abs(found[0]) < 1e-2:
        tolerance = max(1e-300, 1e-10 * abs(found[0]))
        with contextlib.suppress(ValueError, ArithmeticError):
            return _floating_point_estimate(
                func_str, lower_text, upper_text, cancel=cancel, epsabs=tolerance
            )
    return found


def _floating_point_estimate(func_str, lower_text, upper_text, *, cancel=None, epsabs=1e-8):
    from integration_engine import (
        EvaluationBudget,
        NumericalConvergenceError,
        NumericalOptions,
        quad_with_breakpoints,
        structural_points,
    )
    from scipy.integrate import IntegrationWarning
    from step_functions import has_unlisted_jumps

    expr = evaluate_symbolic_function(func_str)
    lower, upper = parse_input_to_float(lower_text), parse_input_to_float(upper_text)
    if has_unlisted_jumps(expr, lower, upper):
        raise ValueError(NOT_CONVERGED_MESSAGE)
    f_num = build_numeric_callable(expr)
    if math.isfinite(lower) and math.isfinite(upper):
        from tab2_logic import compute_segmented_numerical_integral

        try:
            value, error, _segments = compute_segmented_numerical_integral(
                expr,
                "Auto",
                f_num,
                lower,
                upper,
                options={"cancel": cancel, "epsabs": epsabs},
            )
        except NumericalConvergenceError as exc:
            raise ValueError(NOT_CONVERGED_MESSAGE) from exc
        return value, error

    budget = EvaluationBudget(f_num, NumericalOptions(cancel=cancel, epsabs=epsabs))
    budget.check()
    validate_numeric_integrand(expr, f_num, lower, upper, allow_endpoint_singularities=True)
    from special_points import split_points

    window = max(lower, -_WINDOW), min(upper, _WINDOW)
    inner = split_points(expr, *window) if window[0] < window[1] else []
    points = sorted({*structural_points(expr, lower, upper), *inner})
    try:
        if points:
            return quad_with_breakpoints(budget, lower, upper, points)
        with warnings.catch_warnings():
            warnings.simplefilter("error", IntegrationWarning)
            return numeric_integrate_with_error(budget.scalar, lower, upper, epsabs)
    except (IntegrationWarning, NumericalConvergenceError) as exc:
        raise ValueError(NOT_CONVERGED_MESSAGE) from exc
