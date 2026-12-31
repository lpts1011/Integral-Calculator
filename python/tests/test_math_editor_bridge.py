import json
import os
import time
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QTWEBENGINE_DISABLE_SANDBOX", "1")
os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS", "--no-sandbox --disable-gpu")

from i18n import ui_text
from parser_utils import evaluate_symbolic_function
from PySide6.QtCore import QCoreApplication, QEvent, QEventLoop, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from qt_result_workspace import ResultWorkspace

from math_editor.panel import MathEditorPanel
from math_editor.syntax import FieldRole, normalize_mathlive_text


class MathEditorBridgeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    # Half a second is usual, but on GitHub an answer once took more than eight.
    def _wait_until(self, predicate, timeout=30000):
        deadline = time.monotonic() + timeout / 1000
        while time.monotonic() < deadline:
            self.app.processEvents(QEventLoop.ProcessEventsFlag.AllEvents, 50)
            if predicate():
                return True
            time.sleep(0.01)
        self.app.processEvents(QEventLoop.ProcessEventsFlag.AllEvents, 50)
        return bool(predicate())

    def _run_javascript(self, panel, script):
        result = []
        panel.web_view.page().runJavaScript(script, result.append)
        self.assertTrue(self._wait_until(lambda: result), "JavaScript did not return")
        return result[0]

    def _delete_panel(self, panel):
        panel.close()
        panel.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.app.processEvents()

    def test_actual_local_page_reaches_qwebchannel_and_round_trips(self):
        panel = MathEditorPanel()
        field = panel.create_field("function", FieldRole.EXPRESSION, "x^2")
        self.addCleanup(self._delete_panel, panel)

        self.assertTrue(self._wait_until(panel.is_ready))
        self.assertEqual(
            self._run_javascript(panel, "window.mathEditor.value('function')"),
            "x^2",
        )

        field.set_text("sin(x)")
        round_trip = self._run_javascript(panel, "window.mathEditor.value('function')")
        self.assertEqual(
            normalize_mathlive_text(round_trip, FieldRole.EXPRESSION).calculator_text,
            "sin(x)",
        )

    def test_a_filled_field_shows_and_reads_what_was_given(self):
        panel = MathEditorPanel()
        field = panel.create_field("function", FieldRole.EXPRESSION)
        self.addCleanup(self._delete_panel, panel)
        self.assertTrue(self._wait_until(panel.is_ready))
        for text, shown in (
            ("sin(x)/x", r"\frac{\sin\left(x\right)}{x}"),
            ("1/sqrt(x)", r"\frac{1}{\sqrt{x}}"),
            ("1/x^2", r"\frac{1}{x^{2}}"),
            ("floor(x)/x", r"\frac{\operatorname{floor}\left(x\right)}{x}"),
        ):
            with self.subTest(text=text):
                field.set_text(text)
                latex = self._run_javascript(
                    panel,
                    "document.querySelector('[data-field-id=\"function\"]').getValue('latex')",
                )
                self.assertEqual(latex.replace(" ", ""), shown)
                read = self._run_javascript(panel, "window.mathEditor.value('function')")
                self.assertEqual(
                    evaluate_symbolic_function(
                        normalize_mathlive_text(read, FieldRole.EXPRESSION).calculator_text
                    ),
                    evaluate_symbolic_function(text),
                )

    def test_a_fraction_after_a_function_is_its_argument(self):
        panel = MathEditorPanel()
        field = panel.create_field("function", FieldRole.EXPRESSION)
        self.addCleanup(self._delete_panel, panel)
        self.assertTrue(self._wait_until(panel.is_ready))
        for latex, meaning in (
            (r"\sin\frac{x}{2}", "sin(x/2)"),
            (r"\frac{x}{2}^2", "(x/2)^2"),
            (r"x+\ln\frac{x+1}{x}", "x+ln((x+1)/x)"),
        ):
            with self.subTest(latex=latex):
                self._run_javascript(
                    panel,
                    "(() => {const f = document.querySelector('[data-field-id=\"function\"]');"
                    f"f.setValue({json.dumps(latex)});"
                    "f.dispatchEvent(new InputEvent('input', {bubbles: true}));})()",
                )
                wanted = evaluate_symbolic_function(meaning)
                self.assertTrue(
                    self._wait_until(
                        lambda wanted=wanted: (
                            field.validation_status == "valid"
                            and evaluate_symbolic_function(field.get_text()) == wanted
                        )
                    ),
                    field.get_text(),
                )

    def test_actual_mathlive_input_reaches_adapter_as_calculator_text(self):
        panel = MathEditorPanel()
        field = panel.create_field("function", FieldRole.EXPRESSION)
        changes = []
        field.changed.connect(changes.append)
        self.addCleanup(self._delete_panel, panel)

        self.assertTrue(self._wait_until(panel.is_ready))
        script = """
            (() => {
                const field = document.querySelector('[data-field-id="function"]');
                field.value = '1/';
                field.dispatchEvent(new InputEvent('input', {bubbles: true, inputType: 'insertText'}));
                return field.getValue('ascii-math');
            })()
        """
        self.assertEqual(self._run_javascript(panel, script), "1/")
        self.assertTrue(self._wait_until(lambda: changes == ["1/"]))
        self.assertEqual(field.get_text(), "1/")
        self.assertEqual(field.validation_status, "incomplete")

    def test_typing_inf_gives_infinity_not_element_of(self):
        panel = MathEditorPanel()
        field = panel.create_field("upper", FieldRole.BOUND)
        panel.resize(400, 200)
        panel.show()
        self.addCleanup(self._delete_panel, panel)
        self.assertTrue(self._wait_until(panel.is_ready))

        for typed, expected in (
            ("inf", "inf"),
            ("-inf", "-inf"),
            ("oo", "inf"),
            ("infty", "inf"),
        ):
            with self.subTest(typed=typed):
                field.set_text("")
                self._run_javascript(panel, "window.mathEditor.focus('upper'); 1")
                self._wait_until(lambda: False, 100)
                QTest.keyClicks(panel.web_view.focusProxy() or panel.web_view, typed, delay=20)
                self.assertTrue(
                    self._wait_until(lambda expected=expected: field.get_text() == expected, 3000),
                    f"{typed!r} gave {field.get_text()!r}",
                )

    def test_typed_and_refilled_step_functions_keep_their_brackets(self):
        panel = MathEditorPanel()
        field = panel.create_field("function", FieldRole.EXPRESSION, "floor(x)+1")
        panel.resize(400, 200)
        panel.show()
        self.addCleanup(self._delete_panel, panel)
        self.assertTrue(self._wait_until(panel.is_ready))

        self.assertEqual(field.get_text(), "floor(x)+1")
        for text in ("floor(x)+1", "x*ceil(x)", "mod(x,2)", "max(x,1)"):
            for how in ("refilled", "typed"):
                with self.subTest(text=text, how=how):
                    field.set_text(text if how == "refilled" else "")
                    if how == "typed":
                        self._run_javascript(panel, "window.mathEditor.focus('function'); 1")
                        self._wait_until(lambda: False, 100)
                        target = panel.web_view.focusProxy() or panel.web_view
                        QTest.keyClicks(target, text, delay=20)
                    self._wait_until(lambda text=text: field.get_text() == text, 3000)
                    shown = self._run_javascript(
                        panel, "document.querySelector('math-field').getValue('latex')"
                    )
                    self.assertEqual(field.get_text(), text)
                    self.assertNotIn("lfloor", str(shown))

    def test_typed_formulas_are_read_as_typed(self):
        from parser_utils import evaluate_symbolic_function

        panel = MathEditorPanel()
        field = panel.create_field("function", FieldRole.EXPRESSION)
        panel.resize(500, 200)
        panel.show()
        self.addCleanup(self._delete_panel, panel)
        self.assertTrue(self._wait_until(panel.is_ready))

        for typed in (
            "log(x)",
            "log(x)^2/(1+x^2)",
            "log10(x)",
            "sin(x)^2/(1+x^2)",
            "x*sin(cos(x)/2)/3",
            "(sin(x)+cos(x))/2",
            "atan(x)/x",
            "x^10",
            "x^2024*(1-x)^12+1",
            "sin(x)^12/x",
            "x^2*5+3",
        ):
            with self.subTest(typed=typed):
                field.set_text("")
                self._run_javascript(panel, "document.activeElement.blur(); 1")
                self._run_javascript(panel, "window.mathEditor.focus('function'); 1")
                self._wait_until(lambda: False, 150)
                target = panel.web_view.focusProxy() or panel.web_view
                QTest.keyClicks(target, typed, delay=20)
                wanted = evaluate_symbolic_function(typed)

                def matches(wanted=wanted):
                    try:
                        return evaluate_symbolic_function(field.get_text()) == wanted
                    except ValueError:
                        return False

                self.assertTrue(self._wait_until(matches, 3000), field.get_text())

    def test_typing_replaces_the_letter_after_d(self):
        panel = MathEditorPanel()
        panel.create_field("function", FieldRole.EXPRESSION, "x^2", slot="integrand")
        field = panel.create_field("variable", FieldRole.EXPRESSION, "x", slot="variable")
        panel.resize(500, 200)
        panel.show()
        self.addCleanup(self._delete_panel, panel)
        self.assertTrue(self._wait_until(panel.is_ready))
        target = panel.web_view.focusProxy() or panel.web_view

        def go_to(name):
            self._run_javascript(panel, f"window.mathEditor.focus('{name}'); 1")
            self._wait_until(lambda: False, 200)

        for typed, letter in (("t", "t"), ("theta", "theta"), ("y", "y")):
            with self.subTest(typed=typed):
                go_to("variable")
                QTest.keyClicks(target, typed, delay=20)
                self.assertTrue(
                    self._wait_until(lambda letter=letter: field.get_text() == letter),
                    field.get_text(),
                )
                go_to("function")
        # An empty box means x again.
        go_to("variable")
        QTest.keyClick(target, Qt.Key.Key_Backspace)
        go_to("function")
        self.assertTrue(self._wait_until(lambda: field.get_text() == "x"), field.get_text())

    def test_a_cleared_formula_does_not_come_back(self):
        panel = MathEditorPanel()
        field = panel.create_field("function", FieldRole.EXPRESSION)
        panel.resize(400, 200)
        panel.show()
        self.addCleanup(self._delete_panel, panel)
        self.assertTrue(self._wait_until(panel.is_ready))
        self._run_javascript(panel, "window.mathEditor.focus('function'); 1")
        self._wait_until(lambda: False, 150)
        target = panel.web_view.focusProxy() or panel.web_view

        QTest.keyClicks(target, "sin(x)/x", delay=20)
        self._wait_until(lambda: "sin" in field.get_text(), 2000)
        field.set_text("")
        QTest.keyClicks(target, "x^2", delay=20)
        self._wait_until(lambda: field.get_text() == "x^2", 3000)

        self.assertEqual(field.get_text(), "x^2")

    def test_a_late_report_does_not_undo_a_filled_field(self):
        """The page reports what was typed after the app has filled the field anew."""
        panel = MathEditorPanel()
        field = panel.create_field("function", FieldRole.EXPRESSION)
        self.addCleanup(self._delete_panel, panel)
        self.assertTrue(self._wait_until(panel.is_ready))
        type_sine = (
            "(() => {const f = document.querySelector('math-field');"
            "f.setValue('\\\\sin(x)');"
            "f.dispatchEvent(new InputEvent('input', {bubbles: true}));})()"
        )

        panel.web_view.page().runJavaScript(type_sine)
        field.set_text("max(x,1)")
        self._run_javascript(panel, "1")
        self._wait_until(lambda: False, 100)
        self.assertEqual(field.get_text(), "max(x,1)")

        # What is typed after that counts again.
        self._run_javascript(panel, type_sine)
        self.assertTrue(self._wait_until(lambda: field.get_text() == "sin(x)"), field.get_text())

    def test_every_math_keyboard_function_key_gives_usable_input(self):
        # MathLive has no command for asin, sign, Min or an nth root, so it
        # returns them as "a s i n (x)" and "root(3)(x)". These keys used to
        # leave the field with text the calculator rejected.
        from qt_math_keyboard import KEY_GROUPS

        panel = MathEditorPanel()
        field = panel.create_field("function", FieldRole.EXPRESSION)
        self.addCleanup(self._delete_panel, panel)
        self.assertTrue(self._wait_until(panel.is_ready))

        payloads = {
            key.label: key.payload
            for _group, keys in KEY_GROUPS
            for key in keys
            if not key.command and "#?" in key.payload
        }
        self.assertIn("asin", payloads)
        self.assertIn("ⁿ√x", payloads)
        for label, payload in payloads.items():
            latex = payload.replace("#0#?", "x").replace("#0", "x").replace("#?", "3")
            script = f"""
                (() => {{
                    const field = document.querySelector('[data-field-id="function"]');
                    field.setValue({json.dumps(latex)}, {{format: 'latex', silenceNotifications: true}});
                    field.dispatchEvent(new InputEvent('input', {{bubbles: true, inputType: 'insertText'}}));
                    return field.getValue('ascii-math');
                }})()
            """
            with self.subTest(key=label):
                ascii_math = self._run_javascript(panel, script)
                state = normalize_mathlive_text(ascii_math, FieldRole.EXPRESSION)
                self.assertEqual(state.status, "valid", f"{ascii_math!r}: {state.error}")
                self.assertTrue(
                    self._wait_until(lambda state=state: field.get_text() == state.calculator_text)
                )

    def test_adapter_contract_and_keyboard_policy(self):
        panel = MathEditorPanel()
        field = panel.create_field("function", FieldRole.EXPRESSION, "x^2")
        self.addCleanup(self._delete_panel, panel)

        self.assertTrue(self._wait_until(panel.is_ready))
        field.clear()
        self.assertEqual(field.get_text(), "")
        self.assertTrue(callable(field.dispatch_command))
        self.assertTrue(callable(field.insert_latex))
        self.assertFalse(panel.has_visible_virtual_keyboard())
        self.assertEqual(
            self._run_javascript(
                panel,
                "document.querySelector('[data-field-id=\\\"function\\\"]').mathVirtualKeyboardPolicy",
            ),
            "manual",
        )
        toggles = json.loads(
            self._run_javascript(
                panel,
                """
            JSON.stringify((() => {
                const field = document.querySelector('[data-field-id="function"]');
                const root = field.shadowRoot;
                const display = part => {
                    const element = root && root.querySelector(`[part~="${part}"]`);
                    return element ? getComputedStyle(element).display : 'missing';
                };
                return {
                    keyboard: display('virtual-keyboard-toggle'),
                    menu: display('menu-toggle'),
                };
            })())
            """,
            )
        )
        self.assertIn(toggles["keyboard"], ("none", "missing"))
        self.assertIn(toggles["menu"], ("none", "missing"))

    def test_editor_field_uses_the_theme_colours(self):
        panel = MathEditorPanel()
        panel.create_field("function", FieldRole.EXPRESSION, "x^2", label="Function")
        self.addCleanup(self._delete_panel, panel)

        self.assertTrue(self._wait_until(panel.is_ready))
        panel.set_theme("Classic")
        colors = json.loads(
            self._run_javascript(
                panel,
                """
            JSON.stringify((() => {
                const field = document.querySelector('[data-field-id="function"]');
                const label = document.querySelector('label');
                const style = getComputedStyle(field);
                return {
                    theme: document.documentElement.dataset.theme,
                    background: style.backgroundColor,
                    foreground: style.color,
                    label: getComputedStyle(label).color,
                    labelFont: getComputedStyle(label).fontFamily,
                };
            })())
            """,
            )
        )
        self.assertEqual(colors["theme"], "Classic")
        self.assertEqual(colors["background"], "rgb(255, 255, 255)")
        self.assertEqual(colors["foreground"], "rgb(0, 0, 0)")
        self.assertEqual(colors["label"], colors["foreground"])
        self.assertIn("Courier New", colors["labelFont"])

    def test_labeled_integral_slots_form_identifiable_layout(self):
        panel = MathEditorPanel()
        reported_heights = []
        panel.content_height_changed.connect(reported_heights.append)
        panel.create_field("upper", FieldRole.BOUND, label="Upper limit", slot="upper-bound")
        panel.create_field("lower", FieldRole.BOUND, label="Lower limit", slot="lower-bound")
        panel.create_field("function", FieldRole.EXPRESSION, label="Function", slot="integrand")
        panel.create_field(
            "parameters", FieldRole.PARAMETERS, label="Parameters", slot="parameters"
        )
        panel.create_field(
            "split_points",
            FieldRole.SPLIT_POINTS,
            label="Split points",
            slot="split-points",
        )
        self.addCleanup(self._delete_panel, panel)

        self.assertTrue(self._wait_until(panel.is_ready))
        layout = json.loads(
            self._run_javascript(
                panel,
                """
            JSON.stringify((() => {
                const box = id => document.querySelector(`[data-field-id="${id}"]`)
                    .closest('.math-field-container').getBoundingClientRect();
                const upper = box('upper');
                const lower = box('lower');
                const integrand = box('function');
                const parameters = box('parameters');
                const split = box('split_points');
                return {
                    integral: document.body.classList.contains('integral-layout'),
                    labels: Array.from(document.querySelectorAll('label')).map(x => x.textContent),
                    slots: Array.from(document.querySelectorAll('.math-field-container')).map(x => x.dataset.slot),
                    boundsBeforeIntegrand: upper.left < integrand.left && lower.left < integrand.left,
                    boundOrder: upper.top < lower.top,
                    compactIntegrand: integrand.height < upper.height + lower.height,
                    parametersHidden: parameters.width === 0 && parameters.height === 0,
                    splitBelow: split.top >= Math.max(lower.bottom, integrand.bottom),
                    gridAreas: getComputedStyle(document.body).gridTemplateAreas,
                    api: Object.keys(window.mathEditor).sort(),
                };
            })())
            """,
            )
        )
        self.assertTrue(layout["integral"])
        self.assertEqual(
            layout["labels"],
            ["Upper limit", "Lower limit", "Function", "Parameters", "Split points"],
        )
        self.assertEqual(
            layout["slots"],
            ["upper-bound", "lower-bound", "integrand", "parameters", "split-points"],
        )
        self.assertEqual(
            layout["api"],
            [
                "createField",
                "executeCommand",
                "focus",
                "insertLatex",
                "setEnabled",
                "setTheme",
                "setValue",
                "value",
            ],
        )
        self.assertTrue(layout["boundsBeforeIntegrand"])
        self.assertTrue(layout["boundOrder"])
        self.assertTrue(layout["compactIntegrand"])
        self.assertTrue(layout["parametersHidden"])
        self.assertTrue(layout["splitBelow"])
        self.assertIn("integral upper integrand differential", layout["gridAreas"])
        self.assertTrue(self._wait_until(lambda: bool(reported_heights)))
        content_height = self._run_javascript(
            panel,
            "Math.ceil(document.querySelector('[data-field-id=\"split_points\"]')"
            ".closest('.math-field-container').getBoundingClientRect().bottom - "
            "document.body.getBoundingClientRect().top)",
        )
        self.assertLessEqual(abs(reported_heights[-1] - content_height), 1)

    def test_insert_latex_uses_the_current_cursor_and_resizes_the_integrand(self):
        panel = MathEditorPanel()
        panel.resize(900, 300)
        panel.show()
        field = panel.create_field(
            "function", FieldRole.EXPRESSION, "x+1", label="Function", slot="integrand"
        )
        self.addCleanup(self._delete_panel, panel)

        self.assertTrue(self._wait_until(panel.is_ready))
        before = self._run_javascript(
            panel,
            "document.querySelector('[data-field-id=\"function\"]')"
            ".closest('.math-field-container').getBoundingClientRect().width",
        )
        self._run_javascript(
            panel,
            "(() => { const field = document.querySelector('[data-field-id=\"function\"]');"
            " field.focus(); field.position = 1; return field.position; })()",
        )
        field.insert_latex("^2")
        self.assertTrue(self._wait_until(lambda: field.get_text() == "x^2+1"))
        self.assertEqual(field.get_text(), "x^2+1")

        field.set_text("sin(x)+cos(x)+exp(x)+log(x)+sqrt(x)")
        details = json.loads(
            self._run_javascript(
                panel,
                "JSON.stringify((() => {"
                " const field = document.querySelector('[data-field-id=\"function\"]');"
                " const container = field.closest('.math-field-container');"
                " return {value: field.getValue('ascii-math'), style: container.style.width,"
                " width: container.getBoundingClientRect().width}; })())",
            )
        )
        self.assertEqual(
            details["value"].replace(" ", ""),
            "sin(x)+cos(x)+e^x+log(x)+sqrt(x)",
        )
        self.assertGreater(details["width"], before, details)

    def test_function_key_template_selects_a_placeholder_for_immediate_typing(self):
        panel = MathEditorPanel()
        field = panel.create_field("function", FieldRole.EXPRESSION)
        self.addCleanup(self._delete_panel, panel)

        self.assertTrue(self._wait_until(panel.is_ready))
        field.insert_latex(r"\sin\left(#?\right)")
        self._run_javascript(
            panel,
            "(() => { const field = document.querySelector('[data-field-id=\"function\"]');"
            " field.insert('x', {format: 'latex', insertionMode: 'replaceSelection'});"
            " return field.getValue('ascii-math'); })()",
        )
        self.assertTrue(self._wait_until(lambda: field.get_text() == "sin(x)"))
        self.assertEqual(field.validation_status, "valid")

    def test_fields_without_slots_keep_generic_vertical_layout(self):
        panel = MathEditorPanel()
        panel.create_field("first", FieldRole.EXPRESSION, label="First")
        panel.create_field("second", FieldRole.BOUND, label="Second")
        self.addCleanup(self._delete_panel, panel)

        self.assertTrue(self._wait_until(panel.is_ready))
        layout = json.loads(
            self._run_javascript(
                panel,
                """
            JSON.stringify((() => {
                const fields = Array.from(document.querySelectorAll('.math-field-container'));
                const first = fields[0].getBoundingClientRect();
                const second = fields[1].getBoundingClientRect();
                return {
                    integral: document.body.classList.contains('integral-layout'),
                    vertical: second.top >= first.bottom,
                };
            })())
            """,
            )
        )
        self.assertFalse(layout["integral"])
        self.assertTrue(layout["vertical"])

    def test_startup_failure_is_native_error_state_without_plain_text_fallback(self):
        panel = MathEditorPanel(
            editor_url="file:///missing-math-editor.html", startup_timeout_ms=250
        )
        failures = []
        panel.startup_failed.connect(failures.append)
        self.addCleanup(self._delete_panel, panel)

        self.assertTrue(self._wait_until(lambda: panel.startup_failed_state, timeout=3000))
        self.assertTrue(failures)
        self.assertIn("local math editor", failures[0].lower())
        self.assertEqual(panel.error_message, "The local math editor could not start.")
        self.assertFalse(panel.has_plain_text_fallback())

    def test_steps_view_shows_the_analysis_methods_and_explanations(self):
        import calculation

        context = calculation.read_context("x^2", "", "-1", "1")
        result = calculation.auto_result("exact", context, timeout=8)
        workspace = ResultWorkspace()
        workspace.set_text(ui_text("English"))
        workspace.set_record(calculation.build_record("exact", result, context))
        steps_view = workspace.steps_view
        steps_view.resize(760, 600)
        steps_view.show()
        self.addCleanup(self._delete_panel, workspace)
        self.addCleanup(self._delete_panel, steps_view)
        self.assertTrue(self._wait_until(steps_view.is_ready))
        self.assertTrue(self._wait_until(lambda: workspace.model["steps_state"] == "available"))
        query = (
            "JSON.stringify({"
            " analysisTitle: document.getElementById('analysis-label').textContent,"
            " analysis: [...document.querySelectorAll('.analysis-line')].map(el => el.textContent),"
            " methods: [...document.querySelectorAll('.method-picker button')].map(el => el.textContent),"
            " whys: document.querySelectorAll('.step-why').length,"
            " steps: document.querySelectorAll('.step').length"
            " })"
        )

        def rendered():
            return json.loads(self._run_javascript(steps_view, query))

        self.assertTrue(self._wait_until(lambda: len(rendered()["methods"]) == 3))
        shown = rendered()
        self.assertEqual(shown["analysisTitle"], "Analysis")
        self.assertTrue(any("Even integrand" in line for line in shown["analysis"]))
        self.assertEqual(
            shown["methods"],
            ["1. Direct integration", "2. Symmetry", "3. Numerical approximation"],
        )
        self.assertEqual(shown["whys"], shown["steps"])
        # Choosing another method shows its steps.
        self._run_javascript(
            steps_view, "document.querySelectorAll('.method-picker button')[1].click(); 1"
        )
        self.assertTrue(self._wait_until(lambda: rendered()["steps"] == 5))

    def test_result_workspace_renders_values_and_symbolic_steps(self):
        workspace = ResultWorkspace()
        workspace.resize(760, 360)
        workspace.set_text(ui_text("English"))
        workspace.set_record(
            {
                "type": "definite",
                "raw": "1/3",
                "raw_type": "exact",
                "numeric_value": 1 / 3,
                "elapsed": 0.125,
                "func": "x^2",
                "resolved_func": "x^2",
                "lower": "0",
                "upper": "1",
            }
        )
        workspace.show()
        steps_view = workspace.steps_view
        steps_view.resize(760, 360)
        steps_view.show()
        self.addCleanup(self._delete_panel, workspace)
        self.addCleanup(self._delete_panel, steps_view)

        self.assertTrue(self._wait_until(workspace.is_ready))
        self.assertTrue(self._wait_until(steps_view.is_ready))
        self.assertTrue(self._wait_until(lambda: workspace.model["steps_state"] == "available"))
        query = (
            "JSON.stringify({"
            " exactLabel: document.getElementById('exact-label').textContent,"
            " resultLabel: document.getElementById('result-label').textContent,"
            " stepsLabel: document.getElementById('steps-label').textContent,"
            " summaryShown: getComputedStyle(document.querySelector('.summary')).display !== 'none',"
            " stepsShown: getComputedStyle(document.getElementById('steps')).display !== 'none',"
            " steps: document.querySelectorAll('.step').length,"
            " stepTitles: [...document.querySelectorAll('.step-title')].map(el => el.textContent),"
            " stepFields: document.querySelectorAll('.step math-field').length"
            " })"
        )

        def rendered(view):
            return json.loads(self._run_javascript(view, query))

        self.assertTrue(self._wait_until(lambda: rendered(steps_view)["steps"] == 6))
        summary, steps = rendered(workspace), rendered(steps_view)
        # The values stay beside the calculator ...
        self.assertEqual(
            [summary["exactLabel"], summary["resultLabel"]],
            ["Exact Result", "Integral Result"],
        )
        self.assertTrue(summary["summaryShown"])
        self.assertFalse(summary["stepsShown"])
        # ... and Integration Steps go to the view under the graph.
        self.assertEqual(steps["stepsLabel"], "Integration Steps")
        self.assertFalse(steps["summaryShown"])
        self.assertTrue(steps["stepsShown"])
        self.assertGreaterEqual(steps["stepFields"], 6)
        self.assertIn("Apply the power rule", steps["stepTitles"])

        # The summary view fits what it shows, with each value on its own row.
        def fitted():
            return workspace.height() == self._run_javascript(
                workspace, "window.resultWorkspace.contentHeight()"
            )

        columns_script = (
            "getComputedStyle(document.querySelector('.summary'))"
            ".gridTemplateColumns.split(' ').length"
        )
        for width, columns in ((480, 1), (900, 2)):
            with self.subTest(width=width):
                workspace.resize(width, workspace.height())
                self.assertTrue(
                    self._wait_until(
                        lambda columns=columns: (
                            self._run_javascript(workspace, columns_script) == columns
                        )
                    )
                )
                self.assertTrue(self._wait_until(fitted))
                self.assertLess(workspace.height(), 200)

        state_text = "document.querySelector('#steps .state')?.textContent || ''"
        # A result without steps (here one without a closed form) must not say
        # "calculate an integral" as if nothing had been calculated.
        workspace.set_record(
            {
                "type": "improper",
                "raw": "",
                "raw_type": "unevaluated",
                "numeric_value": None,
                "elapsed": 0.1,
                "func": "1/x",
                "resolved_func": "1/x",
                "lower": "1",
                "upper": "oo",
            }
        )
        self.assertTrue(
            self._wait_until(
                lambda: (
                    self._run_javascript(steps_view, state_text)
                    == workspace._labels()["steps_unavailable"]
                )
            )
        )

        workspace.clear()
        self.assertTrue(
            self._wait_until(
                lambda: (
                    self._run_javascript(steps_view, state_text)
                    == "Calculate an integral, and its steps appear here."
                )
            )
        )

    def test_principal_value_line_is_rendered(self):
        workspace = ResultWorkspace()
        workspace.resize(760, 360)
        workspace.set_text(ui_text("English"))
        record = {
            "type": "definite",
            "raw": "",
            "raw_type": "divergent",
            "display": "Divergent",
            "numeric_value": None,
            "elapsed": 0.2,
            "func": "1/x",
            "resolved_func": "1/x",
            "lower": "-1",
            "upper": "1",
        }
        workspace.set_record(
            {**record, "principal_value": {"raw": "0", "value": 0.0, "source": "exact"}}
        )
        workspace.show()
        self.addCleanup(self._delete_panel, workspace)
        self.assertTrue(self._wait_until(workspace.is_ready))
        query = (
            "JSON.stringify([...document.querySelectorAll('.principal-value')]"
            ".filter(el => !el.hidden).map(el => el.textContent))"
        )
        self.assertTrue(
            self._wait_until(lambda: json.loads(self._run_javascript(workspace, query)))
        )
        shown = json.loads(self._run_javascript(workspace, query))
        self.assertIn("Cauchy principal value", shown[0])
        self.assertIn("symmetric gap", shown[0])
        workspace.set_record(record)
        self.assertTrue(
            self._wait_until(lambda: json.loads(self._run_javascript(workspace, query)) == [])
        )


if __name__ == "__main__":
    unittest.main()
