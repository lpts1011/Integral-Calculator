"""What can be said about an integral before any engine runs, without Qt.

``analyze`` reports the points of the interval where the integrand is not
continuous and how it behaves there, the parts of the interval where it is not
real, how it behaves at an infinite limit, whether the integral converges,
and any symmetry or period that applies. Auto and Complex Mode use the report
to decide a divergent integral at once and to give an odd integrand on a
symmetric interval the value 0; the result view shows it as plain sentences.

A real leading term h^p log(h)^k establishes a pole. Where there is none, as for
exp(1/x), a pole is established by values of one sign that grow clearly faster than
1/|x − c|. Anything else is "unclear", and then verification.settle confirms an answer
before it is shown.
"""

from __future__ import annotations

import math

ANALYSIS_SECONDS = 2.0
# Exponents of growth: at least POLE is a pole, at most INTEGRABLE is integrable.
POLE = 0.98
# Sampled growth this fast, without a change of sign, is no matter of rounding.
SURE_POLE = 1.2
INTEGRABLE = 0.9
# Decay at an infinite limit: faster than this converges, slower diverges.
TAIL_CONVERGES = 1.05
MAX_POINTS = 12
DIGITS = 30


def analyze(context: dict[str, str], *, cancel=None, timeout: float = ANALYSIS_SECONDS):
    """The report for a calculator context, or None when it cannot be made in time."""
    from symbolic_service import run_isolated

    args = (context["resolved_func"], context.get("lower", ""), context.get("upper", ""))
    try:
        return run_isolated(analyze_bounds, args, timeout=timeout, cancel=cancel)
    except Exception as exc:
        from integration_engine import CalculationCancelled

        if isinstance(exc, CalculationCancelled):
            raise
        return None


def analyze_bounds(func: str, lower: str, upper: str) -> dict:
    """The report for ``func`` on [lower, upper]; both limits empty for an antiderivative."""
    from parser_utils import evaluate_symbolic_function, parse_input_to_solving

    expr = evaluate_symbolic_function(func)
    if not str(lower).strip() or not str(upper).strip():
        return {"kind": "indefinite", "domain": _domain(expr)}
    a, b = parse_input_to_solving(lower), parse_input_to_solving(upper)
    lo, hi = sorted((a, b), key=_sort_key)
    report = {
        "kind": "definite",
        "points": [],
        "gaps": [],
        "tails": [],
        "convergence": "unknown",
        "pole_inside": False,
        "symmetry": None,
        "zero_by_symmetry": False,
        "period": None,
        "periods": None,
    }
    if lo == hi:
        report["convergence"] = "convergent"
        return report
    function = _numeric(expr)
    _points_and_gaps(expr, function, lo, hi, report)
    _tails(expr, function, lo, hi, report)
    _decide(report)
    _symmetry(expr, function, a, b, report)
    _period(expr, lo, hi, report)
    return report


def _sort_key(value):
    from solving import oo

    if value == oo:
        return math.inf
    if value == -oo:
        return -math.inf
    return float(value)


def _numeric(expr):
    import mpmath
    from parser_utils import x_sym

    from solving import lambdify

    mpmath.mp.dps = DIGITS
    return lambdify(x_sym, expr, "mpmath")


def _size(function, point) -> float | None:
    """|f(point)|, or None where it cannot be evaluated; inf for an infinite value."""
    import mpmath

    try:
        value = mpmath.mpc(function(mpmath.mpf(point)))
    except ZeroDivisionError:
        return math.inf
    except Exception:
        return None
    size = abs(value)
    if mpmath.isnan(size):
        return None
    if mpmath.isinf(size):
        return math.inf
    return size


# Points of the finite part of the interval.


def _points_and_gaps(expr, function, lo, hi, report):
    from numeric_methods import is_too_long_to_solve
    from parser_utils import x_sym
    from special_points import candidate_points

    from solving import FiniteSet, Interval, Union, sign
    from solving.calculus.util import continuous_domain

    # sign() is bounded; the real odd roots written as Abs(u)**(1/q)*sign(u) are
    # judged by their Abs part, which SymPy can analyse.
    try:
        if is_too_long_to_solve(expr):
            raise NotImplementedError  # tan(x)^2017 would be expanded.
        domain = continuous_domain(expr.replace(sign, lambda _arg: 1), x_sym, Interval(lo, hi))
    except Exception:
        # SymPy cannot name the domain; a pole found another way still decides.
        report["undetermined"] = True
        if lo.is_finite and hi.is_finite:
            for point in candidate_points(expr, float(lo), float(hi))[:MAX_POINTS]:
                report["points"].append(_classify(expr, function, point, lo, hi))
        return
    missing = Interval(lo, hi) - domain
    parts = missing.args if isinstance(missing, Union) else (missing,)
    points = []
    for part in parts:
        if isinstance(part, FiniteSet):
            points.extend(point for point in part if point.is_finite)
        elif part.measure > 0:
            report["gaps"].append(_interval_text(part))
            # The integrand is undefined beyond the gap's ends; judge the ends.
            points.extend(end for end in part.boundary if end.is_finite and lo < end < hi)
    if len(points) > MAX_POINTS:
        report["undetermined"] = True
    for point in sorted(set(points), key=_sort_key)[:MAX_POINTS]:
        report["points"].append(_classify(expr, function, point, lo, hi))


def _leading(expr, point, side, *, infinity=False):
    """``(p, k)`` when the integrand is like h^p log(h)^k in the distance h, or None.

    At infinity h is 1/|x|."""
    from parser_utils import x_sym

    from solving import Dummy, log

    h, log_h = Dummy("h", positive=True), Dummy("log(h)", negative=True)
    try:
        local = _beside(expr.subs(x_sym, side / h if infinity else point + side * h), h)
        if local is None:
            return None
        term = local.as_leading_term(h).xreplace({log(h): log_h, log(1 / h): -log_h})
        coefficient, power = term.as_coeff_exponent(h)
        if coefficient.has(h):
            return None
        coefficient, logs = coefficient.as_independent(log_h, as_Add=False)
        base, times = logs.as_base_exp()
        if logs == 1:
            times = logs - 1
        elif base not in (log_h, -log_h):
            return None
        if (
            coefficient.is_real
            and coefficient.is_finite
            and coefficient.is_nonzero
            and power.is_number
            and power.is_real
            and times.is_number
            and times.is_real
        ):
            return power, times
    except Exception:
        pass
    return None


def _beside(local, h):
    """The formula just beside the point: |g| as g or -g, and floor(g) and ceil(g) by their
    value there, or by g where that is endless. None where a step has neither: looking for
    a leading term then takes seconds."""
    from solving import Abs, ceiling, floor

    kinds = (Abs, floor, ceiling)
    for _ in range(12):
        # The innermost first.
        parts = [p for p in local.atoms(*kinds) if p.has(h) and not p.args[0].has(*kinds)]
        if not parts:
            return local
        for part in parts:
            inside = part.args[0]
            values = [inside.evalf(40, subs={h: d}) for d in ("1e-9", "1e-12", "1e-15")]
            if not all(value.is_real and value.is_finite for value in values):
                return None
            if isinstance(part, Abs):
                signs = {value.is_positive for value in values}
                if len(signs) != 1 or any(value.is_zero for value in values):
                    return None
                replacement = inside if signs == {True} else -inside
            elif 100 < abs(values[0]) < abs(values[1]) < abs(values[2]):
                replacement = inside
            else:
                near = {part.func(value) for value in values}
                if len(near) != 1:
                    return None
                replacement = near.pop()
            local = local.xreplace({part: replacement})
    return None


def _verdict(power, times) -> str:
    """h^p log(h)^k near h = 0: its integral is finite for p > -1, and for p = -1 when
    k < -1."""
    if power < -1 or (power == -1 and times >= -1):
        return "pole"
    return "integrable" if power < 0 or times > 0 else "bounded"


def _one_signed(function, c, side) -> bool:
    """Whether the values keep their sign, and grow, towards c. Waves such as
    sin(1/x)/x^(3/2) can have a finite integral however fast they grow."""
    import mpmath

    before, sign = 0, 0
    for step in range(25):
        distance = 10 ** (-3 - step / 5) * max(1.0, abs(c))
        try:
            value = mpmath.mpc(function(mpmath.mpf(c) + side * mpmath.mpf(distance)))
        except Exception:
            return False
        if mpmath.isnan(value.real) or abs(value.imag) > 1e-12 * (1 + abs(value.real)):
            return False
        now = mpmath.sign(value.real)
        if not now or (sign and now != sign) or abs(value.real) < before:
            return False
        before, sign = abs(value.real), now
    return True


def _classify(expr, function, point, lo, hi) -> dict:
    from solving import sstr

    if point == 0 and 0 in (lo, hi) and lo.is_finite and hi.is_finite:
        from rule_answers import reciprocal_wave

        if reciprocal_wave(expr, lo, hi) is not None:
            return {"text": "0", "x": 0.0, "kind": "conditional"}
    c = float(point)
    sides = []
    if c > _sort_key(lo):
        sides.append(-1)
    if c < _sort_key(hi):
        sides.append(1)
    worst = None
    for side in sides:
        if _steady(function, c, side):
            # A hole or a jump. The leading term would take a second and say the same.
            worst = worst or (0, "bounded", None)
            continue
        found = _leading(expr, point, side)
        if found is None:
            kind, order = growth(function, c, side)
            if kind == "pole" and not (order >= SURE_POLE and _one_signed(function, c, side)):
                kind = "unclear"
        else:
            order = -float(found[0])
            kind = _verdict(*found)
        if kind == "outside":
            continue
        rank = ("bounded", "integrable", "unclear", "pole").index(kind)
        if worst is None or rank > worst[0]:
            worst = (rank, kind, order)
    kind, order = ("bounded", None) if worst is None else worst[1:]
    entry = {"text": sstr(point), "x": c, "kind": kind}
    # exp(1/x) grows faster than every power, and the page reads strict JSON.
    if order is not None and math.isfinite(order):
        entry["order"] = round(order, 10)
    return entry


def _steady(function, c, side) -> bool:
    """Whether |f| hardly changes towards c, over eight powers of ten."""
    sizes = [_size(function, c + side * h * max(1.0, abs(c))) for h in (1e-4, 1e-8, 1e-12)]
    if any(size is None or size == math.inf for size in sizes):
        return False
    return max(sizes) - min(sizes) <= 1e-2 * max(sizes)


def growth(function, c, side):
    """How |f| behaves on one side of c: bounded, integrable, unclear or pole."""
    distances = (1e-4, 1e-6, 1e-8)
    sizes = [_size(function, c + side * h * max(1.0, abs(c))) for h in distances]
    if all(size is None for size in sizes):
        return "outside", None
    if any(size is None for size in sizes):
        return "unclear", None
    if any(size == math.inf for size in sizes):
        return "pole", math.inf
    if max(sizes) < 1e3 and sizes[-1] <= 1.5 * sizes[0] + 1:
        return "bounded", None
    if min(sizes) == 0:
        return "bounded", None
    orders = [
        math.log(float(sizes[i + 1] / sizes[i])) / math.log(distances[i] / distances[i + 1])
        for i in range(2)
    ]
    order = min(orders)
    if order >= POLE:
        return "pole", order
    if max(orders) <= INTEGRABLE:
        return ("integrable" if order > 0.02 else "bounded"), max(orders)
    return "unclear", order


# Infinite limits.


def _tails(expr, function, lo, hi, report):
    from symbolic_methods import _waves_run_away

    from solving import oo

    for end, sign in ((hi, 1), (lo, -1)):
        if end not in (oo, -oo):
            continue
        kind = "unclear"
        if not _waves_run_away(expr, 0.0, sign * math.inf):
            kind = _tail_kind(expr, function, sign)
        report["tails"].append({"end": "∞" if sign > 0 else "-∞", "kind": kind})


def _tail_kind(expr, function, sign):
    from parser_utils import x_sym

    from solving import Poly, exp

    if expr.func == exp and expr.args[0].is_polynomial(x_sym):
        polynomial = Poly(expr.args[0], x_sym)
        leading = polynomial.LC() * sign ** polynomial.degree()
        if polynomial.degree() > 0 and leading.is_negative:
            return "convergent"
        if leading.is_positive:
            return "divergent"
    found = _leading(expr, 0, sign, infinity=True)
    if found is not None:
        power, times = found
        return "convergent" if power > 1 or (power == 1 and times < -1) else "divergent"
    # Resolve slow exponentials before estimating a decay rate from the envelope.
    scale = 1.0
    for wave in expr.atoms(exp):
        rate = wave.args[0].diff(x_sym)
        if rate.is_number and rate.is_real and rate.is_nonzero:
            scale = max(scale, min(1e12, 1 / abs(float(rate))))
    return _tail(function, sign, scale)


def _tail(function, sign, scale=1.0):
    scales = (scale * 1e4, scale * 1e6, scale * 1e8)
    envelopes = []
    for scale in scales:
        samples = []
        for k in range(24):
            size = _signed(function, sign * scale * (1 + k / 37))
            if size is None:
                return "unclear"
            samples.append(size)
        envelopes.append(max(abs(s) for s in samples))
    if envelopes[-1] == 0:
        return "convergent"
    if min(envelopes) == 0:
        return "unclear"
    orders = [
        math.log(envelopes[i] / envelopes[i + 1]) / math.log(scales[i + 1] / scales[i])
        for i in range(2)
    ]
    if min(orders) >= TAIL_CONVERGES:
        return "convergent"

    return "unclear"


def _signed(function, point):
    import mpmath

    try:
        value = mpmath.mpc(function(mpmath.mpf(point)))
    except Exception:
        return None
    if not mpmath.isfinite(value.real) or abs(value.imag) > 1e-12 * (1 + abs(value.real)):
        return None
    return float(value.real) if abs(value.real) > 1e-300 else 0.0


def _decide(report):
    kinds = [point["kind"] for point in report["points"]]
    tails = [tail["kind"] for tail in report["tails"]]
    report["pole_inside"] = "pole" in kinds
    if "pole" in kinds or "divergent" in tails:
        report["convergence"] = "divergent"
    elif report.get("undetermined") or report["gaps"] or "unclear" in kinds or "unclear" in tails:
        report["convergence"] = "unknown"
    else:
        report["convergence"] = "convergent"


# Symmetry and period.


def _symmetry(expr, function, a, b, report):
    from parser_utils import x_sym

    from solving import oo, simplify

    if a != -b:
        return
    reach = 5.0 if b in (oo, -oo) else min(5.0, abs(float(b)))
    samples = [reach * t for t in (0.137, 0.291, 0.418, 0.553, 0.689, 0.811, 0.937)]
    for kind, sign in (("odd", 1), ("even", -1)):
        if all(_matches(function, t, sign) for t in samples):
            report["symmetry"] = kind
            break
    if report["symmetry"] != "odd" or b in (oo, -oo) or report["convergence"] != "convergent":
        return
    # 0 is shown as an exact value only when the symmetry is proved.
    try:
        proved = simplify(expr.subs(x_sym, -x_sym) + expr) == 0
    except Exception:
        proved = False
    report["zero_by_symmetry"] = bool(proved)


def _matches(function, t, sign):
    """f(-t) = -f(t) (sign 1) or f(-t) = f(t) (sign -1), at 30 digits."""
    import mpmath

    try:
        left, right = mpmath.mpc(function(mpmath.mpf(-t))), mpmath.mpc(function(mpmath.mpf(t)))
    except Exception:
        return False
    if not (mpmath.isfinite(left) and mpmath.isfinite(right)):
        return False
    return abs(left + sign * right) <= mpmath.mpf(10) ** -20 * (1 + abs(right))


def common_period(expr):
    """A period of a formula that uses x only inside sin(k*x + c) and the like, or None.

    SymPy's own search simplifies the formula first, which takes half a minute
    for sin(64*x)^2.
    """
    from parser_utils import x_sym

    from solving import Dummy, cot, pi, tan
    from solving.functions.elementary.trigonometric import TrigonometricFunction

    periods, hidden = [], {}
    for wave in expr.atoms(TrigonometricFunction):
        rate = wave.args[0].diff(x_sym)
        if rate == 0 or rate.has(x_sym) or not rate.is_real:
            continue
        periods.append((pi if isinstance(wave, (tan, cot)) else 2 * pi) / abs(rate))
        hidden[wave] = Dummy()
    if not periods or expr.xreplace(hidden).has(x_sym):
        return None
    ratios = [each / periods[0] for each in periods]
    if not all(ratio.is_Rational for ratio in ratios):
        return None
    numerator = math.lcm(*(int(ratio.p) for ratio in ratios))
    denominator = math.gcd(*(int(ratio.q) for ratio in ratios))
    period = periods[0] * numerator / denominator
    # sin(x)^2 and |sin(x)| repeat after half the period of sin(x).
    half = period / 2
    return half if expr.subs(x_sym, x_sym + half) == expr else period


def _period(expr, lo, hi, report):
    from solving import nsimplify, oo, sstr

    try:
        period = common_period(expr)
    except Exception:
        return
    if period is None or not period.is_positive:
        return
    report["period"] = sstr(period)
    if lo in (oo, -oo) or hi in (oo, -oo):
        return
    ratio = nsimplify((hi - lo) / period)
    if ratio.is_Integer and ratio >= 1:
        report["periods"] = int(ratio)


# The domain of an antiderivative, and readable sets.


def _domain(expr):
    from numeric_methods import is_too_long_to_solve
    from parser_utils import x_sym

    from solving import S
    from solving.calculus.util import continuous_domain

    try:
        if is_too_long_to_solve(expr):
            return None
        domain = continuous_domain(expr, x_sym, S.Reals)
    except Exception:
        return None
    if domain == S.Reals:
        return None
    return _set_text(domain)


def _set_text(value):
    from solving import Interval, Union

    parts = value.args if isinstance(value, Union) else (value,)
    if not all(isinstance(part, Interval) for part in parts) or len(parts) > 6:
        return None
    return " ∪ ".join(_interval_text(part) for part in parts)


def _interval_text(part):
    from solving import oo, sstr

    def end(value):
        if value == oo:
            return "∞"
        if value == -oo:
            return "-∞"
        return sstr(value)

    left = "(" if part.left_open else "["
    right = ")" if part.right_open else "]"
    return f"{left}{end(part.start)}, {end(part.end)}{right}"


# Sentences for the result view.


def analysis_lines(report) -> list[dict[str, str]]:
    """The report as short sentences, each with a class: warning, ok or plain."""
    if not report:
        return []
    if report.get("kind") == "indefinite":
        domain = report.get("domain")
        if not domain:
            return []
        return [
            _line(
                f"The integrand is continuous on {_pretty(domain)}. "
                "The antiderivative holds on each of these intervals, "
                "with its own constant on each."
            )
        ]
    lines = []
    for point in report.get("points", []):
        where = f"x = {_pretty(point['text'])}"
        kind = point["kind"]
        if kind == "pole":
            lines.append(
                _line(
                    f"Pole at {where}: the integrand grows at least like 1/|x − c|, "
                    "so the integral diverges there.",
                    "warning",
                )
            )
        elif kind == "conditional":
            lines.append(
                _line(
                    "At x = 0, t = 1/x gives an oscillating tail with decreasing "
                    "amplitude tending to zero. It converges conditionally by Dirichlet’s test."
                )
            )
        elif kind == "integrable":
            order = point.get("order")
            growth = f" (it grows like |x − c|^−{order:.10g})" if order and order < 1 else ""
            lines.append(
                _line(f"Integrable singularity at {where}{growth}: the area near it is finite.")
            )
        elif kind == "bounded":
            lines.append(
                _line(
                    f"The integrand is undefined or jumps at {where} but stays bounded, "
                    "which does not change the integral."
                )
            )
        else:
            lines.append(
                _line(
                    f"Local growth near {where} alone does not establish convergence or divergence."
                )
            )
    for gap in report.get("gaps", []):
        lines.append(_line(f"The integrand is not real on {_pretty(gap)}.", "warning"))
    for tail in report.get("tails", []):
        end = f"x → {tail['end']}"
        sentence = {
            "convergent": f"As {end} the integrand decays faster than 1/|x|: that end converges.",
            "divergent": f"As {end} the integrand does not decay faster than 1/|x|: "
            "the integral diverges.",
            "unclear": f"As {end} the integrand decays too slowly or oscillates to decide "
            "from its size alone.",
        }[tail["kind"]]
        lines.append(_line(sentence, "warning" if tail["kind"] == "divergent" else "plain"))
    if not any(report.get(key) for key in ("points", "gaps", "tails", "undetermined")):
        lines.append(_line("The integrand is continuous on the whole interval.", "ok"))
    symmetry = report.get("symmetry")
    if symmetry == "odd":
        if report.get("zero_by_symmetry"):
            lines.append(
                _line(
                    "Odd integrand, f(−x) = −f(x), on an interval symmetric about 0: "
                    "the two halves cancel and the integral is 0.",
                    "ok",
                )
            )
        else:
            lines.append(
                _line(
                    "Odd integrand on an interval symmetric about 0. The halves cancel only "
                    "when each half converges on its own."
                )
            )
    elif symmetry == "even":
        lines.append(
            _line(
                "Even integrand, f(−x) = f(x), on an interval symmetric about 0: "
                "the integral is twice the integral from 0 to the upper limit."
            )
        )
    if report.get("period"):
        period = _pretty(report["period"])
        count = report.get("periods")
        if count:
            span = "one full period" if count == 1 else f"{count} full periods"
            lines.append(
                _line(
                    f"Periodic with period {period}. The interval covers {span}, so the "
                    f"integral is {'' if count == 1 else f'{count} times '}"
                    "the integral over any one period."
                )
            )
        else:
            lines.append(_line(f"Periodic with period {period}."))
    ordered = [line for line in lines if line["class"] == "warning"]
    ordered += [line for line in lines if line["class"] != "warning"]
    return ordered


def _line(text, kind="plain"):
    return {"text": text, "class": kind}


def _pretty(text):
    return (
        str(text)
        .replace("**", "^")
        .replace("*", "·")
        .replace("sqrt", "√")
        .replace("pi", "π")
        .replace("-", "−")
    )


__all__ = ["ANALYSIS_SECONDS", "analysis_lines", "analyze", "analyze_bounds"]
