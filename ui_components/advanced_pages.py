from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QFrame, QGridLayout, QLabel, QLineEdit, QPlainTextEdit, QVBoxLayout, QWidget

from localization import PAGE_TITLES
from services.advanced_equation_notes import (
    DEFAULT_ADVANCED_EQUATION,
    advanced_equation_checks,
    advanced_equation_summary,
    advanced_equation_text,
)
from services.equation_templates import template_body, templates_for_equation_type
from services.dimension_label_text import SAMPLE_HEIGHT_Z_LABEL, SAMPLE_LENGTH_X_LABEL, SAMPLE_WIDTH_Y_LABEL
from services.weierstrass_surfaces import (
    DEFAULT_WEIERSTRASS_SURFACE,
    WEIERSTRASS_IMPLICIT_MODE,
    WEIERSTRASS_SURFACES,
    implicit_equation,
    scaled_implicit_equation,
)
from ui_components.gui_slices import drain_slices

_EQUATION_EDITOR_HEIGHT = 80
_RESULT_BOX_MIN_HEIGHT = 170
_RESULT_BOX_MARGIN = 10
_INPUT_STYLE = "background: #FFFFFF; color: #0F172A; border: 1px solid #B9C2D0; border-radius: 4px;"
_CHECK_OK_STYLE = "background: #ECFDF3; border: 1px solid #5FA874; border-radius: 5px;"
_CHECK_BAD_STYLE = "background: #FDECEC; border: 1px solid #B94A48; border-radius: 5px;"
_IMPLICIT_BAR_STYLE = (
    "QPlainTextEdit { font-size: 10px; color: #6B4A00; background: #FFF8DC; "
    "border: 1px solid #D4AF37; border-radius: 4px; padding: 3px 7px; }"
)
_IMPLICIT_BAR_HEIGHT = 58


class AdvancedPageMixin:
    def _create_weierstrass_page(self, mode: str):
        return drain_slices(self._create_weierstrass_page_steps(mode))

    def _create_weierstrass_page_steps(self, mode: str):
        scroll, _, layout = self._make_scroll_page()
        existing_input_keys = set(self.app.inputs)
        title, _subtitle = self._add_mode_page_header(layout, mode, self._weierstrass_subtitle(mode))
        parameters = self._make_group("Surface Parameters")
        dimensions = self._make_group(PAGE_TITLES["EN"]["sample"])
        yield from self._add_weierstrass_control_steps(parameters.layout(), dimensions.layout(), mode)
        layout.addWidget(parameters)
        layout.addWidget(dimensions)
        yield
        if mode == WEIERSTRASS_IMPLICIT_MODE:
            self._add_weierstrass_equation(layout, mode)
        else:
            self._add_parametric_implicit_bar(layout, mode)
        yield
        new_keys = [key for key in self.app.inputs if key not in existing_input_keys]
        slider_keys = [key for key in new_keys if isinstance(self.app.inputs[key], QLineEdit)]
        live_widgets = [self.app.inputs[key] for key in new_keys]
        _group, live_toggle, _controls = self._add_live_slider_panel(
            layout, mode, slider_keys, live_widgets
        )
        self.app.page_meta[mode] = {
            "title": title, "subtitle": _subtitle, "groups": [parameters, dimensions], "live_toggle": live_toggle,
            "section_titles": {"parameters": parameters, "sample": dimensions},
        }
        layout.addStretch()
        return scroll

    def _weierstrass_subtitle(self, mode: str) -> str:
        if mode == WEIERSTRASS_IMPLICIT_MODE:
            return "Editable F(X,Y,Z)=0 form for custom equation generation."
        return "Sample a Weierstrass minimal surface in (u,v) and generate a shell mesh."

    def _add_weierstrass_control_steps(self, layout, sample_layout, mode: str):
        self.add_input(layout, f"{mode}_surface", "Surface", is_dropdown=True, combo_items=list(WEIERSTRASS_SURFACES), wide=196)
        yield
        if mode == WEIERSTRASS_IMPLICIT_MODE:
            self.add_input(layout, f"{mode}_a", "Equation Parameter a", 1.0)
            self.add_input(layout, f"{mode}_thickness", "Iso Half-Width", 0.12)
        else:
            self.add_input(layout, f"{mode}_umin", "Parameter From", -1.5)
            self.add_input(layout, f"{mode}_umax", "Parameter To", 1.5)
            self.add_input(layout, f"{mode}_samples", "Parameter Samples", 48)
            self.add_input(layout, f"{mode}_scale", "Surface Scale", 1.0, "mm")
            self.add_input(layout, f"{mode}_thickness", "Shell Half-Width", 0.12, "mm")
        yield
        self._add_weierstrass_repeat_controls(layout, mode)
        self.add_input(sample_layout, f"{mode}_bound", "Boundary Shape", is_dropdown=True, combo_items=["Cuboid", "Cylindrical", "Spherical"], wide=196)
        self.add_input(sample_layout, f"{mode}_radius", "Radius", 1, "mm")
        yield
        self.add_input(sample_layout, f"{mode}_lx", SAMPLE_LENGTH_X_LABEL, 5, "mm")
        self.add_input(sample_layout, f"{mode}_ly", SAMPLE_WIDTH_Y_LABEL, 5, "mm")
        self.add_input(sample_layout, f"{mode}_lz", SAMPLE_HEIGHT_Z_LABEL, 5, "mm")
        self.add_input(sample_layout, f"{mode}_mesh", "Mesh Spacing", 0.08, "mm")
        self.app.inputs[f"{mode}_bound"].currentTextChanged.connect(lambda _text: self.app.update_radius_state(mode))

    def _add_weierstrass_repeat_controls(self, layout, mode: str) -> None:
        """Add module repetition counts shared by both Weierstrass generators."""
        self.add_input(layout, f"{mode}_repeat_count_x", "Repeat X", 1)
        self.add_input(layout, f"{mode}_repeat_count_y", "Repeat Y", 1)
        self.add_input(layout, f"{mode}_repeat_count_z", "Repeat Z", 1)

    def _add_weierstrass_equation(self, layout, mode: str) -> None:
        group = self._make_group("Custom Equation")
        equation = QPlainTextEdit(implicit_equation(DEFAULT_WEIERSTRASS_SURFACE))
        equation.setFixedHeight(_EQUATION_EDITOR_HEIGHT)
        equation.setStyleSheet(f"QPlainTextEdit {{ {_INPUT_STYLE} }}")
        group.layout().addWidget(equation)
        self.app.inputs[f"{mode}_custom_eq"] = equation
        surface = self.app.inputs[f"{mode}_surface"]
        surface.currentTextChanged.connect(lambda name: equation.setPlainText(implicit_equation(name)))
        layout.addWidget(group)

    def _add_parametric_implicit_bar(self, layout, mode: str) -> None:
        """Show the implicit equation matching the selected parametric surface."""
        equation_bar = QPlainTextEdit()
        self._configure_implicit_bar(equation_bar)
        self.app.inputs[f"{mode}_implicit_equation"] = equation_bar
        surface = self.app.inputs[f"{mode}_surface"]
        scale = self.app.inputs[f"{mode}_scale"]
        def update() -> None:
            equation_bar.setPlainText(
                scaled_implicit_equation(surface.currentText(), self._weierstrass_scale_value(scale))
            )

        surface.currentTextChanged.connect(lambda _name: update())
        scale.textChanged.connect(lambda _value: update())
        update()
        layout.addWidget(equation_bar)

    def _configure_implicit_bar(self, equation_bar) -> None:
        """Apply the shared read-only yellow equation-bar presentation."""
        equation_bar.setReadOnly(True)
        equation_bar.setFixedHeight(_IMPLICIT_BAR_HEIGHT)
        equation_bar.setStyleSheet(_IMPLICIT_BAR_STYLE)
        equation_bar.setToolTip("Implicit equation of the selected scaled parametric surface")

    def _weierstrass_scale_value(self, scale_input) -> float:
        """Read the scale field while the user may still be editing it."""
        try:
            return float(scale_input.text())
        except ValueError:
            return 1.0

    def _create_advanced_equation_page(self):
        return drain_slices(self._create_advanced_equation_page_steps())

    def _create_advanced_equation_page_steps(self, initial_summary=None):
        scroll, _, layout = self._make_scroll_page()
        title, subtitle = self._add_mode_page_header(
            layout,
            "Equation",
            "TPMS surface equation and H diagnostics.",
        )

        dimensions = self._make_group("Dimensions")
        yield
        dimensions_layout = dimensions.layout()
        self._advanced_equation_dimensions(dimensions_layout)
        layout.addWidget(dimensions)
        yield

        controls = self._make_group("TPMS Equation")
        controls_layout = controls.layout()
        equation, equation_type, example = self._advanced_equation_controls(controls_layout)
        yield
        checks = yield from self._advanced_equation_check_steps()
        analysis = self._make_group("Analysis")
        analysis.layout().addWidget(checks["panel"])
        box, text = self._advanced_equation_box()
        analysis.layout().addWidget(box)
        layout.addWidget(controls)
        layout.addWidget(analysis)
        yield

        def show_summary(summary):
            self._update_advanced_equation_checks(checks, summary)
            text.setText(advanced_equation_text(summary))

        def _update():
            show_summary(advanced_equation_summary(equation.toPlainText(), equation_type.currentText()))

        timer = QTimer()
        timer.setSingleShot(True)
        timer.setInterval(350)
        timer.timeout.connect(_update)
        equation.textChanged.connect(timer.start)
        equation_type.currentTextChanged.connect(timer.start)
        equation_type.currentTextChanged.connect(lambda text: self._refresh_equation_examples(example, text, equation))
        example.currentTextChanged.connect(lambda text: self._apply_equation_example(equation_type, example, equation, text))
        self.app._advanced_equation_timer = timer
        if initial_summary is None:
            _update()
        else:
            show_summary(initial_summary)
        self.app.page_meta["Equation"] = {
            "title": title, "subtitle": subtitle, "groups": [controls, dimensions, analysis],
            "section_titles": {"sample": dimensions, "parameters": controls},
        }
        layout.addStretch()
        return scroll

    def _advanced_equation_dimensions(self, layout) -> None:
        self.add_input(layout, "Equation_bound", "Boundary Shape", is_dropdown=True, combo_items=["Cuboid", "Cylindrical", "Spherical"], wide=196)
        self.add_input(layout, "Equation_radius", "Radius", 1, "mm")
        self.add_input(layout, "Equation_lx", SAMPLE_LENGTH_X_LABEL, 5, "mm")
        self.add_input(layout, "Equation_ly", SAMPLE_WIDTH_Y_LABEL, 5, "mm")
        self.add_input(layout, "Equation_lz", SAMPLE_HEIGHT_Z_LABEL, 5, "mm")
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

    def _advanced_equation_check_steps(self):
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
            yield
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
