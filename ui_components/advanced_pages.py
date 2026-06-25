from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QFrame, QGridLayout, QLabel, QPlainTextEdit, QVBoxLayout, QWidget

from services.advanced_equation_notes import (
    DEFAULT_ADVANCED_EQUATION,
    advanced_equation_checks,
    advanced_equation_summary,
    advanced_equation_text,
)
from services.equation_templates import template_body, templates_for_equation_type

_EQUATION_EDITOR_HEIGHT = 80
_RESULT_BOX_MIN_HEIGHT = 170
_RESULT_BOX_MARGIN = 10
_INPUT_STYLE = "background: #FFFFFF; color: #0F172A; border: 1px solid #B9C2D0; border-radius: 4px;"
_CHECK_OK_STYLE = "background: #ECFDF3; border: 1px solid #5FA874; border-radius: 5px;"
_CHECK_BAD_STYLE = "background: #FDECEC; border: 1px solid #B94A48; border-radius: 5px;"


class AdvancedPageMixin:
    def _create_advanced_equation_page(self):
        scroll, _, layout = self._make_scroll_page()
        title = QLabel("Equation")
        title.setProperty("role", "heading")
        subtitle = QLabel("TPMS surface equation and H diagnostics.")
        subtitle.setProperty("role", "subtle")
        layout.addWidget(title)
        layout.addWidget(subtitle)

        dimensions = self._make_group("Dimensions")
        dimensions_layout = dimensions.layout()
        self._advanced_equation_dimensions(dimensions_layout)
        layout.addWidget(dimensions)

        controls = self._make_group("TPMS Equation")
        controls_layout = controls.layout()
        equation, equation_type, example = self._advanced_equation_controls(controls_layout)
        checks = self._advanced_equation_checks_panel()
        controls_layout.addWidget(checks["panel"])
        box, text = self._advanced_equation_box()
        controls_layout.addWidget(box)
        layout.addWidget(controls)

        def _update():
            summary = advanced_equation_summary(equation.toPlainText(), equation_type.currentText())
            self._update_advanced_equation_checks(checks, summary)
            text.setText(advanced_equation_text(summary))

        timer = QTimer()
        timer.setSingleShot(True)
        timer.setInterval(350)
        timer.timeout.connect(_update)
        equation.textChanged.connect(timer.start)
        equation_type.currentTextChanged.connect(timer.start)
        equation_type.currentTextChanged.connect(lambda text: self._refresh_equation_examples(example, text, equation))
        example.currentTextChanged.connect(lambda text: self._apply_equation_example(equation_type, example, equation, text))
        self.app._advanced_equation_timer = timer
        _update()
        self.app.page_meta["Equation"] = {"title": title, "subtitle": subtitle, "groups": [controls]}
        layout.addStretch()
        return scroll

    def _advanced_equation_dimensions(self, layout) -> None:
        self.add_input(layout, "Equation_bound", "Boundary Shape", is_dropdown=True, combo_items=["Cuboid", "Cylindrical", "Spherical"], wide=196)
        self.add_input(layout, "Equation_radius", "Radius", 1, "mm")
        self.add_input(layout, "Equation_lx", "Sample Length (X)", 5, "mm")
        self.add_input(layout, "Equation_ly", "Sample Width (Y)", 5, "mm")
        self.add_input(layout, "Equation_lz", "Sample Height (Z)", 5, "mm")
        self.add_input(layout, "Equation_mesh", "Mesh Spacing", 0.08, "mm")
        boundary_widget = self.app.inputs["Equation_bound"]
        boundary_widget.currentTextChanged.connect(lambda _text: self.app.update_radius_state("Equation"))

    def _advanced_equation_controls(self, layout):
        self.add_input(
            layout,
            "Equation_type",
            "Equation Type",
            is_dropdown=True,
            combo_items=["Implicit", "RBF", "Parametric", "Discrete"],
            wide=196,
        )
        self.add_input(
            layout,
            "Equation_example",
            "Example",
            is_dropdown=True,
            combo_items=[template.name for template in templates_for_equation_type("Implicit")],
            wide=196,
        )
        equation = QPlainTextEdit()
        equation.setPlainText(DEFAULT_ADVANCED_EQUATION)
        equation.setFixedHeight(_EQUATION_EDITOR_HEIGHT)
        equation.setPlaceholderText(DEFAULT_ADVANCED_EQUATION)
        equation.setStyleSheet(f"QPlainTextEdit {{ {_INPUT_STYLE} }}")
        layout.addWidget(QLabel("Equation"))
        layout.addWidget(equation)
        self.app.inputs["Equation_custom_eq"] = equation
        return equation, self.app.inputs["Equation_type"], self.app.inputs["Equation_example"]

    def _refresh_equation_examples(self, example, equation_type: str, equation) -> None:
        example.blockSignals(True)
        example.clear()
        example.addItems([template.name for template in templates_for_equation_type(equation_type)])
        example.blockSignals(False)
        self._apply_equation_example(self.app.inputs["Equation_type"], example, equation, example.currentText())

    def _apply_equation_example(self, equation_type, example, equation, _text: str) -> None:
        body = template_body(equation_type.currentText(), example.currentText())
        if equation.toPlainText().strip() == body.strip():
            return
        equation.setPlainText(body)

    def _advanced_equation_checks_panel(self) -> dict:
        panel = QWidget()
        grid = QGridLayout(panel)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(4)
        grid.setVerticalSpacing(4)
        items = []
        for index in range(6):
            item = self._advanced_equation_check_item()
            grid.addWidget(item["frame"], index // 3, index % 3)
            items.append(item)
        return {"panel": panel, "items": items}

    def _advanced_equation_check_item(self) -> dict:
        frame = QFrame()
        layout = QVBoxLayout(frame)
        layout.setContentsMargins(5, 3, 5, 3)
        layout.setSpacing(1)
        title = QLabel("")
        title.setStyleSheet("font-weight: 700; color: #16233A; background: transparent; border: none;")
        result = QLabel("")
        result.setStyleSheet("color: #16233A; background: transparent; border: none;")
        layout.addWidget(title)
        layout.addWidget(result)
        return {"frame": frame, "title": title, "result": result}

    def _update_advanced_equation_checks(self, checks: dict, summary) -> None:
        for item, check in zip(checks["items"], advanced_equation_checks(summary)):
            item["title"].setText(check.title)
            item["result"].setText(check.result)
            item["frame"].setStyleSheet(_CHECK_OK_STYLE if check.ok else _CHECK_BAD_STYLE)

    def _advanced_equation_box(self):
        box = QFrame()
        box.setMinimumHeight(_RESULT_BOX_MIN_HEIGHT)
        box.setStyleSheet(f"QFrame {{ {_INPUT_STYLE} }}")
        layout = QVBoxLayout(box)
        layout.setContentsMargins(_RESULT_BOX_MARGIN, _RESULT_BOX_MARGIN, _RESULT_BOX_MARGIN, _RESULT_BOX_MARGIN)
        text = QLabel()
        text.setWordWrap(True)
        text.setTextInteractionFlags(Qt.TextSelectableByMouse)
        text.setStyleSheet("QLabel { background: transparent; color: #1E2E4A; border: none; }")
        layout.addWidget(text)
        layout.addStretch()
        return box, text
