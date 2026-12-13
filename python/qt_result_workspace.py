"""Rendered result workspace shared by all integration tabs."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import fricas_check
from PySide6.QtCore import QThreadPool, QTimer, QUrl, Signal
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QVBoxLayout, QWidget
from qt_async import run_in_background
from result_presenter import (
    build_methods,
    build_result_summary,
    supports_symbolic_steps,
)
from theme_utils import CLASSIC
from variable_names import present

from math_editor.resource_paths import runtime_resource_root


class _MathPage(QWidget):
    """A bundled MathLive page that receives its data through one script call."""

    def __init__(self, page_name: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._ready = False
        self._pending_script: str | None = None
        self._theme_name = CLASSIC

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.view = QWebEngineView(self)
        layout.addWidget(self.view)
        self.view.loadFinished.connect(self._load_finished)
        self.view.load(QUrl.fromLocalFile(str(Path(runtime_resource_root()) / page_name)))

    def is_ready(self) -> bool:
        return self._ready

    @property
    def web_view(self) -> QWebEngineView:
        return self.view

    def set_theme(self, theme_name: str) -> None:
        self._theme_name = str(theme_name)
        self._render()

    def _render(self) -> None:
        raise NotImplementedError

    def _queue_script(self, script: str) -> None:
        if self._ready:
            self.view.page().runJavaScript(script)
        else:
            self._pending_script = script

    def _load_finished(self, ok: bool) -> None:
        self._ready = bool(ok)
        if self._ready:
            script = self._pending_script
            self._pending_script = None
            if script:
                self.view.page().runJavaScript(script)
            else:
                self._render()


class FormulaPreview(_MathPage):
    """Read-only MathLive formula for the selected comparison row."""

    def __init__(self, parent):
        self.formula = ""
        super().__init__("results.html", parent)
        self.setMinimumHeight(95)

    def display(self, formula):
        self.formula = formula
        self._render()

    def _render(self):
        self._queue_script(
            """
            (async formula => {
                await customElements.whenDefined("math-field");
                const field = document.createElement("math-field");
                field.readOnly = true;
                field.setValue(formula, {format: "latex", silenceNotifications: true});
                document.body.replaceChildren(field);
                document.body.style.overflow = "auto";
            })("""
            + json.dumps(self.formula)
            + ");"
        )


class ResultStepsView(_MathPage):
    """The Integration Steps section of the results page, shown on its own.

    ResultWorkspace owns the data and sends this view the same payload it
    renders itself, so the two parts always show the same result.
    """

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__("results.html", parent)
        self._payload: dict[str, Any] | None = None
        self.setObjectName("resultStepsView")
        self.setMinimumHeight(160)

    def set_payload(self, payload: dict[str, Any]) -> None:
        self._payload = dict(payload, part="steps")
        self._render()

    def scroll_to_steps(self) -> None:
        self._queue_script("window.resultWorkspace.scrollToSteps();")

    def _render(self) -> None:
        if self._payload is None:
            return
        self._queue_script(
            f"window.resultWorkspace.setData({json.dumps(self._payload, ensure_ascii=False)});"
        )


class ResultWorkspace(_MathPage):
    """Display result values immediately and derive symbolic steps off-thread.

    The values stay in this view; the steps go to ``steps_view``, which the
    main window places under the graph.
    """

    # (record, verdict) once FriCAS's value for a definite result is compared.
    fricas_checked = Signal(object, object)

    def __init__(self, parent: QWidget | None = None, *, thread_pool=None) -> None:
        super().__init__("results.html", parent)
        self.steps_view = ResultStepsView()
        self._thread_pool = thread_pool or QThreadPool.globalInstance()
        self._generation = 0
        self._record: dict[str, Any] | None = None
        # FriCAS's answer for the calculation now running, kept until its record arrives.
        self._live_calc_id: int | None = None
        self._fricas_answers: dict[int, Any] = {}
        self._text: dict[str, object] = {}
        self._stale = False
        self._variable = "x"
        self._model = build_result_summary(None)
        self.setObjectName("resultWorkspace")
        # The summary is short; the view fits it once the page reports its height.
        self.setFixedHeight(96)
        self._fitted_width = -1

    @property
    def model(self) -> dict[str, Any]:
        return dict(self._model)

    def set_record(self, record: dict[str, Any] | None) -> None:
        self._generation += 1
        generation = self._generation
        self._record = record
        self._variable = str((record or {}).get("variable") or "x")
        self._model = present(build_result_summary(record), self._variable)
        if record and isinstance(record.get("fricas_check"), dict):
            self._model["fricas_check"] = dict(record["fricas_check"])
        elif (
            record and record.get("fricas_pending") and record.get("calc_id") == self._live_calc_id
        ):
            self._model["fricas_check"] = {"state": "checking"}
        self._render()
        self._compare_fricas()
        if not supports_symbolic_steps(record):
            return
        record_copy = dict(record or {})
        run_in_background(
            self._thread_pool,
            lambda: build_methods(record_copy, alternatives=False),
            on_result=lambda steps: self._show_first(generation, steps, record_copy),
            on_error=lambda _error: self._finish_steps(generation, []),
        )

    def _show_first(self, generation: int, steps: object, record: dict[str, Any]) -> None:
        """Show the first derivation at once and look for other methods behind it."""
        self._finish_steps(generation, steps)
        if generation != self._generation or not steps:
            return
        run_in_background(
            self._thread_pool,
            lambda: build_methods(record, primary=steps[0]["steps"]),
            on_result=lambda found: (
                len(found) > len(steps) and self._finish_steps(generation, found)
            ),
            on_error=lambda _error: None,
        )

    def clear(self) -> None:
        self.set_record(None)

    def set_stale(self, stale: bool) -> None:
        """The inputs no longer match the shown result (or match it again)."""
        if stale == self._stale:
            return
        self._stale = stale
        # A page that is still loading gets the state with its data.
        if self._ready:
            script = f"window.resultWorkspace.setStale({json.dumps(stale)});"
            self._queue_script(script)
            self.steps_view._queue_script(script)
            self._schedule_fit()

    def is_stale(self) -> bool:
        return self._stale

    def expect_fricas_answer(self, calc_id: int) -> None:
        """A new calculation started a FriCAS check; older answers no longer count."""
        self._live_calc_id = calc_id
        self._fricas_answers.clear()

    def set_fricas_answer(self, calc_id: int, answer: Any) -> None:
        if calc_id != self._live_calc_id:
            return
        self._fricas_answers[calc_id] = answer
        self._compare_fricas()

    def _compare_fricas(self) -> None:
        record = self._record
        if not record or self._model.get("fricas_check") != {"state": "checking"}:
            return
        answer = self._fricas_answers.pop(record.get("calc_id"), None)
        if answer is None:
            return
        snapshot = dict(record)
        run_in_background(
            self._thread_pool,
            lambda: fricas_check.compare(answer, snapshot),
            on_result=lambda check: self._finish_fricas(record, check),
            on_error=lambda _error: self._finish_fricas(record, {"state": "no_form"}),
        )

    def _finish_fricas(self, record: dict[str, Any], check: dict) -> None:
        record["fricas_check"] = dict(check)
        if (
            check.get("state") == "found"
            and check.get("text")
            and record.get("raw_type") == "unevaluated"
            and record.get("numeric_value") is not None
        ):
            record.update(
                raw_type="exact",
                raw=check["text"],
                exact_source="fricas",
                display_value=check["text"],
            )
            if self._record is record:
                self.set_record(record)
        elif self._record is record:
            self._model["fricas_check"] = dict(check)
            self._render()
        # The history keeps the verdict even if another record is shown now.
        self.fricas_checked.emit(record, check)

    def set_text(self, text: dict[str, object]) -> None:
        self._text = dict(text)
        self._render()

    def scroll_to_steps(self) -> None:
        self.steps_view.scroll_to_steps()

    def _finish_steps(self, generation: int, steps: object) -> None:
        if generation != self._generation:
            return
        methods = (
            [present(m, self._variable) for m in steps if isinstance(m, dict) and m.get("steps")]
            if isinstance(steps, list)
            else []
        )
        self._model["methods"] = methods
        self._model["steps"] = list(methods[0]["steps"]) if methods else []
        self._model["steps_state"] = "available" if self._model["steps"] else "unavailable"
        # The summary page does not show the steps, so only the steps page changes.
        self.steps_view.set_payload(self._payload())

    def _payload(self) -> dict[str, Any]:
        return {
            "model": self._model,
            "labels": self._labels(),
            "theme": self._theme_name,
            "stale": self._stale,
        }

    def _labels(self) -> dict[str, str]:
        keys = (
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
            "recognized_note",
            "verification_inconclusive",
            "step_recognized",
            "giac_note",
            "rules_note",
            "step_rules",
            "step_giac",
            "fricas_note",
            "step_fricas",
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
            "external_derivation_unavailable",
            "step_verify",
            "step_improper_limit",
            "fricas_verification",
            "fricas_checking",
            "fricas_agrees",
            "fricas_found",
            "fricas_differs",
            "fricas_no_form",
            "fricas_timeout",
            "fricas_agrees_diverges",
            "fricas_says_diverges",
            "fricas_diverges",
            "fricas_no_finite",
            "exact_searching",
            "engine_note",
            "engine_divergent",
            "engine_check_failed",
            "engine_check_unavailable",
            "engine_no_form",
            "engine_not_covered",
            "engine_timeout",
            "engine_unavailable",
        )
        labels = {key: str(value) for key, value in self._text.items() if isinstance(value, str)}
        for key in keys:
            labels.setdefault(key, key.replace("_", " ").title())
        return labels

    def _render(self) -> None:
        payload = self._payload()
        self.steps_view.set_payload(payload)
        self._queue_script(
            "window.resultWorkspace.setData({});".format(
                json.dumps(dict(payload, part="summary"), ensure_ascii=False)
            )
        )
        self._schedule_fit()

    def _load_finished(self, ok: bool) -> None:
        super()._load_finished(ok)
        # A slow page load can finish after the timers from the first render.
        if ok:
            self._schedule_fit()

    def _schedule_fit(self) -> None:
        # Typeset math can settle a moment after the data arrives.
        for delay in (0, 150, 600):
            QTimer.singleShot(delay, self._measure)

    def _measure(self) -> None:
        if self._ready:
            self.view.page().runJavaScript(
                "window.resultWorkspace && window.resultWorkspace.contentHeight()",
                self._fit_height,
            )

    def _fit_height(self, height: object) -> None:
        if isinstance(height, (int, float)) and height > 0 and int(height) != self.height():
            self.setFixedHeight(int(height))

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt API
        super().resizeEvent(event)
        if event.size().width() != self._fitted_width:
            self._fitted_width = event.size().width()
            self._schedule_fit()


__all__ = ["ResultStepsView", "ResultWorkspace"]
