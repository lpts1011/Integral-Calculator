"""Points where the integrand is singular but the integral is not.

x/sin(x) has a hole at 0, 1/(1 + exp(1/x)) jumps there and 1/sqrt(|x|) is
infinite there, yet all three have an ordinary integral across 0. The
numerical methods split the interval at such a point and use the one-sided
limits as the end values; a real pole is still refused.
"""

from __future__ import annotations

import contextlib
import math
from dataclasses import dataclass
from functools import lru_cache

# More special points than this are not examined.
MAX_POINTS = 64
_DIGITS = 80
# Close enough for a limit, with digits to spare for cancellation next to the point.
_LIMIT_DISTANCE = "1e-20"


@dataclass(frozen=True)
class SpecialPoint:
    x: float
    kind: str  # "bounded" (a hole or a jump) or "integrable" (infinite, but convergent)
    left: float | None  # One-sided limits; None outside the interval or where infinite.
    right: float | None


class SingularIntegrand(ValueError):
    def __init__(self, points):
        self.points = tuple(points)
        shown = ", ".join(f"{point:.6g}" for point in self.points[:5])
        super().__init__(
            f"Function has a singularity inside the interval near x={shown}. "
            "Split the interval or use a different method."
        )


def special_points(expr, lower, upper) -> tuple[SpecialPoint, ...]:
    """The special points on [lower, upper], in order; SingularIntegrand for a pole inside.

    A pole at a limit is left out: the caller's quadrature or the analysis judges it.
    """
    lo, hi = sorted((float(lower), float(upper)))
    if not (math.isfinite(lo) and math.isfinite(hi)) or lo == hi:
        return ()
    found, poles = _examine(expr, lo, hi)
    if poles:
        raise SingularIntegrand(poles)
    return found


@lru_cache(maxsize=512)
def _examine(expr, lo, hi):
    from parser_utils import as_fractions

    from solving import Float

    if expr.has(Float):
        # 0.3 must be the same point in the formula and in the list of points.
        expr = as_fractions(expr)
    ordered = candidate_points(expr, lo, hi)
    if not ordered:
        return (), ()
    evaluate = _real_function(expr)
    found, poles = [], []
    for point in ordered[:MAX_POINTS]:
        kind, left, right = _judge(evaluate, point, lo, hi, expr)
        x = float(point)
        if kind == "pole":
            if x not in (lo, hi):
                poles.append(x)
        else:
            found.append(SpecialPoint(x, kind, left, right))
    if len(ordered) > MAX_POINTS:
        poles = poles or [float(point) for point in ordered]
    return tuple(found), tuple(poles)


def candidate_points(expr, lo, hi) -> list:
    """Expressions for the points of [lo, hi] where the formula may have no value."""
    from numeric_methods import find_symbolic_singularities

    points = set(find_symbolic_singularities(expr, lo, hi, symbolic=True))
    for argument in _hidden_arguments(expr):
        points.update(find_symbolic_singularities(1 / argument, lo, hi, symbolic=True))
    points.update(_undefined_samples(expr, lo, hi, [float(point) for point in points]))
    return sorted(points, key=float)


def _undefined_samples(expr, lo, hi, known):
    """Sample points where the function has no value and that no formula gave.

    More than a few mean that a whole stretch is undefined, not single points.
    """
    from numeric_methods import build_numeric_callable, numeric_values

    import calengine as np
    from solving import nsimplify

    samples = np.linspace(lo, hi, 101).tolist() + [(lo + hi) / 2]
    samples += [0.0] if lo <= 0 <= hi else []
    nodes = np.array(sorted(set(samples)))
    try:
        with np.errstate(all="ignore"):
            values = numeric_values(build_numeric_callable(expr), nodes)
    except Exception:
        return []
    undefined = [x for x in nodes[~np.isfinite(values)].tolist() if x not in known]
    return [nsimplify(x, rational=True) for x in undefined] if len(undefined) <= 4 else []


def _hidden_arguments(expr):
    """Arguments inside |…| or sign(…) whose zeros the symbolic search overlooks."""
    from parser_utils import x_sym

    from solving import Abs, Pow, log, sign

    found = set()
    for part in expr.atoms(Pow, log):
        if isinstance(part, Pow):
            if not (part.exp.is_number and part.exp.is_negative):
                continue
            base = part.base
        else:
            base = part.args[0]
        if base.has(Abs, sign) and base.has(x_sym):
            while isinstance(base, (Abs, sign)):
                base = base.args[0]
            found.add(base)
    return found


def _real_function(expr):
    import mpmath
    from parser_utils import x_sym

    from solving import lambdify

    function = lambdify(x_sym, expr, "mpmath")

    def evaluate(x):
        value = mpmath.mpmathify(function(x))
        size = mpmath.mpf(10) ** -30 * (1 + abs(value))
        if mpmath.isfinite(value) and abs(mpmath.im(value)) > size:
            raise ValueError("not real")
        return mpmath.re(value)

    return evaluate


def _judge(evaluate, point, lo, hi, expr):
    """(kind, left limit, right limit) at one point; kind "pole" when it cannot be crossed."""
    import mpmath
    from integral_analysis import _near, _side_kind, _waves_too_fast, growth

    from solving import Dummy

    h = Dummy("h", positive=True)
    x = float(point)
    limits = {-1: None, 1: None}
    kind = "bounded"
    with mpmath.workdps(_DIGITS):
        center = mpmath.mpmathify(point.evalf(_DIGITS))
        for side in (-1, 1):
            if (side < 0 and x <= lo) or (side > 0 and x >= hi):
                continue
            if _waves_too_fast(_near(expr, point, side, h), h):
                # One value of sin(exp(1/x)) near 0 takes minutes.
                behaviour = "unclear"
            else:
                behaviour, _order = growth(evaluate, center, side)
            if behaviour not in ("bounded", "integrable"):
                # exp(-1e-9/x)/x^2 grows like a pole until very close to 0.
                behaviour, _order = _side_kind(expr, evaluate, point, side)
                if behaviour not in ("bounded", "integrable"):
                    return "pole", None, None
                behaviour = "integrable"
            if behaviour == "integrable":
                kind = "integrable"
                continue
            try:
                value = float(evaluate(center + side * mpmath.mpf(_LIMIT_DISTANCE)))
            except Exception:
                return "pole", None, None
            if not math.isfinite(value):
                return "pole", None, None
            limits[side] = value
    return kind, limits[-1], limits[1]


def split_points(expr, lower, upper) -> list[float]:
    """Where the numerical methods split [lower, upper]: formula changes, jumps, special points."""
    from interval_utils import find_piecewise_breakpoints
    from step_functions import jump_points

    lo, hi = sorted((float(lower), float(upper)))
    points = set(find_piecewise_breakpoints(expr, lower, upper))
    points.update(float(point) for point in jump_points(expr, lower, upper))
    with contextlib.suppress(ValueError):
        points.update(point.x for point in special_points(expr, lower, upper))
    return sorted(point for point in points if lo < point < hi)


def kinks(expr, lower, upper, *, symbolic=False) -> list:
    """Where |…|, sign(…), Min or Max changes its formula inside (lower, upper)."""
    from numeric_methods import find_symbolic_singularities
    from parser_utils import x_sym
    from root_substitution import signed_root_zeros

    from solving import Abs, Max, Min, sign

    lo, hi = sorted((float(lower), float(upper)))
    differences = {part.args[0] for part in expr.atoms(Abs, sign)}
    for part in expr.atoms(Min, Max):
        args = part.args
        differences.update(p - q for i, p in enumerate(args) for q in args[i + 1 :])
    found = {}
    for difference in differences:
        if difference.has(x_sym):
            points = list(find_symbolic_singularities(1 / difference, lo, hi, symbolic=True))
            with contextlib.suppress(Exception):
                points += signed_root_zeros(difference)
            for point in points:
                found.setdefault(float(point), point)
    return [found[x] if symbolic else x for x in sorted(found) if lo < x < hi]


def _finite_at(function, x):
    from numeric_methods import numeric_scalar

    try:
        return math.isfinite(numeric_scalar(function, x))
    except Exception:
        return False


def piece_function(expr, function, left, right, points):
    """``function`` for one piece of the interval, with its own side's value at each end.

    ``points`` are the ends of pieces inside the interval. A branch value at a
    jump has zero measure, so a rule that samples the ends uses the limit from
    inside its own piece.
    """
    import calengine as np
    from solving import Piecewise, ceiling, floor, sign

    try:
        special = {point.x: point for point in special_points(expr, left, right)}
    except ValueError:
        special = {}
    ends = {}
    for end, other in ((left, right), (right, left)):
        point = special.get(end)
        if point is not None:
            limit = point.right if other > end else point.left
            if limit is not None:
                ends[end] = limit
    # A formula with jumps may jump at a limit too: floor(10*x) on [0, 1] ends at 9, not 10.
    steps = expr.has(Piecewise, ceiling, floor, sign)
    inner = [
        end
        for end in (left, right)
        if end not in ends and (end in points or steps and _finite_at(function, end))
    ]
    if not ends and not inner:
        return function

    # Far enough inside that rounding in floor(10*x) cannot land on the other side.
    nudge = min(1e-12 * max(1.0, abs(left), abs(right)), 1e-6 * abs(right - left))
    beside = {
        end: end + (nudge if other > end else -nudge)
        for end, other in ((left, right), (right, left))
        if end in inner
    }

    def piece(values):
        if isinstance(values, float) and values != left and values != right:
            return function(values)
        nodes = np.asarray(values, dtype=float)
        for end, near in beside.items():
            nodes = np.where(nodes == end, near, nodes)
        with np.errstate(all="ignore"):
            result = np.asarray(function(nodes), dtype=float)
        for end, limit in ends.items():
            result = np.where(nodes == end, limit, result)
        return result

    piece.expression = expr
    return piece


__all__ = [
    "SingularIntegrand",
    "SpecialPoint",
    "candidate_points",
    "kinks",
    "piece_function",
    "special_points",
    "split_points",
]
