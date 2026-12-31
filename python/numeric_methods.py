from functools import lru_cache

from parser_utils import x_sym

import calengine as np
from solving.calculus.util import singularities
from solving.core.expr import Expr
from solving.core.function import Function
from solving.utilities.lambdify import lambdify


def normalize_lambdified_output(raw_value, x_input):
    """
    Lambdified constant expressions return a scalar even for array input.
    Broadcast that scalar to the input shape so plotting and numerical rules
    can treat constant and non-constant functions uniformly.
    """
    x_arr = np.asarray(x_input, dtype=float)
    values = np.asarray(raw_value, dtype=float)
    if values.shape == ():
        if x_arr.shape == ():
            return values
        return np.full(x_arr.shape, float(values), dtype=float)
    if x_arr.shape != () and values.shape != x_arr.shape:
        values = np.broadcast_to(values, x_arr.shape)
    return values


def numeric_values(func, x_values):
    return np.asarray(func(x_values), dtype=float).reshape(-1)


def numeric_scalar(func, x_value) -> float:
    return float(np.asarray(func(x_value), dtype=float).reshape(-1)[0])


def _modules_for(expr: Expr):
    """NumPy, plus SciPy's vectorized gamma and error functions when used.

    SciPy loads only for an expression that needs it; it is a large share of
    application startup.
    """
    names = {type(item).__name__ for item in expr.atoms(Function)} & {"gamma", "erf", "erfc"}
    if not names:
        return "numpy"
    import scipy.special

    return [{name: getattr(scipy.special, name) for name in names}, "numpy"]


def _build_numeric_callable_uncached(expr: Expr):
    try:
        raw_func = lambdify(x_sym, expr, modules=_modules_for(expr), cse=True, docstring_limit=0)

        def function(z):
            raw = raw_func(z)
            # Scalar quadrature nodes need no shape normalization.
            if isinstance(raw, float) and isinstance(z, float):
                return np.float64(raw)
            return normalize_lambdified_output(raw, z)

        function.expression = expr
        return function
    except Exception as e:
        raise ValueError(f"Failed to build numeric function: {e}") from e


@lru_cache(maxsize=256)
def _build_numeric_callable_cached(expr: Expr):
    return _build_numeric_callable_uncached(expr)


def build_numeric_callable(expr: Expr):
    try:
        hash(expr)
    except TypeError:
        return _build_numeric_callable_uncached(expr)
    return _build_numeric_callable_cached(expr)


def numeric_integrate_with_error(func, a, b, epsabs=1.49e-8):
    from scipy.integrate import quad

    val, err = quad(func, a, b, epsabs=epsabs)
    return val, err


def gamma_poles(expr, lo, hi, limit=1000):
    """Poles of gamma(m*x + c) on [lo, hi], where its argument is 0, -1, -2, …"""
    import math

    from solving import gamma

    points = []
    for part in expr.atoms(gamma):
        argument = part.args[0]
        slope = argument.diff(x_sym)
        if not slope.is_number or slope == 0 or not slope.is_real:
            continue
        offset = argument.subs(x_sym, 0)
        ends = [slope * end + offset for end in (lo, hi)]
        if not all(end.is_extended_real for end in ends):
            continue
        low, high = sorted(float(end) for end in ends)
        last = min(0, math.floor(high + 1e-12)) if math.isfinite(high) else 0
        first = math.ceil(low - 1e-12) if math.isfinite(low) else last - limit
        points += [(n - offset) / slope for n in range(max(first, last - limit), last + 1)]
    return points


def is_too_long_to_solve(expr):
    """Powers such as tan(x)^2017, which an algebraic solver would expand."""
    from solving import Pow

    return any(
        part.exp.is_number and part.exp.is_real and abs(part.exp) > 40 and part.base.has(x_sym)
        for part in expr.atoms(Pow)
        if part.base != x_sym or part.exp.is_Integer
    )


def _rational_poles(expr, lo, hi):
    """Real zeros of every denominator in a long rational formula, without a general solver."""
    from solving import Pow, together

    found = {}
    for part in expr.atoms(Pow):
        if not (part.exp.is_Integer and part.exp < 0) or not part.base.has(x_sym):
            continue
        top = together(part.base).as_numer_denom()[0].as_poly(x_sym)
        if top is None or top.degree() < 1:
            continue
        if top.degree() > 4 and top.domain.is_QQ | top.domain.is_ZZ and not top.count_roots():
            continue  # Counting takes no time; isolating the roots of degree 18 takes seconds.
        for root in top.real_roots(multiple=False):
            value = float(root[0].evalf(20))
            if lo <= value <= hi:
                found.setdefault(round(value, 12), root[0])
    return [found[key] for key in sorted(found)]


def _scanned_zeros(denominator, lo, hi, samples=4001):
    """Zeros of ``denominator`` on [lo, hi] found from sign changes, to 45 digits."""
    import mpmath

    from solving import Float, Integer, Rational, lambdify, nsimplify, pi

    if not denominator.has(x_sym) or lo == hi:
        return []
    with np.errstate(all="ignore"):
        nodes = np.linspace(lo, hi, samples)
        values = numeric_values(build_numeric_callable(denominator), nodes)
    function = lambdify(x_sym, denominator, "mpmath")
    found = [nodes[i] for i in np.flatnonzero(values == 0)]
    for i in np.flatnonzero(np.sign(values[:-1]) * np.sign(values[1:]) < 0):
        with mpmath.workdps(50):
            left, right = mpmath.mpf(float(nodes[i])), mpmath.mpf(float(nodes[i + 1]))
            sign = mpmath.sign(function(left))
            size = abs(function(left)) + abs(function(right))
            for _ in range(160):
                middle = (left + right) / 2
                if mpmath.sign(function(middle)) == sign:
                    left = middle
                else:
                    right = middle
            if abs(function(right)) < size:  # A pole of the denominator is no zero.
                found.append(Float(right, 45))
    exact = []
    for point in found:
        plain = nsimplify(point, [pi], rational=None, tolerance=1e-15)
        # A rational number with 45 digits is only the float again, and not the zero itself.
        named = plain.has(pi) or (isinstance(plain, (Integer, Rational)) and plain.q < 10**9)
        near = plain if named and denominator.subs(x_sym, plain) == 0 else point
        exact.append(near if hasattr(near, "evalf") else Float(near, 45))
    return exact


SOLVE_SECONDS = 1.5


def _find_symbolic_singularities_uncached(expr, a, b):
    if not (np.isfinite(a) and np.isfinite(b)):
        return []
    lo, hi = sorted((float(a), float(b)))
    import math

    from solving import FiniteSet, ImageSet, S, Union

    if is_too_long_to_solve(expr):
        return _scanned_zeros(expr.as_numer_denom()[1], lo, hi)
    if expr.count_ops() >= 18 and expr.is_rational_function(x_sym):
        return _rational_poles(expr, lo, hi)
    from time_limits import time_limit

    singular = None
    with time_limit(SOLVE_SECONDS, nested=True) as limit:
        try:
            singular = singularities(expr, x_sym)
        except Exception:
            singular = S.EmptySet
    if limit.reached or singular is None:
        # The roots of x^(1001/1000) + sin(x), as a polynomial in the 1000th root of x.
        return _scanned_zeros(expr.as_numer_denom()[1], lo, hi)

    def bounded_points(values):
        if isinstance(values, FiniteSet):
            return list(values)
        if isinstance(values, Union):
            return [point for part in values.args for point in bounded_points(part)]
        if isinstance(values, ImageSet) and values.base_set == S.Integers:
            variable = values.lamda.variables[0]
            formula = values.lamda.expr
            slope = formula.diff(variable)
            if slope.has(variable) or slope == 0:
                return []
            if slope.is_imaginary:
                # exp(x) - 1 is zero at 2*pi*I*n: only one of these is real.
                real, imaginary = formula.subs(variable, 0).as_real_imag()
                index = -imaginary / slope.as_real_imag()[1]
                return [real] if index.is_integer else []
            try:
                step = float(slope.evalf())
                offset = float(formula.subs(variable, 0).evalf())
                ends = sorted(((lo - offset) / step, (hi - offset) / step))
                first, last = math.ceil(ends[0] - 1e-12), math.floor(ends[1] + 1e-12)
                if last - first > 20000:
                    raise ValueError(
                        "Too many singularities in this interval; use a smaller interval."
                    )
                return [formula.subs(variable, n) for n in range(first, last + 1)]
            except (TypeError, OverflowError):
                return []
        return []  # An unresolved symbolic set must never be enumerated.

    points = {}
    for point in [*bounded_points(singular), *gamma_poles(expr, lo, hi)]:
        if point.is_real is False:
            continue
        value = float(point.evalf())
        if np.isfinite(value) and lo <= value <= hi:
            points.setdefault(value, point)
    return [points[value] for value in sorted(points)]


@lru_cache(maxsize=512)
def _find_symbolic_singularities_cached(expr, a, b):
    return tuple(_find_symbolic_singularities_uncached(expr, a, b))


def find_symbolic_singularities(expr, a, b, *, symbolic=False):
    """The singular points on [a, b] as floats, or as expressions with ``symbolic``."""
    try:
        hash(expr)
    except TypeError:
        found = _find_symbolic_singularities_uncached(expr, a, b)
    else:
        found = _find_symbolic_singularities_cached(expr, a, b)
    return list(found) if symbolic else [float(point.evalf()) for point in found]


def validate_numeric_integrand(expr, func, a, b, *, allow_endpoint_singularities=False):
    """Refuse a piece the rules cannot take: poles inside, or an infinite end for a closed rule.

    Holes and jumps are no obstacle: the caller splits there (see special_points).
    """
    from special_points import SingularIntegrand, special_points

    known = {point.x: point.kind for point in special_points(expr, a, b)}
    singular = [
        x
        for x in find_symbolic_singularities(expr, a, b)
        if known.get(x) != "bounded" and not (allow_endpoint_singularities and x in (a, b))
    ]
    singular += [
        x
        for x, kind in known.items()
        if kind != "bounded"
        and x not in singular
        and not (allow_endpoint_singularities and x in (a, b))
    ]
    if singular:
        raise SingularIntegrand(sorted(singular))
    ok, xbad = ensure_finite_on_probe(func, a, b, exclude_endpoints=allow_endpoint_singularities)
    if not ok:
        if xbad is None:
            raise ValueError("Function is not finite on the interval.")
        raise ValueError(
            f"Function is not finite on the interval near x={xbad}. "
            "Split the interval or use a different method."
        )


def ensure_finite_on_probe(func, a, b, n_probe=101, *, exclude_endpoints=False):
    if not (np.isfinite(a) and np.isfinite(b)):
        return True, None
    xs = np.unique(
        np.concatenate(
            [
                np.linspace(a, b, n_probe),
                np.array([a, b, 0.0, (a + b) / 2.0], dtype=float),
            ]
        )
    )
    lo, hi = sorted((a, b))
    xs = xs[(xs > lo) & (xs < hi)] if exclude_endpoints else xs[(xs >= lo) & (xs <= hi)]
    try:
        vals = numeric_values(func, xs)
    except Exception:
        return False, None
    if not np.all(np.isfinite(vals)):
        bad_idx = np.where(~np.isfinite(vals))[0]
        xbad = xs[bad_idx[0]] if bad_idx.size > 0 else None
        return False, xbad
    return True, None


@lru_cache(maxsize=16)
def _legendre_nodes_weights(n):
    return np.polynomial.legendre.leggauss(n)


def gaussian_quadrature_fixed(f, a, b, n=64):
    """
    Fixed-order Gauss-Legendre quadrature.
    Replacement for deprecated scipy.integrate.quadrature.
    """
    if not (np.isfinite(a) and np.isfinite(b)):
        raise ValueError("Gaussian Quadrature requires finite limits.")
    if a == b:
        return 0.0
    xs, ws = _legendre_nodes_weights(int(n))
    ts = 0.5 * (b - a) * xs + 0.5 * (a + b)
    vals = numeric_values(f, ts)
    if not np.all(np.isfinite(vals)):
        raise ValueError("Function produced non-finite values in Gaussian Quadrature.")
    return 0.5 * (b - a) * np.dot(ws, vals)


def compute_numerical_integral(
    integration_method,
    f_num,
    lower,
    upper,
    delta=None,
    progress_callback=None,
    *,
    options=None,
    return_diagnostics=False,
):
    from integration_engine import integrate_numerically

    value, error, diagnostics = integrate_numerically(
        integration_method,
        f_num,
        lower,
        upper,
        delta,
        progress_callback=progress_callback,
        options=options,
    )
    if return_diagnostics:
        return value, error, diagnostics
    # Preserve the legacy two-item public API for existing callers.
    if integration_method in {"Rectangle", "Trapezoidal", "Simpson", "Simpson 3/8", "Romberg"}:
        error = None
    return value, error
