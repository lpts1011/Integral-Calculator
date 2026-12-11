"""Math Tools: integration helpers listed in one window."""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass

from error_utils import friendly_error_message, is_cancellation
from math_extensions import (
    compute_area_between,
    compute_area_breakdown,
    compute_geometry_bundle,
    compute_polar_area,
    integration_by_parts_helper,
    substitution_integral_helper,
)
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QListWidget,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)
from qt_dialogs import show_error_dialog
from qt_jobs import JobRunner
from qt_result_workspace import ToolResultView
from theme_utils import CLASSIC

from math_editor.panel import MathEditorPanel
from math_editor.syntax import FieldRole


@dataclass(frozen=True)
class FieldSpec:
    """Explicit declaration of one mathematical input or output field."""

    name: str
    label: str
    role: FieldRole
    default: str = ""


def _page_key(title: str) -> str:
    """The results key for a tool, such as "area_between_curves"."""
    return re.sub(r"[^a-z0-9]+", "_", title.lower()).strip("_")


def _number(value: float) -> str:
    return rf"\approx {value:.10g}"


class MathToolsDialog(QDialog):
    """Integration helpers, listed on the left and shown one at a time."""

    def __init__(
        self,
        parent: QWidget | None = None,
        *,
        initial_function: str = "",
        text: dict[str, object] | None = None,
        theme_name: str = CLASSIC,
        panel_factory=MathEditorPanel,
        result_view_factory=ToolResultView,
    ) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        self.panel_factory = panel_factory
        self.initial_function = str(initial_function).strip()
        self.text = dict(text or {})
        self.theme_name = str(theme_name)
        self.math_fields: dict[str, object] = {}
        self.math_panels: dict[str, QWidget] = {}
        self.pages: dict[str, QWidget] = {}
        self.results: dict[str, list[dict[str, str]]] = {}
        self._page_keys: list[str] = []
        self.actions: dict[str, QPushButton] = {}
        self.native_controls: dict[str, QWidget] = {}

        self.job_runner = JobRunner(self)
        self.finished.connect(self.job_runner.close)
        self._job_title = "Calculation"
        self.cancel_button = QPushButton(
            str(self.text.get("cancel_calculation", "Cancel calculation")), self
        )
        self.cancel_button.hide()
        self.cancel_button.clicked.connect(self.job_runner.cancel)
        self.job_runner.busy_changed.connect(self._set_job_busy)
        self.setWindowTitle(str(self.text.get("math_tools", "Math Tools")))
        self.resize(900, 680)

        self.tool_list = QListWidget(self)
        self.tool_list.setFixedWidth(210)
        self.tool_list.setSpacing(3)
        self.stack = QStackedWidget(self)
        self.result_view = result_view_factory(self)
        self.result_view.set_theme(self.theme_name)
        self.tool_list.currentRowChanged.connect(self._show_page)
        tool_area = QVBoxLayout()
        tool_area.addWidget(self.stack, stretch=3)
        tool_area.addWidget(self.result_view, stretch=2)
        body = QHBoxLayout()
        body.addWidget(self.tool_list)
        body.addLayout(tool_area, stretch=1)
        layout = QVBoxLayout(self)
        layout.addLayout(body)
        layout.addWidget(self.cancel_button)

        # Each page holds a live math editor (a web view), so a page is built
        # the first time it is shown; most sessions use one or two tools.
        self._builders = (
            ("Area", self._build_area),
            ("Area Between Curves", self._build_between),
            ("Polar Area", self._build_polar),
            ("Arc Length & Volume", self._build_geometry),
            ("Integration Techniques", self._build_techniques),
        )
        self._containers: list[QWidget] = []
        self._building = 0
        self._busy = False
        # English labels, kept so set_text can translate the built pages again.
        self._field_labels: dict[str, tuple[QWidget, str]] = {}
        self._button_labels: dict[str, str] = {}
        self._form_labels: list[tuple[QFormLayout, QWidget, str]] = []
        for title, _build in self._builders:
            panel_key = _page_key(title)
            self._page_keys.append(panel_key)
            self.results[panel_key] = []
            container = QWidget(self)
            container_layout = QVBoxLayout(container)
            container_layout.setContentsMargins(0, 0, 0, 0)
            self._containers.append(container)
            self.stack.addWidget(container)
            self.tool_list.addItem(self._tr(title))
        self.tool_list.setCurrentRow(0)

    def is_page_built(self, index: int) -> bool:
        return self._builders[index][0] in self.pages

    def set_text(self, text: dict[str, object]) -> None:
        """Show the open dialog in another language."""
        self.text = dict(text or {})
        self.setWindowTitle(str(self.text.get("math_tools", "Math Tools")))
        self.cancel_button.setText(str(self.text.get("cancel_calculation", "Cancel calculation")))
        for row, (title, _build) in enumerate(self._builders):
            self.tool_list.item(row).setText(self._tr(title))
        for name, (panel, label) in self._field_labels.items():
            setter = getattr(panel, "set_field_label", None)
            if setter is not None:
                setter(name, self._tr(label))
        for action_id, label in self._button_labels.items():
            self.actions[action_id].setText(self._tr(label))
        for form, control, label in self._form_labels:
            form_label = form.labelForField(control)
            if form_label is not None:
                form_label.setText(self._tr(label))

    def set_theme(self, theme_name: str) -> None:
        """Follow the main window's theme while the dialog is open."""
        self.theme_name = str(theme_name)
        for panel in self.math_panels.values():
            panel.set_theme(self.theme_name)
        self.result_view.set_theme(self.theme_name)

    def _tr(self, english: str) -> str:
        """Translate a Math Tools phrase, falling back to English."""
        return str(self.text.get("tool_text", {}).get(english, english))

    def _active_function_default(self, fallback: str) -> str:
        return self.initial_function or fallback

    def _page(
        self,
        title: str,
        specs: tuple[FieldSpec, ...],
    ) -> tuple[QWidget, QVBoxLayout]:
        page = QWidget(self)
        page_layout = QVBoxLayout(page)
        panel = self.panel_factory(page)
        panel_key = _page_key(title)
        self.math_panels[panel_key] = panel
        for spec in specs:
            field = panel.create_field(
                spec.name,
                spec.role,
                spec.default,
                label=self._tr(spec.label),
            )
            self.math_fields[spec.name] = field
            self._field_labels[spec.name] = (panel, spec.label)
            if self._busy:
                field.set_enabled(False)
        panel.set_theme(self.theme_name)
        minimum_editor_height = max(90, 58 * len(specs))
        panel.setMinimumHeight(minimum_editor_height)
        if hasattr(panel, "content_height_changed"):
            # Grow with the editor's rendered content so no field is clipped.
            panel.content_height_changed.connect(
                lambda height, panel=panel, minimum=minimum_editor_height: panel.setMinimumHeight(
                    max(minimum, int(height) + 4)
                )
            )
        page_layout.addWidget(panel)
        page_layout.addStretch(1)

        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setWidget(page)
        self._containers[self._building].layout().addWidget(scroll)
        self.pages[title] = page
        return page, page_layout

    def _field(self, name: str) -> str:
        return self.math_fields[name].get_text().strip()

    def _show_page(self, index: int) -> None:
        if 0 <= index < len(self._builders) and not self.is_page_built(index):
            self._building = index
            self._builders[index][1]()
        self.stack.setCurrentIndex(index)
        if 0 <= index < len(self._page_keys):
            self.result_view.set_rows(self.results[self._page_keys[index]])

    def _set_result(self, page: str, rows) -> None:
        self.results[page] = list(rows)
        if self._page_keys[self.stack.currentIndex()] == page:
            self.result_view.set_rows(self.results[page])

    def result_text(self, page: str) -> str:
        """The page's latest result as plain text, one row per line."""
        lines = []
        for row in self.results[page]:
            if "heading" in row:
                lines.append(row["heading"])
            else:
                lines.append(f"{row.get('label', '')} {row.get('text', '')}".strip())
        return "\n".join(lines)

    @staticmethod
    def _math(label: str, latex: str, text: str) -> dict[str, str]:
        return {"label": label, "latex": latex, "text": text}

    def _exact_row(self, label: str, result: dict) -> dict[str, str]:
        latex = result["latex"]["exact"]
        if latex:
            return self._math(label, latex, result["exact"])
        if result["exact"] is None:
            note = "No closed form; the numerical value is shown below."
        else:
            note = "The exact form is too complex; the numerical value is shown below."
        return {"label": label, "text": self._tr(note)}

    def _button(
        self,
        page: QWidget,
        layout: QVBoxLayout,
        action_id: str,
        label: str,
        callback: Callable[[], object],
    ) -> QPushButton:
        english = label
        button = QPushButton(self._tr(english), page)
        button.clicked.connect(lambda _checked=False: self._guard(self._tr(english), callback))
        button.setEnabled(not self._busy)
        self.actions[action_id] = button
        self._button_labels[action_id] = english
        layout.insertWidget(
            self._control_insertion_index(layout),
            button,
            0,
            Qt.AlignmentFlag.AlignHCenter,
        )
        return button

    def _guard(self, title: str, callback: Callable[[], object]) -> object | None:
        try:
            self._job_title = title
            return callback()
        except Exception as exc:
            self._show_error(title, exc)
            return None

    def _show_error(self, title: str, error) -> None:
        if is_cancellation(error):
            return  # The user stopped the job; there is nothing to report.
        show_error_dialog(
            self, title, friendly_error_message(error, table=self.text.get("message_text"))
        )

    def _set_job_busy(self, busy):
        self._busy = bool(busy)
        for field in self.math_fields.values():
            field.set_enabled(not busy)
        for control in self.native_controls.values():
            control.setEnabled(not busy)
        for button in self.actions.values():
            button.setEnabled(not busy)
        self.cancel_button.setVisible(busy)

    def _submit_job(self, function, arguments, present):
        title = self._job_title
        return self.job_runner.submit(
            function, arguments, present, lambda error: self._show_error(title, error)
        )

    def _native_form(self, layout: QVBoxLayout) -> QFormLayout:
        form = QFormLayout()
        layout.insertLayout(self._control_insertion_index(layout), form)
        return form

    @staticmethod
    def _control_insertion_index(layout: QVBoxLayout) -> int:
        # Controls go after the editor and earlier controls, before the stretch.
        return max(0, layout.count() - 1)

    def _build_area(self) -> None:
        page, layout = self._page(
            "Area",
            (
                FieldSpec(
                    "area.function",
                    "Function:",
                    FieldRole.EXPRESSION,
                    self._active_function_default("x"),
                ),
                FieldSpec("area.lower", "Lower limit:", FieldRole.BOUND, "-1"),
                FieldSpec("area.upper", "Upper limit:", FieldRole.BOUND, "1"),
            ),
        )
        tr = self._tr

        def compute():
            arguments = (
                self._field("area.function"),
                self._field("area.lower"),
                self._field("area.upper"),
            )

            def present(area):
                self._set_result(
                    "area",
                    [
                        self._math(label, f"{area[key]:.12g}", f"{area[key]:.12g}")
                        for label, key in (
                            (tr("Signed integral:"), "signed"),
                            (tr("Absolute area:"), "absolute"),
                            (tr("Positive area:"), "positive_area"),
                            (tr("Negative area:"), "negative_area"),
                        )
                    ],
                )
                return area

            return self._submit_job(compute_area_breakdown, arguments, present)

        self._button(page, layout, "area.compute", "Compute Area", compute)

    def _build_between(self) -> None:
        page, layout = self._page(
            "Area Between Curves",
            (
                FieldSpec("between.f", "f(x):", FieldRole.EXPRESSION, "x+2"),
                FieldSpec("between.g", "g(x):", FieldRole.EXPRESSION, "x^2"),
                FieldSpec("between.lower", "Lower limit (optional):", FieldRole.BOUND, ""),
                FieldSpec("between.upper", "Upper limit (optional):", FieldRole.BOUND, ""),
            ),
        )
        tr = self._tr

        def compute():
            arguments = tuple(
                self._field(f"between.{name}") for name in ("f", "g", "lower", "upper")
            )

            def present(result):
                tex = result["latex"]
                rows = [{"heading": tr("Area between curves")}]
                if result["limits_from_meetings"]:
                    rows.append(
                        {
                            "label": tr("Note:"),
                            "text": tr(
                                "No limits were given, so the region runs between the outermost points where the curves meet."
                            ),
                        }
                    )
                if result["meetings"]:
                    rows.append(
                        self._math(
                            tr("Curves meet at:"),
                            rf"x = {tex['meetings']}",
                            "x = " + ", ".join(result["meetings"]),
                        )
                    )
                else:
                    rows.append(
                        {
                            "label": tr("Curves meet at:"),
                            "text": tr("The curves do not meet in this interval."),
                        }
                    )
                # One integral per line; a long sum would run off the page.
                for index, piece in enumerate(result["pieces"]):
                    label = tr("Upper curve minus lower curve:") if index == 0 else ""
                    plus = "" if index == 0 else "+ "
                    rows.append(self._math(label, plus + piece["latex"], plus + piece["text"]))
                rows += [
                    self._exact_row(tr("Exact area:"), result),
                    self._math(
                        tr("Numeric area:"), _number(result["numeric"]), f"{result['numeric']:.10g}"
                    ),
                ]
                self._set_result("area_between_curves", rows)
                return result

            return self._submit_job(compute_area_between, arguments, present)

        self._button(page, layout, "between.compute", "Compute Area Between Curves", compute)

    def _build_polar(self) -> None:
        page, layout = self._page(
            "Polar Area",
            (
                FieldSpec("polar.radius", "r(θ):", FieldRole.EXPRESSION, "2*cos(theta)"),
                FieldSpec("polar.lower", "θ lower limit:", FieldRole.BOUND, "-pi/2"),
                FieldSpec("polar.upper", "θ upper limit:", FieldRole.BOUND, "pi/2"),
            ),
        )
        tr = self._tr

        def compute():
            arguments = (
                self._field("polar.radius"),
                self._field("polar.lower"),
                self._field("polar.upper"),
            )

            def present(result):
                self._set_result(
                    "polar_area",
                    (
                        self._math(
                            tr("Polar area formula:"),
                            r"A=\frac{1}{2}\int r(\theta)^{2}\,d\theta",
                            "A = 1/2 ∫ r(θ)² dθ",
                        ),
                        self._math(
                            tr("Integrand:"), result["latex"]["integrand"], result["integrand"]
                        ),
                        self._exact_row(tr("Exact area:"), result),
                        self._math(
                            tr("Numeric area:"),
                            _number(result["numeric"]),
                            f"{result['numeric']:.10g}",
                        ),
                    ),
                )
                return result

            return self._submit_job(compute_polar_area, arguments, present)

        self._button(page, layout, "polar.compute", "Compute Polar Area", compute)

    def _build_geometry(self) -> None:
        page, layout = self._page(
            "Arc Length & Volume",
            (
                FieldSpec(
                    "geometry.function",
                    "Function:",
                    FieldRole.EXPRESSION,
                    self._active_function_default("x"),
                ),
                FieldSpec("geometry.lower", "Lower limit:", FieldRole.BOUND, "0"),
                FieldSpec("geometry.upper", "Upper limit:", FieldRole.BOUND, "1"),
            ),
        )
        axis = QComboBox(page)
        axis.addItems(("x", "y"))
        axis.setEnabled(not self._busy)
        self.native_controls["geometry.axis"] = axis
        form = self._native_form(layout)
        form.addRow(self._tr("Rotation axis:"), axis)
        self._form_labels.append((form, axis, "Rotation axis:"))
        tr = self._tr

        def compute():
            arguments = (
                self._field("geometry.function"),
                self._field("geometry.lower"),
                self._field("geometry.upper"),
                axis.currentText(),
            )

            def present(payload):
                arc, volume = payload
                rows = []
                for heading, result in (
                    (tr("Arc length"), arc),
                    (tr("Volume of revolution"), volume),
                ):
                    rows += [
                        {"heading": heading},
                        self._math(
                            tr("Integrand:"), result["latex"]["integrand"], result["integrand"]
                        ),
                    ]
                    if result.get("note"):
                        rows.append({"label": tr("Note:"), "text": tr(result["note"])})
                    rows += [
                        self._exact_row(tr("Exact:"), result),
                        self._math(
                            tr("Numeric:"), _number(result["numeric"]), f"{result['numeric']:.10g}"
                        ),
                    ]
                self._set_result("arc_length_volume", rows)
                return arc, volume

            return self._submit_job(compute_geometry_bundle, arguments, present)

        self._button(page, layout, "geometry.compute", "Compute Arc Length and Volume", compute)

    def _build_techniques(self) -> None:
        page, layout = self._page(
            "Integration Techniques",
            (
                FieldSpec(
                    "techniques.function", "Integrand:", FieldRole.EXPRESSION, "2*x*cos(x^2)"
                ),
                FieldSpec("techniques.substitution", "Substitution:", FieldRole.EQUATION, "u=x^2"),
                FieldSpec("techniques.u", "By parts u:", FieldRole.EXPRESSION, "x"),
                FieldSpec("techniques.dv", "By parts dv:", FieldRole.EXPRESSION, "exp(x)"),
            ),
        )
        tr = self._tr

        def substitution():
            arguments = (self._field("techniques.function"), self._field("techniques.substitution"))

            def present(result):
                tex = result["latex"]
                self._set_result(
                    "integration_techniques",
                    (
                        {"heading": tr("Substitution")},
                        self._math("", f"u = {tex['u']}", f"u = {result['u']}"),
                        self._math(
                            "", rf"\frac{{du}}{{dx}} = {tex['du_dx']}", f"du/dx = {result['du_dx']}"
                        ),
                        self._math("", f"x(u) = {tex['x_of_u']}", f"x(u) = {result['x_of_u']}"),
                        self._math(
                            tr("Transformed integrand:"),
                            tex["transformed_integrand"],
                            result["transformed_integrand"],
                        ),
                    ),
                )
                return result

            return self._submit_job(substitution_integral_helper, arguments, present)

        def by_parts():
            arguments = (self._field("techniques.u"), self._field("techniques.dv"))

            def present(result):
                tex = result["latex"]
                du = "" if tex["du"] == "1" else tex["du"] + r"\,"
                self._set_result(
                    "integration_techniques",
                    (
                        {"heading": tr("Integration by parts")},
                        self._math("", f"u = {tex['u']}", f"u = {result['u']}"),
                        self._math("", rf"du = {du}dx", f"du = {result['du']} dx"),
                        self._math("", rf"dv = {tex['dv']}\,dx", f"dv = {result['dv']} dx"),
                        self._math("", f"v = {tex['v']}", f"v = {result['v']}"),
                        self._math(
                            tr("Remaining integrand v·du:"),
                            tex["remaining_integrand"],
                            result["remaining_integrand"],
                        ),
                        self._math(
                            tr("Result:"), f"{tex['result']} + C", f"{result['result']} + C"
                        ),
                    ),
                )
                return result

            return self._submit_job(integration_by_parts_helper, arguments, present)

        self._button(page, layout, "techniques.substitute", "Show Substitution", substitution)
        self._button(page, layout, "techniques.parts", "Show By Parts", by_parts)


__all__ = ["FieldSpec", "MathToolsDialog"]
