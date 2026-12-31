"""floor, ceil and mod: where they jump, and exact integrals across the jumps."""

from __future__ import annotations

import math
from functools import lru_cache
from itertools import pairwise

# More jumps than this are not listed for a formula such as floor(x), whose
# jumps are evenly spaced, or for one that has to be solved, such as floor(x^2).
MAX_EVEN_JUMPS = 1000
MAX_SOLVED_JUMPS = 64
# An exact sum over more pieces than this is left to the numerical methods.
MAX_EXACT_PIECES = 200


def jump_points(expr, lower, upper) -> list:
    """Expressions for the jumps of floor, ceil and sign inside (lower, upper), in order."""
    lo, hi = sorted((float(lower), float(upper)))
    if not (math.isfinite(lo) and math.isfinite(hi)) or lo == hi:
        return []
    return list(_jump_points(expr, lo, hi))


@lru_cache(maxsize=512)
def _jump_points(expr, lo, hi):
    from numeric_methods import find_symbolic_singularities
    from parser_utils import x_sym

    from solving import ceiling, floor, sign

    found = {}
    for part in expr.atoms(floor, ceiling, sign):
        argument = part.args[0]
        if not argument.has(x_sym):
            continue
        if isinstance(part, sign):
            points = find_symbolic_singularities(1 / argument, lo, hi, symbolic=True)
        else:
            points = _integer_crossings(argument, lo, hi)
        for point in points:
            value = float(point)
            if lo < value < hi:
                found.setdefault(value, point)
    return tuple(found[value] for value in sorted(found))


def _integer_crossings(argument, lo, hi):
    """Where ``argument`` takes an integer value on [lo, hi]; none when there are too many."""
    from numeric_methods import (
        build_numeric_callable,
        find_symbolic_singularities,
        numeric_values,
    )
    from parser_utils import x_sym

    import calengine as np

    slope = argument.diff(x_sym)
    if slope.is_number and slope.is_real and slope != 0:
        offset = argument.subs(x_sym, 0)
        ends = sorted(float(slope * end + offset) for end in (lo, hi))
        first, last = math.ceil(ends[0]), math.floor(ends[1])
        if last - first > MAX_EVEN_JUMPS:
            return []
        return [(n - offset) / slope for n in range(first, last + 1)]
    with np.errstate(all="ignore"):
        samples = numeric_values(build_numeric_callable(argument), np.linspace(lo, hi, 2001))
    samples = samples[np.isfinite(samples)]
    if not len(samples):
        return []
    first, last = math.floor(float(np.min(samples))), math.ceil(float(np.max(samples)))
    if last - first > MAX_SOLVED_JUMPS:
        return []
    points = []
    for n in range(first, last + 1):
        points += find_symbolic_singularities(1 / (argument - n), lo, hi, symbolic=True)
    return points


def has_unlisted_jumps(expr, lower, upper) -> bool:
    """Whether a floor or ceil jumps so often that ``jump_points`` leaves it out. A rule that
    samples such a formula sees noise, and may call it converged."""
    from numeric_methods import build_numeric_callable, numeric_values
    from parser_utils import x_sym

    import calengine as np
    from solving import ceiling, floor

    lo, hi = sorted((float(lower), float(upper)))
    if not (math.isfinite(lo) and math.isfinite(hi)) or lo == hi:
        return False
    for part in expr.atoms(floor, ceiling):
        argument = part.args[0]
        if not argument.has(x_sym):
            continue
        slope = argument.diff(x_sym)
        even = slope.is_number and slope.is_real
        with np.errstate(all="ignore"):
            values = numeric_values(build_numeric_callable(argument), np.linspace(lo, hi, 2001))
        values = values[np.isfinite(values)]
        if len(values) and np.max(values) - np.min(values) > (
            MAX_EVEN_JUMPS if even else MAX_SOLVED_JUMPS
        ):
            return True
    return False


def integrate_steps(expr, lower, upper, integrate):
    """The exact ∫ of a formula with floor or ceil, piece by piece, or None.

    Between two jumps each floor or ceil is a constant, so ``integrate`` gets an
    ordinary formula. ``None`` when there is nothing to do here or a piece has no
    exact form.
    """
    from parser_utils import x_sym

    from solving import Integral, ceiling, floor

    if not expr.has(floor, ceiling) or not (lower.is_finite and upper.is_finite):
        return None
    lo, hi = sorted((lower, upper), key=float)
    steps = [part for part in expr.atoms(floor, ceiling) if part.has(x_sym)]
    if any(part.args[0].has(floor, ceiling) for part in steps):
        return None
    ends = [lo, *jump_points(expr, lo, hi), hi]
    if len(ends) > MAX_EXACT_PIECES + 1:
        return None
    total = 0
    for left, right in pairwise(ends):
        inside = [left + (right - left) * share for share in (0.01, 0.31, 0.5, 0.77, 0.99)]
        constants = {}
        for part in steps:
            values = {int(part.subs(x_sym, point.evalf())) for point in inside}
            if len(values) != 1:
                return None  # A jump that was not found lies inside this piece.
            constants[part] = values.pop()
        piece = integrate(expr.xreplace(constants), (x_sym, left, right))
        if piece.has(Integral):
            return None
        total += piece
    return total if lower == lo else -total


__all__ = ["integrate_steps", "jump_points"]
