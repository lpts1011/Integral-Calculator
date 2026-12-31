"""The Python API the web page calls, without Qt and with JSON-only values.

The page runs this module in Pyodide inside a Web Worker. Nothing here
returns a SymPy object. Matplotlib and SciPy load later in Pyodide, so
they are imported only inside the functions that draw or integrate.
"""

from __future__ import annotations

import contextlib
import io
import math
import time

import calculation
import complex_mode_info as info
import engine_choice
import examples as example_data
import fricas_check
from calculation import AUTO_METHOD, NUMERICAL_METHODS
from error_utils import friendly_error_message, is_cancellation
from i18n import ui_text
from integration_engine import FriCASNotLoaded
from parameter_utils import (
    assignment_texts,
    parameter_names,
    parse_parameter_assignments,
    resolve_function_text,
)
from parser_utils import parse_input_to_solving
from result_presenter import (
    STEP_SECONDS,
    build_methods,
    build_result_summary,
    build_symbolic_steps,
    engine_step,
    supports_symbolic_steps,
)
from symbolic_methods import (
    SYMBOLIC_TIMEOUT_SECONDS,
    SymbolicTimeoutError,
    symbolic_timeout_message,
)
from tab2_logic import prepare_tab2_inputs
from time_limits import time_limit
from variable_names import present, swap_math, swap_prose, variable_from

from math_editor.syntax import FieldRole, calculator_to_asciimath, normalize_mathlive_text

THEME_NAME = "Classic"

# Labels used by the result and steps frames.
LABEL_KEYS = (
    *(
        key
        for key in ui_text("English")
        if key.startswith(
            ("engine_", "fricas_", "analysis_", "function_", "step_numeric_", "step_symmetry_")
        )
        and isinstance(ui_text("English")[key], str)
    ),
    "symmetry_note",
    "solution_methods",
    "exact_result",
    "integral_result",
    "total_time",
    "integration_steps",
    "no_result",
    "stale_note",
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
    "principal_value_label",
    "principal_value_note",
    "step_pv_definition",
    "step_pv_result",
    "recognized_note",
    "step_recognized",
    "rules_note",
    "step_rules",
    "step_substitution",
    "step_transformed",
    "step_partial_fractions",
    "step_rewrite",
    "step_identity",
    "step_conjugate",
    "step_product_rule",
    "step_keep_sign",
    "step_split_sign",
    "step_piece_value",
    "step_split_jump",
    "step_split_pole",
    "step_diverges",
    "step_back_substitute",
    "step_parts",
    "step_parts_formula",
    "step_linearity",
    "step_constant_factor",
    "step_rubi_binomial",
    "step_rubi_trig_substitution",
    "step_rubi_product_to_sum",
    "step_rubi_trig_identity",
    "step_rubi_reduce_trig",
    "step_rubi_reduce_quadratic",
    "step_rubi_log_substitution",
    "step_rubi_reduce_log",
    "step_power_rule",
    "step_standard_integral",
    "step_cycle_returns",
    "step_isolate_integral",
    "step_trig_substitution",
    "step_piecewise",
    "step_combine_cases",
    "step_piecewise_join",
    "step_complete_square",
    "step_reduce_radical",
    "step_rewrite_primitive",
    "step_compare_primitives",
    "step_equivalent_primitive",
    "step_evaluate_limits",
    "step_calculated_value",
    "derivation_unavailable",
    "step_verify",
    "step_improper_limit",
)

ERROR_PREFIX = "Error in integration: "
# In the browser the page ends what takes too long. The Mac app sets the engine's own
# limit here; only with one does the desktop engine try other ways after it.
ENGINE_SECONDS: float | None = None


def _field_text(value: str, role: FieldRole) -> str:
    """What the desktop tab reads from a field: the calculator text when valid, else the raw text."""
    raw = str(value or "")
    state = normalize_mathlive_text(raw, role)
    return state.calculator_text if state.status == "valid" else raw


def _error_text(
    error: Exception, function: str, lower: str, upper: str, variable: str = "x"
) -> str:
    message = friendly_error_message(
        error, function, lower, upper, table=ui_text("English").get("message_text")
    )
    return ERROR_PREFIX + swap_prose(message, variable)


def labels() -> dict[str, str]:
    text = ui_text("English")
    return {key: str(text.get(key, key.replace("_", " ").title())) for key in LABEL_KEYS}


FIXED = {"Rectangle", "Trapezoidal", "Simpson", "Simpson 3/8", "Monte Carlo"}


def _parameters(texts: dict[str, str], variable: str) -> list[dict]:
    """A row for each parameter: its name, its value as written, and as a number or None."""
    rows = []
    for name, text in texts.items():
        inner = swap_math(name, variable)
        try:
            value = float(parse_parameter_assignments(f"{inner}={text}")[inner])
        except Exception:
            value = None
        rows.append({"name": name, "text": text, "value": value})
    return rows


def letters(request: dict) -> list[dict] | None:
    """The parameters of the function: every letter but the variable, with its value.

    A new letter gets the value it had before (``remembered``) or 1. None means
    that the function is half-typed, so the page keeps the rows it has.
    """
    function = _field_text(request.get("function", ""), FieldRole.EXPRESSION)
    given = _field_text(request.get("parameters", ""), FieldRole.PARAMETERS)
    try:
        variable = variable_from(request.get("variable", ""))
    except ValueError:
        variable = "x"
    names = parameter_names(swap_math(function, variable))
    if names is None:
        return None
    for key in ("lower", "upper"):
        bound = _field_text(request.get(key, ""), FieldRole.BOUND)
        extra = parameter_names(swap_math(bound, variable))
        if extra is None:
            return None
        names.extend(name for name in extra if name not in names)
    known = {**(request.get("remembered") or {}), **assignment_texts(given)}
    names = [swap_math(name, variable) for name in names]
    return _parameters({name: str(known.get(name, "1")) for name in names}, variable)


def preview(request):
    method = request.get("method")
    if method not in FIXED:
        return ""
    try:
        context = start({**request, "method": AUTO_METHOD})["context"]
        return info.step_preview(
            method,
            context["lower"],
            context["upper"],
            request.get("delta", ""),
            context["resolved_func"],
        )
    except Exception:
        return ""


def start(request: dict) -> dict:
    """Read and check the inputs and choose the path. Never calculates."""
    function = _field_text(request.get("function", ""), FieldRole.EXPRESSION)
    parameters = _field_text(request.get("parameters", ""), FieldRole.PARAMETERS)
    lower = _field_text(request.get("lower", ""), FieldRole.BOUND)
    upper = _field_text(request.get("upper", ""), FieldRole.BOUND)
    method = request.get("method") or AUTO_METHOD
    variable, rows = "x", None
    try:
        variable = variable_from(request.get("variable", ""))
        rows = letters(request)
        if rows is not None:
            parameters = ", ".join(f"{row['name']}={row['text']}" for row in rows)
        # Everything below works in x: see variable_names.
        names = [name for name in assignment_texts(parameters) if len(name) > 1]
        inner_parameters = swap_math(parameters, variable, names)
        limits = []
        for bound in (lower, upper):
            text = swap_math(bound, variable, names)
            if text and parameters:
                try:
                    parse_input_to_solving(text)
                except ValueError:
                    text = resolve_function_text(text, inner_parameters)
                    parse_input_to_solving(text)
            limits.append(text)
        context = calculation.read_context(
            swap_math(function, variable, names),
            inner_parameters,
            *limits,
        )
        context["variable"] = variable
        context["typed_func"] = function
        context["engine"] = request.get("engine", "auto") if method == AUTO_METHOD else "auto"
        context["limit_seconds"] = request.get("limit_seconds")
        context["steps_later"] = bool(request.get("steps_later"))
        context["delta"] = request.get("delta", "") if method in FIXED else ""
        path = calculation.choose_path(method, context)
        if path == "numerical":
            # Checks the inputs now, so a bad entry shows its error at once.
            prepare_tab2_inputs(
                context["resolved_func"],
                method,
                context["lower"],
                context["upper"],
                context["delta"],
                shown_func=context["shown_func"],
                input_func=context["input_func"],
                params_text=context["params_text"],
            )
    except Exception as exc:
        return {"error": _error_text(exc, function, lower, upper, variable), "parameters": rows}
    return {
        "parameters": rows,
        "transfer": {
            "function": function,
            "filled": swap_math(context["resolved_func"], variable, names),
            "lower": lower,
            "upper": upper,
            "resolvedLimits": limits,
            "variable": variable,
            "values": {row["name"]: row["text"] for row in rows or []},
        },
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
        error,
        context.get("typed_func", context.get("input_func", "")),
        context.get("lower", ""),
        context.get("upper", ""),
        context.get("variable", "x"),
    )


# One calculation at a time per worker. Keep symbolic objects inside Python.
_last_lesson = None
_last_variable = "x"


# For a derivation that follows the answer; the page gives it a little more.
LATE_STEP_SECONDS = 28.0


def alternatives(lesson=False):
    """Other ways to the last answer. With ``lesson`` only its own derivation, for which
    there was no time before the answer."""
    if not _last_lesson:
        return []
    seconds = LATE_STEP_SECONDS if lesson else None
    methods = build_methods(_last_lesson, alternatives=not lesson, seconds=seconds)
    return present(methods, _last_variable)


def payload(
    path: str, result, context: dict, seconds: float | None = None, *, steps_later=False
) -> dict:
    """What the page shows. With ``steps_later`` a derivation that takes more than
    ``seconds`` is announced as ``lesson_pending``: see ``alternatives``."""
    record = calculation.build_record(path, result, context)
    plot = calculation.plot_request(path, result, context)
    global _last_lesson, _last_variable
    variable = _last_variable = context.get("variable", "x")
    lessons, late = [], []
    if supports_symbolic_steps(record):
        lessons = build_methods(
            record, alternatives=False, seconds=seconds, on_timeout=lambda: late.append(True)
        )
    lessons = present(lessons, variable)
    pending = steps_later and bool(late) and not record.get("substitution")
    _last_lesson = record if (lessons or pending) and not record.get("substitution") else None
    result_payload = {
        "methods": lessons,
        "can_extend": _last_lesson is not None,
        "lesson_pending": pending,
        "model": present(build_result_summary(record), variable),
        "labels": labels(),
        "theme": THEME_NAME,
        "steps": lessons[0]["steps"] if lessons else [],
        "plot": list(plot) if plot is not None else None,
        "variable": variable,
        "decimal": str(record["numeric_value"]) if record.get("numeric_value") is not None else "",
        "display": swap_math(str(record["display_value"]), variable),
        "shown": _shown(record),
    }

    if (
        record.get("raw_type") in ("exact", "recognized")
        and result_payload["model"]["exact"].get("latex")
        and record.get("raw") is not None
    ):
        raw = swap_math(str(record["raw"]), variable)
        result_payload["plain"] = raw + (" + C" if record["type"] == "indefinite" else "")
    if pv := record.get("principal_value"):
        result_payload["principal"] = pv.get("raw") or f"≈ {pv['value']:.10g}"
    if path == "numerical" and plot is not None:
        shapes = info.rule_shapes(record["resolved_func"], record["method"], record["segments"])
        if shapes:
            result_payload["plot"].append(list(shapes))
    if (
        context.get("engine", "auto") == "auto"
        and record["type"] in ("definite", "improper")
        and record.get("raw_type") == "unevaluated"
        and record.get("numeric_value")
        and math.isfinite(record["numeric_value"])
    ):
        result_payload["candidate"] = {
            key: record.get(key) for key in ("type", "numeric_value", "error", "analysis")
        }
    return result_payload


def recognize(context: dict, candidate: dict):
    """Run inside the browser worker. The page enforces the recognition deadline."""
    from value_recognition import _identify

    try:
        form = _identify(
            context["resolved_func"], context["lower"], context["upper"], candidate["numeric_value"]
        )
        if form:
            integral = {key: context[key] for key in ("resolved_func", "lower", "upper")}
            record = dict(candidate, **integral, raw_type="recognized", raw=form)
            variable = context.get("variable", "x")
            found = {
                "display": str(form),
                "plain": str(form),
                "model": build_result_summary(record),
                "steps": build_symbolic_steps(record),
            }
            return {**present(found, variable), "shown": _shown(record)}
    except Exception:
        pass
    return None


# For the steps of a value that FriCAS adds.
FILL_STEPS_SECONDS = 2.0


def _shown(record: dict) -> dict:
    """What ``check_with_fricas`` needs of an answer. The page keeps it, because another
    worker may do the check."""

    def number(value):
        with contextlib.suppress(TypeError, ValueError):
            return float(value) if math.isfinite(float(value)) else None
        return None

    keys = ("type", "resolved_func", "lower", "upper", "raw_type")
    raw = record.get("raw")
    return {
        **{key: record.get(key) for key in keys},
        "numeric_value": number(record.get("numeric_value")),
        "error": number(record.get("error")),
        "raw": None if raw is None else str(raw),
        "analysis": record.get("analysis"),
    }


def check_with_fricas(context: dict, shown: dict) -> dict | None:
    """What FriCAS, asked on its own, says about a definite answer (fricas_check.compare),
    or None without FriCAS. ``shown`` is that answer, from ``payload`` or ``recognize``.

    Where the answer was only a number, FriCAS's exact value completes it: then ``fills``
    is true and ``result`` has what the page shows instead.
    """
    record = dict(shown)
    try:
        answer = fricas_check.definite_answer(context)
    except FriCASNotLoaded:
        return NEEDS_FRICAS
    if answer is None:
        return None
    variable = context.get("variable", "x")
    check = present(dict(fricas_check.compare(answer, record)), variable)
    check["fills"] = bool(
        check["state"] == "found"
        and check.get("text")
        and record.get("raw_type") == "unevaluated"
        and record.get("numeric_value") is not None
    )
    if check["fills"]:
        text = fricas_check.compare(answer, record)["text"]
        record.update(raw_type="exact", raw=text, exact_source="fricas", display_value=text)
        # The page waits only so long, and the value must not be lost to its steps.
        steps = []
        with time_limit(FILL_STEPS_SECONDS):
            steps = build_symbolic_steps(record)
        steps = present(steps or engine_step(record), variable)
        check["result"] = {
            "display": check["text"],
            "plain": check["text"],
            "model": present(build_result_summary(record), variable),
            "steps": steps,
            "methods": [{"label": "", "steps": steps}] if steps else [],
        }
    return check


# The worker loads FriCAS and asks again.
NEEDS_FRICAS = {"needs": "fricas"}


def _guarded(context: dict, work) -> dict:
    try:
        return work()
    except FriCASNotLoaded as error:
        return {**NEEDS_FRICAS, "again": error.again or {}}
    except Exception as exc:
        if is_cancellation(exc):
            return {"cancelled": True}
        return {
            "error": _error_text(
                exc,
                context.get("typed_func", context.get("input_func", "")),
                context.get("lower", ""),
                context.get("upper", ""),
                context.get("variable", "x"),
            )
        }


# Kept back for the summary and the way to the page.
MARGIN_SECONDS = 1.0
# A page that asks for ``steps_later`` waits this long for steps once the answer is known.
# Without that a slow computer lost the answer to steps that sometimes do not even exist.
STEPS_WITH_ANSWER = 1.5


def _left_for_steps(context: dict, began: float) -> float | None:
    """What the calculation left of the page's time limit, so that an answer is not lost
    because its steps take too long."""
    limit = context.get("limit_seconds")
    if not limit:
        return None
    left = max(0.5, limit - (time.monotonic() - began) - MARGIN_SECONDS)
    return min(left, STEPS_WITH_ANSWER if context.get("steps_later") else STEP_SECONDS)


def exact(context: dict, path: str) -> dict:
    """The exact or improper attempt, run directly; the page owns the time limit.

    As on the desktop (``calculation.auto_result``), an improper integral left
    unevaluated gives the numerical value.
    """

    def work():
        began = time.monotonic()
        engine = context.get("engine", "auto")
        if engine == "auto":
            asked = context
            if context.get("limit_seconds"):
                ends_at = began + context["limit_seconds"] - MARGIN_SECONDS
                asked = {**context, "ends_at": ends_at}
            out = calculation.auto_result(path, asked, timeout=ENGINE_SECONDS)
        else:
            out = engine_choice.engine_result(engine, path, context, timeout=ENGINE_SECONDS)
        seconds = _left_for_steps(context, began)
        pending = bool(out.get("lesson_pending"))
        if pending:
            seconds = 0.5  # The derivation has just been tried and takes longer.
        shown = payload(path, out, context, seconds, steps_later=bool(context.get("steps_later")))
        return {**shown, "lesson_pending": pending or shown["lesson_pending"]}

    return _guarded(context, work)


def fallback(context: dict, path: str, final: bool = False) -> dict:
    """The value shown when the exact attempt ran out of time.

    With ``final`` the calculator's own rules are asked first, because no other
    attempt follows; the early estimate wants the number at once.
    """

    def work():
        result = None
        if final and context.get("engine", "auto") == "auto":
            import integral_dispatcher

            result = integral_dispatcher.own_answer(path, context)
        if result is None:
            result = calculation.numerical_fallback_result(context, path)
        return payload(path, result, context)

    return _guarded(context, work)


def numerical(context: dict, method: str) -> dict:
    return _guarded(
        context,
        lambda: payload(
            "numerical",
            calculation.run_numerical(method, context, delta_text=context.get("delta", "")),
            context,
        ),
    )


def compare(context, path):
    from tab2_logic import compare_numerical_methods

    def work():
        if path != "numerical":
            comparison = engine_choice.compare_engines(path, context)
            return {
                "title": "Engine comparison",
                "summary": comparison["summary"],
                "columns": ["Engine", "Answer", "Check", "Time"],
                "rows": [
                    [
                        r["name"],
                        "—"
                        if r["verdict"] == "failed"
                        else swap_math(str(r["result"]), context.get("variable", "x")),
                        r["verdict"].replace("_", " "),
                        "—" if r["time"] is None else f"{r['time']:.3f} s",
                    ]
                    for r in comparison["rows"]
                ],
            }
        inputs = prepare_tab2_inputs(
            context["resolved_func"],
            AUTO_METHOD,
            context["lower"],
            context["upper"],
            context["delta"],
        )
        results = compare_numerical_methods(inputs)

        def number(value):
            return "—" if value is None else f"{value:.9g}"

        return {
            "title": "Numerical comparison",
            "summary": results[0]["reference_kind"],
            "columns": ["Method", "Value", "Est. error", "Reference error", "Time", "Status"],
            "rows": [
                [
                    row["method"],
                    number(row.get("result")),
                    number(row.get("error")),
                    number(row.get("actual_error")),
                    number(row.get("time")) + " s",
                    note or row["status"].replace("_", " "),
                ]
                for row, note in info.rank_comparison(results)
            ],
        }

    return _guarded(context, work)


def graph_preview(request: dict):
    """Resolve parameterised functions and bounds exactly as Calculate does."""
    from plot_sampling import preview_curve

    context = start({**request, "method": AUTO_METHOD}).get("context")
    if context and context["lower"] and context["upper"]:
        with contextlib.suppress(Exception):
            return preview_curve(context)
    return None


def graph_data(plot: list, variable: str = "x", total=None, viewport=None) -> dict:
    """A zoomed view resamples only the visible x interval and keeps the requested y scale."""
    data = {}
    if viewport is not None:
        left, right, bottom, top = viewport
        if not all(map(math.isfinite, viewport)) or left >= right or bottom >= top:
            raise ValueError("Invalid graph window")
    data["svg"] = graph_svg(plot, variable, coordinates=data, viewport=viewport)
    if data["svg"] and viewport is None and total is not None:
        from plot_sampling import running_area

        # An unreliable sweep must never hide the graph or change the answer.
        with contextlib.suppress(Exception):
            data["sweep"] = running_area(str(plot[0]), float(plot[1]), float(plot[2]), float(total))
    return data


def graph_svg(plot: list, variable: str = "x", *, coordinates=None, viewport=None) -> str | None:
    """The graph as SVG text, or None when nothing could be drawn."""
    import matplotlib

    matplotlib.use("Agg")
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure
    from plot_utils import plot_embedded
    from theme_utils import THEMES, apply_plot_theme

    function, lower, upper, points, *overlay = plot
    theme = THEMES[THEME_NAME]
    figure = Figure(figsize=(6.4, 4.0))
    canvas = FigureCanvasAgg(figure)
    axes = figure.add_subplot(111)
    apply_plot_theme(figure, axes, theme)
    window = viewport[:2] if viewport else None
    if (
        window is None
        and coordinates is not None
        and all(math.isfinite(float(n)) for n in (lower, upper))
    ):
        lo, hi = sorted((float(lower), float(upper)))
        margin = (hi - lo) * 0.1
        window = (lo - margin, hi + margin)
    drawn = plot_embedded(
        str(function),
        float(lower),
        float(upper),
        axes,
        canvas,
        theme,
        split_points=points,
        visible_limits=window,
        points=1201 if window else 257,
        labels={**ui_text("English"), "variable": variable},
    )
    if not drawn:
        return None
    if viewport is not None:
        axes.set_ylim(*viewport[2:])
    if overlay:
        polygons, samples, note = overlay[0]
        for i, (xs, ys) in enumerate(polygons):
            axes.fill(xs, ys, gid=f"rule-{i}", facecolor="#8080ff", edgecolor="navy", alpha=0.35)
        axes.plot(*samples, "o", gid="rule-samples", color="navy", markersize=3)
        if note:
            axes.text(0.02, 0.02, note, gid="rule-note", transform=axes.transAxes, fontsize=8)
    for i, area in enumerate(axes.collections):
        if "PolyCollection" in type(area).__name__:
            area.set_gid(f"integral-area-{i}")
    for i, line in enumerate(axes.lines):
        if line.get_gid() == "bound_line":
            line.set_gid(f"bound-{i}")
    with matplotlib.rc_context({"svg.fonttype": "none"}):
        buffer = io.StringIO()
        figure.savefig(buffer, format="svg", facecolor=figure.get_facecolor())
    if coordinates is not None:
        # Use the very samples used to draw the curve, including holes and adaptive refinements.
        xs, ys = axes.lines[0].get_data()
        coordinates.update(
            rect=list(map(float, axes.get_position().bounds)),
            domain=list(map(float, axes.get_xlim())),
            range=list(map(float, axes.get_ylim())),
            xs=list(map(float, xs)),
            ys=[float(y) if math.isfinite(y) else None for y in ys],
            limits=[float(n) if math.isfinite(float(n)) else None for n in (lower, upper)],
        )
    svg = buffer.getvalue()
    if float(lower) > float(upper):
        svg = svg.replace("<svg ", '<svg data-reverse="true" ', 1)
    return svg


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
