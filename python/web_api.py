"""The Python API the web page calls, without Qt and with JSON-only values.

The page runs this module in Pyodide inside a Web Worker. Nothing here
returns a SymPy object. Matplotlib and SciPy load later in Pyodide, so
they are imported only inside the functions that draw or integrate.
"""

from __future__ import annotations

import io

import calculation
import examples as example_data
from calculation import AUTO_METHOD, NUMERICAL_METHODS
from error_utils import friendly_error_message, is_cancellation
from i18n import ui_text
from result_presenter import build_result_summary, build_symbolic_steps, supports_symbolic_steps
from symbolic_methods import (
    SYMBOLIC_TIMEOUT_SECONDS,
    SymbolicTimeoutError,
    symbolic_timeout_message,
)
from tab2_logic import prepare_tab2_inputs

from math_editor.syntax import FieldRole, calculator_to_asciimath, normalize_mathlive_text

THEME_NAME = "Classic"

# The same keys as ResultWorkspace._labels() (a test keeps the two equal).
LABEL_KEYS = (
    "exact_result",
    "integral_result",
    "total_time",
    "integration_steps",
    "no_result",
    "not_available",
    "exact_too_complex",
    "divergent",
    "comparison_complete",
    "steps_empty",
    "steps_loading",
    "steps_unavailable",
    "fundamental_theorem",
    "step_setup",
    "step_antiderivative",
    "step_bounds",
    "step_substitute",
    "step_simplify",
    "step_verify",
    "step_improper_limit",
)

ERROR_PREFIX = "Error in integration: "


def _field_text(value: str, role: FieldRole) -> str:
    """What the desktop tab reads from a field: the calculator text when valid, else the raw text."""
    raw = str(value or "")
    state = normalize_mathlive_text(raw, role)
    return state.calculator_text if state.status == "valid" else raw


def _error_text(error: Exception, function: str, lower: str, upper: str) -> str:
    message = friendly_error_message(
        error, function, lower, upper, table=ui_text("English").get("message_text")
    )
    return ERROR_PREFIX + message


def labels() -> dict[str, str]:
    text = ui_text("English")
    return {key: str(text.get(key, key.replace("_", " ").title())) for key in LABEL_KEYS}


def start(request: dict) -> dict:
    """Read and check the inputs and choose the path. Never calculates."""
    function = _field_text(request.get("function", ""), FieldRole.EXPRESSION)
    parameters = _field_text(request.get("parameters", ""), FieldRole.PARAMETERS)
    lower = _field_text(request.get("lower", ""), FieldRole.BOUND)
    upper = _field_text(request.get("upper", ""), FieldRole.BOUND)
    method = request.get("method") or AUTO_METHOD
    try:
        context = calculation.read_context(function, parameters, lower, upper)
        path = calculation.choose_path(method, context)
        if path == "numerical":
            # Checks the inputs now, so a bad entry shows its error at once.
            prepare_tab2_inputs(
                context["resolved_func"],
                method,
                context["lower"],
                context["upper"],
                shown_func=context["shown_func"],
                input_func=context["input_func"],
                params_text=context["params_text"],
            )
    except Exception as exc:
        return {"error": _error_text(exc, function, lower, upper)}
    return {
        "path": path,
        "needs_exact": path != "numerical",
        "context": context,
        "timeout_error": timeout_message(context, path, request.get("limit_seconds")),
    }


def timeout_message(context: dict, path: str, seconds=None) -> str | None:
    """The error the desktop shows when the exact attempt runs out of time, or None.

    None means the numerical value is shown instead (``fallback``). Only an
    indefinite integral (blank limits) has no numerical value to fall back on.
    """
    if path == "numerical" or calculation.falls_back_on_timeout(path, context):
        return None
    if not seconds:
        seconds = SYMBOLIC_TIMEOUT_SECONDS
    if isinstance(seconds, float) and seconds.is_integer():
        seconds = int(seconds)
    error = SymbolicTimeoutError(symbolic_timeout_message(seconds))
    return _error_text(
        error, context.get("input_func", ""), context.get("lower", ""), context.get("upper", "")
    )


def payload(path: str, result, context: dict) -> dict:
    record = calculation.build_record(path, result, context)
    plot = calculation.plot_request(path, result, context)
    return {
        "model": build_result_summary(record),
        "labels": labels(),
        "theme": THEME_NAME,
        "steps": build_symbolic_steps(record) if supports_symbolic_steps(record) else [],
        "plot": list(plot) if plot is not None else None,
        "display": record["display_value"],
    }


def _guarded(context: dict, work) -> dict:
    try:
        return work()
    except Exception as exc:
        if is_cancellation(exc):
            return {"cancelled": True}
        return {
            "error": _error_text(
                exc,
                context.get("input_func", ""),
                context.get("lower", ""),
                context.get("upper", ""),
            )
        }


def exact(context: dict, path: str) -> dict:
    """The exact or improper attempt, run directly; the page owns the time limit.

    As on the desktop (``calculation.auto_result``), an improper integral left
    unevaluated gives the numerical value.
    """

    def work():
        out = calculation.exact_attempt(context, timeout=None)
        return payload(path, calculation.finish_exact(path, context, out), context)

    return _guarded(context, work)


def fallback(context: dict, path: str) -> dict:
    """The numerical value shown when the exact attempt ran out of time."""
    return _guarded(
        context,
        lambda: payload(path, calculation.numerical_fallback_result(context, path), context),
    )


def numerical(context: dict, method: str) -> dict:
    return _guarded(
        context,
        lambda: payload("numerical", calculation.run_numerical(method, context), context),
    )


def graph_svg(plot: list) -> str | None:
    """The graph as SVG text, or None when nothing could be drawn."""
    import matplotlib

    matplotlib.use("Agg")
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure
    from plot_utils import plot_embedded
    from theme_utils import THEMES, apply_plot_theme

    function, lower, upper, points = plot
    theme = THEMES[THEME_NAME]
    figure = Figure(figsize=(6.4, 4.0))
    canvas = FigureCanvasAgg(figure)
    axes = figure.add_subplot(111)
    apply_plot_theme(figure, axes, theme)
    drawn = plot_embedded(
        str(function),
        float(lower),
        float(upper),
        axes,
        canvas,
        theme,
        split_points=points,
        labels=ui_text("English"),
    )
    if not drawn:
        return None
    with matplotlib.rc_context({"svg.fonttype": "none"}):
        buffer = io.StringIO()
        figure.savefig(buffer, format="svg", facecolor=figure.get_facecolor())
    return buffer.getvalue()


def methods() -> list[str]:
    """The method list, as the desktop's More options combo shows it."""
    return [AUTO_METHOD, *NUMERICAL_METHODS]


def examples() -> list[dict]:
    """The example integrals, with every field in MathLive's ascii-math."""
    rows = []
    for item in example_data.EXAMPLES:
        rows.append(
            {
                "label": item["label"],
                "function": calculator_to_asciimath(item.get("function", "")),
                "parameters": calculator_to_asciimath(item.get("parameters", "")),
                "lower": calculator_to_asciimath(item.get("lower", "")),
                "upper": calculator_to_asciimath(item.get("upper", "")),
                "method": item.get("method", AUTO_METHOD),
            }
        )
    return rows
