import re

from formatting import pretty_math_str
from numeric_methods import build_numeric_callable, find_symbolic_singularities, numeric_values
from parser_utils import evaluate_symbolic_function
from theme_utils import apply_plot_theme
from variable_names import GREEK, swap_prose

import calengine as np

# Matplotlib's "best" legend placement scans every sample; dense plots use a fixed corner.
BEST_LEGEND_MAX_POINTS = 1000
PLOT_LABELS = {
    "graph_title": "Function Graph",
    "positive_area": "Positive area",
    "negative_area": "Negative area",
    "zeros": "Zeros",
}


def format_plot_expression(func_str: str) -> str:
    """Return readable mathematical notation without changing evaluation input."""
    try:
        from real_roots import power_form

        # Real odd roots are evaluated as Abs(x)**(1/3)*sign(x); show them as typed.
        display = pretty_math_str(power_form(evaluate_symbolic_function(func_str)))
    except Exception:
        display = str(func_str).replace("**", "^").replace("pi", "π")
    display = re.sub(
        r"e\^\(([+-]?(?:[A-Za-z_]\w*|\d+(?:\.\d+)?))\)",
        r"e^\1",
        display,
    )
    return display.replace("*", " · ")


def clear_plot(ax, canvas, theme=None, labels=None):
    labels = {**PLOT_LABELS, **(labels or {})}
    ax.clear()
    if theme:
        apply_plot_theme(ax.figure, ax, theme)
    ax.set_title(labels["graph_title"])
    if theme:
        ax.grid(True, color=theme["grid"])
    else:
        ax.grid(True)
    canvas.draw_idle()


def plot_embedded(
    func_str: str,
    lower: float,
    upper: float,
    ax,
    canvas,
    theme=None,
    shade=True,
    split_points=None,
    visible_limits=None,
    labels=None,
    points=257,
):
    """Draw the function and its signed area; True when the graph was drawn."""
    labels = {**PLOT_LABELS, **(labels or {})}
    try:
        if np.isnan(lower) or np.isnan(upper) or lower == upper:
            clear_plot(ax, canvas, theme)
            return False
        bound_lower, bound_upper = sorted((lower, upper))
        from integration_engine import oscillatory_factor, structural_points
        from interval_utils import find_piecewise_breakpoints
        from step_functions import jump_points

        expr = evaluate_symbolic_function(func_str)
        function = build_numeric_callable(expr)
        # An infinite limit cannot be drawn to the end, so the graph shows the
        # stretch where the function still matters (see improper_view_window).
        plot_lower, plot_upper = sorted(
            visible_limits or improper_view_window(function, lower, upper)
        )
        factor = oscillatory_factor(expr)
        cycles = abs(factor[2] * (plot_upper - plot_lower)) / (2 * np.pi) if factor else 0
        count = min(20001, max(points, int(np.ceil(cycles * 12)) + 1))
        breaks = sorted(
            set(
                find_symbolic_singularities(expr, plot_lower, plot_upper)
                + find_piecewise_breakpoints(expr, plot_lower, plot_upper)
                + [float(point) for point in jump_points(expr, plot_lower, plot_upper)]
                + list(split_points or [])
            )
        )
        x_vals = np.unique(
            np.concatenate(
                (
                    np.linspace(plot_lower, plot_upper, count),
                    np.asarray(structural_points(expr, plot_lower, plot_upper), dtype=float),
                )
            )
        )
        with np.errstate(all="ignore"):
            y_vals = numeric_values(function, x_vals)
            for _ in range(3):
                if len(x_vals) >= 20001:
                    break
                mids = (x_vals[:-1] + x_vals[1:]) / 2
                middle_values = numeric_values(function, mids)
                residual = np.abs(middle_values - (y_vals[:-1] + y_vals[1:]) / 2)
                scale = np.maximum(
                    1.0,
                    np.maximum(
                        np.abs(middle_values), np.maximum(np.abs(y_vals[:-1]), np.abs(y_vals[1:]))
                    ),
                )
                refine = mids[np.isfinite(residual) & (residual > 0.015 * scale)]
                refine = refine[: 20001 - len(x_vals)]
                if not refine.size:
                    break
                x_vals = np.unique(np.concatenate((x_vals, refine)))
                y_vals = numeric_values(function, x_vals)
        y_vals = np.asarray(y_vals, dtype=float)
        y_vals[~np.isfinite(y_vals)] = np.nan
        for point in breaks:
            position = np.searchsorted(x_vals, float(point))
            window = slice(max(0, position - 1), min(len(y_vals), position + 1))
            value = _removable_value(function, float(point))
            if value is None:
                y_vals[window] = np.nan
            else:
                # A hole such as sin(x)/x at 0: fill it so the line goes through.
                hole = window.start + np.flatnonzero(np.isnan(y_vals[window]))
                y_vals[hole] = value

        ax.clear()
        if theme:
            apply_plot_theme(ax.figure, ax, theme)
        line_color = theme["accent"] if theme else None
        negative_color = theme["danger"] if theme else "tab:red"
        guide_color = theme["muted"] if theme else "0.35"
        letter = str(labels.get("variable", "x"))
        display_func = swap_prose(format_plot_expression(func_str), letter)
        letter = GREEK.get(letter, letter)
        ax.plot(x_vals, y_vals, color=line_color, label=f"f({letter}) = {display_func}")
        ax.axhline(0, linewidth=0.8, linestyle="--", color=guide_color)
        ax.axvline(0, linewidth=0.8, linestyle="--", color=guide_color)
        draw_area(ax, x_vals, y_vals, lower, upper, theme, labels, shade=shade)
        # Say that the area goes on past the edge of an infinite limit. The
        # marks sit under the axis, beside the "x" label, clear of the curve.
        if not np.isfinite(bound_lower):
            ax.text(
                0.0, -0.08, "−∞ ←", transform=ax.transAxes, ha="left", va="top", color=guide_color
            )
        if not np.isfinite(bound_upper):
            ax.text(
                1.0, -0.08, "→ ∞", transform=ax.transAxes, ha="right", va="top", color=guide_color
            )
        for point in split_points or []:
            if plot_lower < float(point) < plot_upper:
                ax.axvline(float(point), linewidth=0.8, linestyle=":", color=guide_color, alpha=0.8)
        roots = _approx_zero_crossings(x_vals, y_vals, function=function)
        if roots:
            ax.scatter(
                roots,
                np.zeros(len(roots)),
                s=18,
                color=negative_color,
                zorder=3,
                label=labels["zeros"],
            )
        ax.set_title(f"{labels['graph_title']}: {display_func}")
        ax.set_xlabel(letter)
        ax.set_ylabel(f"f({letter})")
        if theme:
            ax.grid(True, color=theme["grid"])
        else:
            ax.grid(True)
        ax.legend(loc="best" if len(x_vals) <= BEST_LEGEND_MAX_POINTS else "upper right")
        if visible_limits is not None:
            ax.set_xlim(*visible_limits)
        canvas.draw_idle()
        return True
    except Exception:
        clear_plot(ax, canvas, theme, labels)
        return False


# Artists that depend on the limits only: a limit drag replaces just these.
AREA_GIDS = ("area_positive", "area_negative", "bound_line")


def draw_area(ax, x_vals, y_vals, lower, upper, theme=None, labels=None, shade=True):
    """The shaded signed area between the limits and their dashed lines, over a drawn curve."""
    labels = {**PLOT_LABELS, **(labels or {})}
    bound_lower, bound_upper = sorted((lower, upper))
    positive_color = theme["success"] if theme else "tab:green"
    negative_color = theme["danger"] if theme else "tab:red"
    guide_color = theme["muted"] if theme else "0.35"
    if shade:
        fill_x, fill_y = _shading_samples(x_vals, y_vals, bound_lower, bound_upper)
        finite_mask = np.isfinite(fill_y)
        area_mask = (fill_x >= bound_lower) & (fill_x <= bound_upper)
        for gid, mask, color, label in (
            ("area_positive", fill_y >= 0, positive_color, labels["positive_area"]),
            ("area_negative", fill_y <= 0, negative_color, labels["negative_area"]),
        ):
            ax.fill_between(
                fill_x,
                0,
                fill_y,
                where=finite_mask & area_mask & mask,
                color=color,
                alpha=0.18,
                label=label,
            ).set_gid(gid)
    for bound in (bound_lower, bound_upper):
        if np.isfinite(bound):
            ax.axvline(
                bound,
                linewidth=0.9,
                linestyle="-.",
                color=guide_color,
                alpha=0.75,
                gid="bound_line",
            )


def _removable_value(function, point):
    """The value the curve tends to at ``point`` from both sides, or None.

    None means a real break (a jump or a vertical asymptote). A number means
    only a hole, as sin(x)/x has at 0, which the line should pass through.
    """
    # Two distances on each side: near a hole all four values agree, while
    # near a blow-up such as 1/x^2 they grow as the distance shrinks.
    step = 1e-6 * max(1.0, abs(point))
    offsets = np.asarray([-10 * step, -step, step, 10 * step])
    with np.errstate(all="ignore"):
        try:
            values = np.asarray(numeric_values(function, point + offsets), dtype=float)
        except Exception:
            return None
    if values.shape != (4,) or not np.isfinite(values).all():
        return None
    middle = float(np.mean(values[1:3]))
    if float(np.max(np.abs(values - middle))) > 1e-3 * max(1.0, abs(middle)):
        return None
    return middle


VIEW_DISTANCES = (1, 2, 5, 10, 20, 50, 100)
VIEW_FADE = 0.05
VIEW_DEFAULT_DISTANCE = 10


def improper_view_window(function, lower, upper):
    """Return a finite x range for drawing the integral between lower and upper.

    Finite limits are returned as they are. For an infinite limit the range
    reaches out from the finite limit (or from 0 when both are infinite) until
    the function has faded to a few percent of its largest size, so a fast
    fading curve such as exp(-x^2) fills the graph and a slow one such as
    sin(x)/x shows its waves. A function that never fades gets a fixed reach.
    """
    if np.isfinite(lower) and np.isfinite(upper):
        return tuple(sorted((float(lower), float(upper))))
    left, right = sorted((float(lower), float(upper)))
    anchor = (
        0.0
        if not (np.isfinite(left) or np.isfinite(right))
        else (left if np.isfinite(left) else right)
    )
    directions = [side for side, bound in ((-1, left), (1, right)) if not np.isfinite(bound)]
    distances = np.concatenate(([0.0], np.geomspace(1e-3, 1000, 600)))
    reach = VIEW_DEFAULT_DISTANCE
    with np.errstate(all="ignore"):
        sizes = {}
        for side in directions:
            values = np.abs(
                np.asarray(numeric_values(function, anchor + side * distances), dtype=float)
            )
            sizes[side] = np.where(np.isfinite(values), values, np.nan)
        stacked = np.vstack(list(sizes.values()))
        largest = np.nanmax(stacked) if np.isfinite(stacked).any() else np.nan
        if np.isfinite(largest) and largest > 0:
            for distance in VIEW_DISTANCES:
                tail = stacked[:, distances >= distance]
                if np.isfinite(tail).any() and np.nanmax(tail) <= VIEW_FADE * largest:
                    reach = distance
                    break
    span = 1.25 * reach
    low = anchor - span if -1 in directions else left
    high = anchor + span if 1 in directions else right
    return float(low), float(high)


def _shading_samples(x_vals, y_vals, lower, upper):
    """Insert area bounds and linear zero crossings so each fill needs no per-region interpolation."""
    x = np.asarray(x_vals, dtype=float)
    y = np.asarray(y_vals, dtype=float)
    bounds = np.asarray([lower, upper], dtype=float)
    bounds = bounds[(bounds > x[0]) & (bounds < x[-1]) & ~np.isin(bounds, x)]
    if bounds.size:
        positions = np.searchsorted(x, bounds)
        y = np.insert(y, positions, np.interp(bounds, x, y))
        x = np.insert(x, positions, bounds)
    with np.errstate(all="ignore"):
        crossing = np.isfinite(y[:-1]) & np.isfinite(y[1:]) & (np.sign(y[:-1]) * np.sign(y[1:]) < 0)
        index = np.nonzero(crossing)[0]
        x0, x1, y0, y1 = x[index], x[index + 1], y[index], y[index + 1]
        roots = x0 - y0 * (x1 - x0) / (y1 - y0)
    return np.insert(x, index + 1, roots), np.insert(y, index + 1, 0.0)


def _approx_zero_crossings(x_vals, y_vals, max_roots=25, *, function=None):
    roots = []
    y_vals = np.asarray(y_vals, dtype=float)
    finite = np.isfinite(y_vals)
    with np.errstate(all="ignore"):
        candidate = finite[:-1] & finite[1:] & ((y_vals[:-1] == 0) | (y_vals[:-1] * y_vals[1:] < 0))
    for index in np.nonzero(candidate)[0]:
        y0 = y_vals[index]
        y1 = y_vals[index + 1]
        x0 = x_vals[index]
        x1 = x_vals[index + 1]
        if y0 == 0:
            root = x0
        elif function is not None:
            try:
                from scipy.optimize import brentq

                root = brentq(lambda x: float(function(x)), x0, x1)
                value = float(function(root))
                if not np.isfinite(value) or abs(value) > 1e-7 * max(1.0, min(abs(y0), abs(y1))):
                    continue
            except Exception:
                continue
        else:
            nearby = y_vals[max(0, index - 3) : min(len(y_vals), index + 5)]
            jumps = np.abs(np.diff(nearby))
            if len(jumps) > 2 and abs(y1 - y0) > 10 * max(1e-15, float(np.nanmedian(jumps))):
                continue
            root = x0 - y0 * (x1 - x0) / (y1 - y0)
        if not roots or abs(root - roots[-1]) > 1e-6:
            roots.append(float(root))
        if len(roots) >= max_roots:
            break
    return roots


QUICK_AREA_LIMIT = 1e12


def quick_area(function: str, lower: float, upper: float) -> float | None:
    """A fast numerical ∫ for the drag preview; None when it diverges or is undefined.

    No exact work and no retries: scipy's quad with 50 subintervals, refused
    when it warns (a pole in the interval), is not finite, or is huge.
    """
    import math
    import warnings

    from numeric_methods import numeric_scalar
    from scipy.integrate import IntegrationWarning, quad

    if not (math.isfinite(lower) and math.isfinite(upper)):
        return None
    if lower == upper:
        return 0.0
    try:
        callable_ = build_numeric_callable(evaluate_symbolic_function(function))

        peak = 0.0

        def value(t):
            nonlocal peak
            result = numeric_scalar(callable_, t)
            if not math.isfinite(result):
                # A hole such as sin(x)/x at 0 (quad samples the midpoint): look beside it.
                result = numeric_scalar(callable_, t + 1e-9 * max(1.0, abs(t)))
            if not math.isfinite(result):
                raise ValueError("not finite")
            peak = max(peak, abs(result))
            return result

        with warnings.catch_warnings():
            warnings.simplefilter("error", IntegrationWarning)
            warnings.simplefilter("ignore", RuntimeWarning)
            area, _error = quad(value, lower, upper, limit=50)
    except Exception:
        return None
    if not math.isfinite(area) or abs(area) > QUICK_AREA_LIMIT:
        return None
    if abs(area) <= 1e-13 * peak * abs(upper - lower):
        return 0.0  # Areas that cancel leave only rounding error.
    return float(area)
