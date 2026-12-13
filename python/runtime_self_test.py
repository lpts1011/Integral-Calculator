"""Exercise the packaged runtime without opening an interactive window."""

import json
import math
import sys
import time
from pathlib import Path


def run():
    from calculation import auto_result, build_record, read_context
    from numeric_methods import build_numeric_callable
    from parser_utils import evaluate_symbolic_function
    from PySide6.QtCore import QCoreApplication, QEvent, QTimer
    from PySide6.QtWidgets import QApplication
    from symbolic_methods import compute_tab1_result
    from tab2_logic import compute_segmented_numerical_integral

    from math_editor.panel import MathEditorPanel
    from math_editor.syntax import FieldRole, normalize_mathlive_text

    checks = {}
    for name, expression, expected in (
        ("oscillation", "sin(10000*x)", (1 - math.cos(10000)) / 10000),
        ("narrow_peak", "exp(-100000000*(x-0.12345)^2)", math.sqrt(math.pi) / 10000),
        ("endpoint", "1/sqrt(x)", 2.0),
    ):
        expr = evaluate_symbolic_function(expression)
        value, error, segments = compute_segmented_numerical_integral(
            expr, "Auto", build_numeric_callable(expr), 0.0, 1.0, None, options={}
        )
        if abs(value - expected) > 1e-8:
            raise AssertionError(f"{name}: unexpected result {value}")
        checks[name] = {
            "value": value,
            "error": error,
            "method": segments[0]["diagnostics"]["method"],
        }
    symbol = compute_tab1_result("sin(x)", "0", "pi")
    if abs(symbol["numeric_value"] - 2) > 1e-10:
        raise AssertionError("Symbolic worker result mismatch")
    checks["symbolic_worker"] = True
    request = read_context("a*x", "a=5", "0", "a")
    answer = auto_result("exact", request, timeout=8)
    if answer.get("raw_result") != "125/2":
        raise AssertionError("The parameter in the upper limit lost its value")
    checks["parameter_limit"] = answer["raw_result"]
    field = normalize_mathlive_text("root(3)(root(3)(x)-1)", FieldRole.EXPRESSION)
    context = read_context(field.calculator_text, "", "0", "1")
    result = auto_result("exact", context, timeout=8)
    if not math.isclose(result["numeric_value"], -81 / 140, rel_tol=1e-8):
        raise AssertionError("Nested cube root result mismatch")
    if result["raw_type"] != "exact" or result["raw_result"] != "-81/140":
        raise AssertionError("Missing root substitution")
    positive = read_context("sqrt(x^(2/3))", "", "-8", "0")
    magnitude = auto_result("exact", positive, timeout=8)
    if magnitude["numeric_value"] != 12:
        raise AssertionError("Nested real power lost its sign")
    checks["nested_real_power"] = magnitude["numeric_value"]
    checks["root_substitution"] = result["raw_result"]
    from value_recognition import recognize_value

    form = recognize_value(read_context("1/(1+x^2)", "", "0", "1"), math.pi / 4)
    if form != "pi/4":
        raise AssertionError("Missing numerical recognition")
    checks["recognized"] = form
    from giac_engine import giac_available, giac_integral

    checks["giac"] = (
        giac_integral("sqrt(tan(x))", "0", "pi/4") if giac_available() else "unavailable"
    )
    from fricas_engine import fricas_antiderivative, fricas_command, fricas_definite
    from fricas_session import default_session
    from result_presenter import build_symbolic_steps

    if fricas_command():
        # A fresh install loads FriCAS's modules slowly the first time, so
        # these first requests get a long allowance.
        for warm in ("integrate(1/(1+x^2),x=0..1)", "integrate(sin(x^2),x)"):
            default_session().evaluate([warm], timeout=180)
        definite = fricas_definite("1/(1+x^2)", "0", "1")
        primitive = fricas_antiderivative("sin(x**2)")
        if definite != "pi/4" or "fresnels" not in (primitive or ""):
            raise AssertionError(f"FriCAS returned unexpected answers: {definite}, {primitive}")
        checks["fricas"] = {"definite": definite, "antiderivative": primitive}
    else:
        checks["fricas"] = "unavailable"

    lesson = read_context("x*exp(x)", "", "0", "1")
    record = build_record("exact", auto_result("exact", lesson, timeout=8), lesson)
    lesson_keys = [step["key"] for step in build_symbolic_steps(record)]
    if "step_parts_formula" not in lesson_keys:
        raise AssertionError("Missing integration by parts derivation")
    checks["teaching_steps"] = lesson_keys
    cycle = read_context("exp(x)*sin(x)", "", "", "")
    cycle_record = build_record("exact", auto_result("exact", cycle, timeout=8), cycle)
    cycle_keys = [step["key"] for step in build_symbolic_steps(cycle_record)]
    if cycle_keys.count("step_parts_formula") != 2 or "step_isolate_integral" not in cycle_keys:
        raise AssertionError("Missing cyclic integration by parts derivation")
    checks["cyclic_parts"] = True
    textbook = read_context("x^5*sqrt(4+3*x^3)", "", "0", "1")
    textbook_record = build_record("exact", auto_result("exact", textbook, timeout=8), textbook)
    if not any(
        step["key"] == "step_rubi_binomial" for step in build_symbolic_steps(textbook_record)
    ):
        raise AssertionError("Missing Rubi binomial substitution")
    checks["rubi_teaching"] = True
    pole = read_context("tan(x)", "", "0", "3")
    if auto_result("exact", pole, timeout=8).get("raw_type") != "divergent":
        raise AssertionError("The analysis did not find the pole of tan(x) at pi/2")
    odd = auto_result("exact", read_context("1/x", "", "-1", "1"), timeout=8)
    principal = odd.get("principal_value") or {}
    if odd.get("raw_type") != "divergent" or principal.get("raw") != "0":
        raise AssertionError(f"Missing the principal value of 1/x on [-1, 1]: {principal}")
    checks["principal_value"] = principal["raw"]
    from result_presenter import build_methods

    even = read_context("x^2", "", "-1", "1")
    methods = build_methods(build_record("exact", auto_result("exact", even, timeout=8), even))
    labels = [method["label"] for method in methods]
    if "Symmetry" not in labels or not all(step.get("why") for step in methods[0]["steps"]):
        raise AssertionError(f"Missing methods or explanations: {labels}")
    checks["analysis_and_methods"] = labels
    from engine_choice import compare_engines

    comparison = compare_engines("exact", read_context("x^2", "", "0", "1"), timeout=8)
    checks["engine_comparison"] = {row["engine"]: row["verdict"] for row in comparison["rows"]}
    if checks["engine_comparison"]["sympy"] != "verified":
        raise AssertionError(f"Engine comparison failed: {checks['engine_comparison']}")
    checks["real_odd_roots"] = result["numeric_value"]
    app = QApplication.instance() or QApplication([])
    app.setQuitOnLastWindowClosed(False)
    panel = MathEditorPanel()
    panel.create_field("self-test", FieldRole.EXPRESSION, "x^2")
    started = time.monotonic()
    while not panel.is_ready() and time.monotonic() - started < 10:
        app.processEvents()
        time.sleep(0.01)
    if not panel.is_ready():
        raise AssertionError("Offline editor did not reach Qt WebChannel")
    checks["offline_editor_bridge"] = True
    panel.close()
    panel.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    app.processEvents()
    # Let Qt emit aboutToQuit and drain its native WebEngine shutdown work.
    QTimer.singleShot(0, app.quit)
    app.exec()
    payload = {"passed": True, "checks": checks}
    if "--self-test-output" in sys.argv:
        index = sys.argv.index("--self-test-output")
        Path(sys.argv[index + 1]).write_text(json.dumps(payload, indent=2) + "\n")
    if sys.stdout is not None:
        print(json.dumps(payload, indent=2))
    return 0
