"""The last lines of a definite integral when F(b) − F(a) alone does not do.

An antiderivative can be undefined at an end, or jump where the integrand is fine
(tan(x/2) at π); an absolute value changes its formula inside the interval; and a
divergent integral needs a reason. Every value found here is compared with the
calculated result by the caller.
"""

from __future__ import annotations

from solving import (
    Abs,
    AccumBounds,
    Add,
    FiniteSet,
    Interval,
    Mul,
    S,
    Symbol,
    ceiling,
    cot,
    csc,
    floor,
    latex,
    limit,
    oo,
    pi,
    sec,
    sign,
    simplify,
    solveset,
    tan,
    zoo,
)

_PIECES = 6


class _Formula:
    """One formula twice: for the page and, in plain text, for the Show Steps window."""

    def __init__(self, shown, text):
        self.shown, self.text = shown, text

    def __add__(self, other):
        return _Formula(self.shown + other.shown, self.text + other.text)


def _step(key, *parts, why=None):
    formula = sum(parts[1:], parts[0])
    step = {"key": key, "latex": formula.shown, "text": formula.text.strip()}
    return step | ({"why": why} if why else {})


def _joined(formulas, sign, text):
    formulas, between = list(formulas), _Formula(sign, text)
    total = formulas[0]
    for formula in formulas[1:]:
        total = total + between + formula
    return total


def _value(expr):
    return _Formula(latex(expr), _plain(expr))


def _bracket(expr):
    return _Formula(rf"\left({latex(expr)}\right)", f"({_plain(expr)})")


def _integral(f, a, b, x):
    return _Formula(
        rf"\int_{{{latex(a)}}}^{{{latex(b)}}} {latex(f)}\,d{latex(x)}",
        f"∫[{_plain(a)}, {_plain(b)}] {_plain(f)} d{x}",
    )


def _limit(point, side, letter="x"):
    if point in (oo, -oo):
        side = ""
    return _Formula(
        rf"\lim_{{{letter}\to {latex(point)}{f'^{{{side}}}' if side else ''}}}",
        f"lim {letter}→{_plain(point)}{side} ",
    )


_EQUALS = _Formula("=", " = ")
_MINUS = _Formula("-", " − ")
_F = _Formula("F(x)", "F(x)")


def _before(a, b) -> bool:
    """a < b for certain; a comparison SymPy cannot decide is no yes."""
    return (a < b) is S.true or (a < b) is True


def _affine(expr, x):
    slope = expr.diff(x)
    return slope if slope.is_real and slope != 0 and not slope.has(x) else None


def jumps_of(primitive, x, lo, hi):
    """Where tan, cot, sec, csc or sign in an antiderivative break, from lo to hi."""
    found = set()
    for node in primitive.atoms(tan, cot, sec, csc):
        slope = _affine(node.args[0], x)
        if slope is None:
            return None
        start = pi / 2 if isinstance(node, (tan, sec)) else S.Zero
        first, last = sorted((node.args[0].subs(x, end) - start) / pi for end in (lo, hi))
        for k in range(int(ceiling(first)), int(floor(last)) + 1):
            found.add(simplify((k * pi + start - node.args[0].subs(x, 0)) / slope))
            if len(found) > _PIECES + 1:
                return None
    for node in primitive.atoms(sign):
        zeros = zeros_between(node.args[0], x, lo, hi)
        if zeros is None:
            return None
        found.update(zeros)
    return sorted(found, key=float)


def zeros_between(expr, x, lo, hi):
    """The zeros of ``expr`` from lo to hi, or None when they cannot be listed."""
    real = Symbol("x", real=True)
    try:
        zeros = solveset(expr.subs(x, real), real, Interval(lo, hi))
    except Exception:
        return None
    if zeros is S.EmptySet:
        return []
    if not isinstance(zeros, FiniteSet) or len(zeros) > _PIECES:
        return None
    return sorted(zeros, key=float)


def _finite(value):
    return value.is_finite is True and value.is_extended_real is not False


def _end_value(primitive, x, point, side, broken):
    """F at one end of a piece, and whether it had to be a limit."""
    if point not in broken:
        value = simplify(primitive.subs(x, point))
        if value.is_finite is True:
            return value, False
    return simplify(limit(primitive, x, point, dir=side)), True


def evaluated(primitive, integrand, lower, upper, x, singular=(), shown=None):
    """``(value, lines)`` of ∫ integrand from its antiderivative, by limits and in pieces.

    ``singular`` are points inside where the integrand is infinite: F(b) − F(a) needs a
    continuous integrand, so each side is taken by itself. ``shown`` is how F is written.

    None when the plain F(upper) − F(lower) is all there is to say, or nothing works.
    """
    if not _before(lower, upper):
        return None
    broken = jumps_of(primitive, x, lower, upper)
    if broken is None:
        return None
    broken = sorted({*broken, *singular}, key=float)
    inside = [point for point in broken if _before(lower, point) and _before(point, upper)]
    ends = [lower, *inside, upper]
    pieces, by_limit = [], False
    for a, b in zip(ends, ends[1:], strict=False):
        low, first = _end_value(primitive, x, a, "+", broken)
        high, second = _end_value(primitive, x, b, "-", broken)
        if not (_finite(low) and _finite(high)):
            return None
        by_limit = by_limit or first or second
        pieces.append((a, b, low, high, first, second))
    unbounded = [end for end in (lower, upper) if not _finite(integrand.subs(x, end))]
    if not (by_limit or unbounded or inside):
        return None
    value = simplify(Add(*(high - low for _, _, low, high, _, _ in pieces)))
    lines = [_step("step_antiderivative", _F, _EQUALS, _value(shown or primitive))]
    if inside:
        places = ", ".join(f"x = {_plain(point)}" for point in inside)
        reason = (
            f"The integrand is infinite at {places}, so split there and take the limit of F from "
            "each side. The limits are finite, so both parts converge."
            if any(point in singular for point in inside)
            else f"F jumps at {places}, although the integrand does not. F(b) − F(a) is only "
            "right where F is continuous, so split there."
        )
        lines.append(
            _step(
                "step_split_jump",
                _integral(integrand, lower, upper, x),
                _EQUALS,
                _joined((_integral(integrand, a, b, x) for a, b, *_ in pieces), "+", " + "),
                why=reason,
            )
        )
    for a, b, low, high, first, second in pieces:
        top = _at(b, "-", second or b in unbounded)
        bottom = _at(a, "+", first or a in unbounded)
        if unbounded and not inside:
            places = " and ".join(f"x = {_plain(end)}" for end in unbounded)
            why = (
                f"The integrand is unbounded at {places}, so the integral is a limit there. "
                "The limit is finite, so it converges."
            )
        elif first or second:
            why = (
                "Where F itself is not defined at an end, take its limit from inside the interval."
            )
        else:
            why = None
        lines.append(
            _step(
                "step_evaluate_limits" if first or second or unbounded else "step_substitute",
                top,
                _MINUS,
                bottom,
                _EQUALS,
                _value(high),
                _MINUS,
                _bracket(low),
                why=why,
            )
        )
    lines.append(_step("step_simplify", _EQUALS, _value(value)))
    return value, lines


def _at(point, side, by_limit):
    if by_limit:
        return _limit(point, side) + _F
    return _Formula(rf"F\!\left({latex(point)}\right)", f"F({_plain(point)})")


def _plain(expr):
    return str(expr).replace("**", "^").replace("*", "·").replace("pi", "π").replace("oo", "∞")


def split_at_signs(expr, lower, upper, x, derive):
    """``(value, lines)`` of an integral with |g|, split where a g changes its sign."""
    absolute = expr.atoms(Abs)
    if not absolute or not _before(lower, upper):
        return None
    points = set()
    for node in absolute:
        zeros = zeros_between(node.args[0], x, lower, upper)
        if zeros is None:
            return None
        points.update(zeros)
    ends = [lower, *sorted(points - {lower, upper}, key=float), upper]
    if len(ends) > _PIECES + 1:
        return None
    pieces, lines, known = [], [], []
    for a, b in zip(ends, ends[1:], strict=False):
        middle = b - 1 if a == -oo else a + 1 if b == oo else (a + b) / 2
        signs = {node: node.args[0] * sign(node.args[0].subs(x, middle)) for node in absolute}
        integrand = expr.xreplace(signs)
        primitive = next(
            (factor * F for f, F in known for factor in (1, -1) if factor * f == integrand), None
        )
        if primitive is None:
            lesson = derive(integrand)
            if lesson is None:
                return None
            primitive, steps = lesson
            known.append((integrand, primitive))
            lines.extend(steps)
        low, _ = _end_value(primitive, x, a, "+", ())
        high, _ = _end_value(primitive, x, b, "-", ())
        if not (_finite(low) and _finite(high)):
            return None
        pieces.append((a, b, integrand, primitive, simplify(high - low)))
    names = ", ".join(_plain(node.args[0]) for node in sorted(absolute, key=str))
    places = ", ".join(f"x = {_plain(point)}" for point in ends[1:-1])
    where = f"{names} changes sign at {places}" if places else f"{names} keeps one sign here"
    start = _step(
        "step_split_sign",
        _integral(expr, lower, upper, x),
        _EQUALS,
        _joined((_integral(f, a, b, x) for a, b, f, _, _ in pieces), "+", " + "),
        why=f"{where}. |A| is A where A ≥ 0 and −A where A < 0, so each part has one formula.",
    )
    values = [
        _step(
            "step_piece_value",
            _integral(f, a, b, x),
            _Formula(
                rf"=\left[{latex(F)}\right]_{{{latex(a)}}}^{{{latex(b)}}}=",
                f" = [{_plain(F)}] from {_plain(a)} to {_plain(b)} = ",
            ),
            _value(v),
        )
        for a, b, f, F, v in pieces
    ]
    value = simplify(Add(*(v for *_, v in pieces)))
    total = _joined((_value(v) for *_, v in pieces), "+", " + ")
    return value, [
        start,
        *lines,
        *values,
        _step("step_simplify", total, _EQUALS, _value(value)),
    ]


# --- Divergence ---------------------------------------------------------------


def divergence(expr, lower, upper, x, poles, derive):
    """The lines that show why the integral has no finite value; [] when none is found."""
    lo, hi = (lower, upper) if _before(lower, upper) else (upper, lower)
    places = [(c, side) for c in poles for side in ("-", "+") if _inside(c, side, lo, hi)]
    places += [(end, side) for end, side in ((hi, "-"), (lo, "+")) if end in (oo, -oo)]
    lesson = derive(expr)
    for c, side in places:
        lines = _by_antiderivative(expr, x, c, side, lo, hi, lesson) if lesson else None
        if lines is None:
            lines = _by_comparison(expr, x, c, side)
        if lines is None:
            continue
        a, b = (lo, c) if side == "-" else (c, hi)
        if lo in (oo, -oo) and hi in (oo, -oo) and c in (lo, hi):
            a, b = (S.Zero, c) if c == hi else (c, S.Zero)
        start = [_step("step_setup", _integral(expr, lower, upper, x))]
        if (a, b) != (lo, hi):
            middle = c if c not in (oo, -oo) else S.Zero
            reason = (
                f"The integrand is unbounded at x = {_plain(c)}, inside the interval. Both parts "
                "must have a finite value."
                if c not in (oo, -oo)
                else "Both infinite ends must give a finite value on their own."
            )
            start.append(
                _step(
                    "step_split_pole",
                    _integral(expr, lo, middle, x),
                    _Formula(r"\quad\text{and}\quad ", " and "),
                    _integral(expr, middle, hi, x),
                    why=reason,
                )
            )
        t = Symbol("t")
        moving = _integral(expr, a, t, x) if side == "-" else _integral(expr, t, b, x)
        start.append(
            _step(
                "step_improper_limit",
                _integral(expr, a, b, x),
                _EQUALS,
                _limit(c, side, "t"),
                moving,
                why=None
                if c in (oo, -oo)
                else f"The integrand is unbounded at x = {_plain(c)}, so the integral is defined "
                "as a limit that approaches it.",
            )
        )
        return [*start, *lines]
    return []


def _inside(c, side, lo, hi):
    return bool(lo < c <= hi) if side == "-" else bool(lo <= c < hi)


def _by_antiderivative(expr, x, c, side, lo, hi, lesson):
    primitive, steps = lesson
    try:
        end = limit(primitive, x, c, dir=side)
    except Exception:
        return None
    left = _limit(c, side) + _F
    if isinstance(end, AccumBounds):
        last = _step(
            "step_diverges",
            left,
            _Formula(r"\ \text{does not exist}", " does not exist"),
            why=f"F keeps moving between {_plain(end.min)} and {_plain(end.max)} and approaches no "
            "single value, so the integral has no value.",
        )
    elif end in (oo, -oo, zoo) or end.is_infinite:
        shown, text = {oo: (r"\infty", "∞"), -oo: (r"-\infty", "−∞")}.get(end, (r"\pm\infty", "±∞"))
        last = _step(
            "step_diverges",
            left,
            _EQUALS,
            _Formula(shown, text),
            why="The limit is not finite, so this integral has no finite value: it diverges.",
        )
    else:
        return None
    return [*steps, _step("step_antiderivative", _F, _EQUALS, _value(primitive)), last]


def _by_comparison(expr, x, c, side):
    """Without an antiderivative: compare with 1/(x − c), or with 1/x at infinity."""
    other = x if c in (oo, -oo) else x - c
    try:
        ratio = limit(Mul(other, expr), x, c, dir=side)
    except Exception:
        return None
    if ratio.is_zero is not False or isinstance(ratio, AccumBounds) or ratio.has(S.NaN):
        return None
    size = (
        "grows faster than"
        if c not in (oo, -oo) and ratio.is_infinite
        else ("falls more slowly than" if ratio.is_infinite else "behaves like a multiple of")
    )
    simple = "1/x" if c in (oo, -oo) else f"1/{_plain(other) if c == 0 else f'({_plain(other)})'}"
    return [
        _step(
            "step_diverges",
            _limit(c, side),
            _value(Mul(other, expr, evaluate=False)),
            _EQUALS,
            _value(ratio),
            why=f"The integrand {size} {simple} there, and the integral of {simple} diverges.",
        )
    ]


__all__ = ["divergence", "evaluated", "split_at_signs"]
