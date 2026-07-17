"""Numerical integration and method comparison for the calculator screen."""

import time
from dataclasses import dataclass, replace

from integration_engine import (
    DEFAULT_COUNTS,
    CalculationCancelled,
    NumericalOptions,
    check_cancelled,
    default_count,
    get_options,
)
from interval_utils import build_subintervals, parse_split_points
from numeric_methods import (
    build_numeric_callable,
    compute_numerical_integral,
    validate_numeric_integrand,
)
from parser_utils import evaluate_symbolic_function, parse_input_to_float
from special_points import piece_function, split_points

import calengine as np


@dataclass(frozen=True)
class Tab2Inputs:
    func_str: str
    input_func: str
    shown_func: str
    params_text: str
    integration_method: str
    lower_text: str
    upper_text: str
    lower: float
    upper: float
    delta: float | None = None
    split_text: str = ""
    options: NumericalOptions | None = None


def prepare_tab2_inputs(
    func_str,
    integration_method,
    lower_text,
    upper_text,
    delta_text="",
    split_text="",
    *,
    shown_func=None,
    input_func=None,
    params_text="",
    options=None,
):
    if not lower_text or not upper_text:
        raise ValueError("Numerical integration requires both lower and upper limits.")
    lower = parse_input_to_float(lower_text)
    upper = parse_input_to_float(upper_text)
    if not (np.isfinite(lower) and np.isfinite(upper)):
        raise ValueError("Numerical methods need finite limits; choose Auto for infinite limits.")
    delta = None
    if delta_text:
        delta = parse_input_to_float(delta_text)
        if not np.isfinite(delta) or delta <= 0:
            raise ValueError("Step size (delta) must be positive.")

    return Tab2Inputs(
        func_str=func_str,
        input_func=input_func or func_str,
        shown_func=shown_func or func_str,
        params_text=params_text,
        integration_method=integration_method,
        lower_text=lower_text,
        upper_text=upper_text,
        lower=lower,
        upper=upper,
        delta=delta,
        split_text=split_text,
        options=get_options(options),
    )


def run_numerical_integration(inputs):
    """Return (value, error estimate, segments) for prepared inputs."""
    expr = evaluate_symbolic_function(inputs.func_str)
    return compute_segmented_numerical_integral(
        expr,
        inputs.integration_method,
        build_numeric_callable(expr),
        inputs.lower,
        inputs.upper,
        inputs.delta,
        inputs.split_text,
        options=inputs.options,
    )


def compute_segmented_numerical_integral(
    expr,
    integration_method,
    f_num,
    lower,
    upper,
    delta=None,
    split_text="",
    progress_callback=None,
    *,
    options=None,
):
    opts = get_options(options)
    manual_points = parse_split_points(split_text, lower, upper)
    auto_points = split_points(expr, lower, upper)
    intervals = build_subintervals(lower, upper, sorted(set(manual_points + auto_points)))
    if not intervals:
        return 0.0, None, []

    if delta is None and opts.intervals is None and integration_method in DEFAULT_COUNTS:
        count = default_count(integration_method, len(intervals), opts.max_evaluations)
        opts = replace(opts, intervals=count)

    total = 0.0
    squared_error = 0.0
    deterministic_error = 0.0
    evaluations = 0
    started = time.perf_counter()
    has_error = False
    segment_results = []
    progress_callback = progress_callback or (lambda value: None)

    for index, (left, right) in enumerate(intervals):
        segment_function = piece_function(expr, f_num, left, right, auto_points)
        validate_numeric_integrand(
            expr,
            segment_function,
            left,
            right,
            allow_endpoint_singularities=integration_method
            in {"Auto", "Adaptive Gauss-Kronrod", "Oscillatory Quadrature"},
        )

        def segment_progress(value, idx=index):
            progress_callback(int((idx * 100 + value) / len(intervals)))

        remaining = opts.max_evaluations - evaluations
        if remaining < 32:
            raise ValueError("Evaluation budget exceeded across subintervals.")
        segment_options = replace(
            opts,
            epsabs=opts.epsabs / len(intervals),
            max_evaluations=remaining,
            max_seconds=max(1e-9, opts.max_seconds - (time.perf_counter() - started)),
            seed=opts.seed + index * 104729,
        )
        value, error_estimate, diagnostics = compute_numerical_integral(
            integration_method,
            segment_function,
            left,
            right,
            delta,
            segment_progress,
            options=segment_options,
            return_diagnostics=True,
        )
        evaluations += diagnostics["evaluations"]
        total += value
        if error_estimate is not None:
            has_error = True
            if diagnostics["error_kind"] == "standard_error":
                squared_error += float(error_estimate) ** 2
            else:
                deterministic_error += abs(float(error_estimate))
        segment_results.append(
            {
                "lower": left,
                "upper": right,
                "result": value,
                "error": error_estimate,
                "diagnostics": diagnostics,
            }
        )

    progress_callback(100)
    combined_error = deterministic_error + float(np.sqrt(squared_error)) if has_error else None
    if combined_error is not None and combined_error > max(opts.epsabs, opts.epsrel * abs(total)):
        for segment in segment_results:
            segment["diagnostics"]["status"] = "tolerance_not_met"
    if options is None and integration_method in {
        "Rectangle",
        "Trapezoidal",
        "Simpson",
        "Simpson 3/8",
        "Romberg",
    }:
        combined_error = None
    return float(total), combined_error, segment_results


def compare_numerical_methods(inputs):
    import statistics

    from reference_utils import independent_reference

    opts = get_options(inputs.options)
    check_cancelled(opts.cancel)
    expr = evaluate_symbolic_function(inputs.func_str)
    f_num = build_numeric_callable(expr)
    reference, reference_kind = independent_reference(
        inputs.func_str, inputs.lower, inputs.upper, cancel=opts.cancel
    )
    methods = [
        "Rectangle",
        "Trapezoidal",
        "Simpson",
        "Simpson 3/8",
        "Romberg",
        "Gaussian Quadrature",
        "Adaptive Simpson",
        "Adaptive Gauss-Kronrod",
        "Oscillatory Quadrature",
        "Monte Carlo",
    ]
    rows = []
    for method in methods:
        check_cancelled(opts.cancel)
        try:
            # Warm caches and validate outside the timed repeated measurements.
            compute_segmented_numerical_integral(
                expr,
                method,
                f_num,
                inputs.lower,
                inputs.upper,
                inputs.delta,
                inputs.split_text,
                options=opts,
            )
            times = []
            for trial in range(opts.repeats):
                check_cancelled(opts.cancel)
                trial_options = replace(opts, seed=opts.seed + trial)
                started = time.perf_counter()
                value, estimate, segments = compute_segmented_numerical_integral(
                    expr,
                    method,
                    f_num,
                    inputs.lower,
                    inputs.upper,
                    inputs.delta,
                    inputs.split_text,
                    options=trial_options,
                )
                times.append(time.perf_counter() - started)
            actual_error = abs(value - reference) if reference is not None else None
            target = max(opts.epsabs, opts.epsrel * abs(value))
            status = (
                "ok"
                if actual_error is not None and actual_error <= target
                else "accuracy_not_confirmed"
            )
            rows.append(
                {
                    "method": method,
                    "result": value,
                    "error": estimate,
                    "actual_error": actual_error,
                    "time": statistics.median(times),
                    "segments": len(segments),
                    "status": status,
                    "evaluations": sum(part["diagnostics"]["evaluations"] for part in segments),
                    "reference": reference,
                    "reference_kind": reference_kind,
                    "repeats": opts.repeats,
                    "error_kind": "standard_error"
                    if method == "Monte Carlo"
                    else "estimated_absolute_error",
                }
            )
        except CalculationCancelled:
            raise
        except Exception as exc:
            rows.append(
                {
                    "method": method,
                    "result": None,
                    "error": None,
                    "actual_error": None,
                    "time": 0.0,
                    "segments": 0,
                    "status": str(exc),
                    "evaluations": 0,
                    "reference": reference,
                    "reference_kind": reference_kind,
                    "repeats": opts.repeats,
                }
            )
    check_cancelled(opts.cancel)
    return rows
