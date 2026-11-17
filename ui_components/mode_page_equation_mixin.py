from PySide6.QtWidgets import QSizePolicy

from constants import (
    EQUATION_TEXT_MAX_HEIGHT,
    EQUATION_TEXT_MIN_HEIGHT,
    EQUATION_TEXT_USER_MAX_HEIGHT,
    EQUATION_TEXT_VERTICAL_PADDING,
    TRUSS_LATTICE_LABEL,
)
from core.libraries import get_lattice_equation
from localization import MODE_SUBTITLES
from services.custom_equation_catalog import get_custom_equation
from services.equation_box_height_state import load_equation_box_height, save_equation_box_height
from services.mode_definition_notes import mode_definition_note
from services.model_service_constants import CORE_LAYERS_MODE
from services.structure_equation_choice import is_equation_structure
from services.transformation_equation_notes import mode_equation_note
from .custom_widgets import (
    _ResizableDragScrollPlainTextEdit,
)
from .collapsible_group_box import create_collapsible_group_box
from .fusion_pages import (
    create_sequential_merge_page as _create_sequential_merge_page_helper,
    on_sequential_apply as _on_sequential_apply_helper,
    sequential_equation_text as _sequential_equation_text_helper,
)
from .button_factory import make_action_button

_SLIDER_MIN = -500   # → -5.00
_SLIDER_MAX = 500    # →  5.00
_SLIDER_SCALE = 100  # integer / scale = float value

class ModePageEquationMixin:
        def _sequential_equation_text(self, mode: str):
            return _sequential_equation_text_helper(self, mode)

        def _create_sequential_merge_page(self, mode: str):
            return _create_sequential_merge_page_helper(self, mode)

        def _on_sequential_apply(self, mode: str):
            return _on_sequential_apply_helper(self, mode)

        def _create_fusion_page(self):
            return self._create_sequential_merge_page("Fusion")

        def _on_fusion_apply(self):
            self._on_sequential_apply("Fusion")

        def _rebuild_fusion_regions(self, count):
            self._rebuild_sequential_regions("Fusion", count)

        def _fusion_equation_text(self):
            return self._sequential_equation_text("Fusion")

        def _make_group(self, title):
            return create_collapsible_group_box(title, getattr(self, "_incremental_page_container", None))

        def _create_equation_group(self):
            group = self._make_group("Definitions and Equations")
            group.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
            box = _ResizableDragScrollPlainTextEdit()
            box.setReadOnly(True)
            box.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
            box.setMinimumHeight(EQUATION_TEXT_MIN_HEIGHT)
            box.setMaximumHeight(EQUATION_TEXT_USER_MAX_HEIGHT)
            box.setStyleSheet("background: #FCFBF5; color: #1E2E4A;")
            box.setPlaceholderText("Select text with left click. Use middle-button drag to scroll long content.")
            self._restore_equation_box_height(box)
            box.userHeightChanged.connect(save_equation_box_height)
            box.textChanged.connect(lambda current_box=box: self._sync_equation_box_height(current_box))
            self._sync_equation_box_height(box)
            group.layout().addWidget(box)
            group.setChecked(False)
            return group, box

        def _restore_equation_box_height(self, box) -> None:
            height = load_equation_box_height()
            if height is not None:
                box.set_user_height(height)

        def _sync_equation_box_height(self, box) -> None:
            if hasattr(box, "has_user_height") and box.has_user_height():
                return
            line_count = max(1, box.document().blockCount())
            line_height = box.fontMetrics().lineSpacing()
            content_height = line_count * line_height + EQUATION_TEXT_VERTICAL_PADDING
            height = max(EQUATION_TEXT_MIN_HEIGHT, min(EQUATION_TEXT_MAX_HEIGHT, content_height))
            box.setFixedHeight(height)

        def _set_equation_text(self, box, text):
            if box.toPlainText() != text:
                box.setPlainText(text)

        def _mode_equation_text(self, mode):
            if mode in {"Hybrid", "Advanced", "Architecture Regions"} or self._is_fusion_mode(mode) or mode == CORE_LAYERS_MODE:
                return self._sequential_equation_text(mode)
            family = self._family_for_mode(mode)
            if mode == "Hierarchic":
                primary = self.app.inputs[f"{mode}_type"].currentText()
                secondary_family = self._family_key_from_text(self.app.inputs["hi_family2"].currentText())
                secondary = self.app.inputs["hi_type2"].currentText()
                return (
                    f"Primary Structure\n{primary}:\n{self._display_equation(primary, family)}\n\n"
                    f"Secondary Structure ({self.app.inputs['hi_family2'].currentText()})\n{secondary}:\n{self._display_equation(secondary, secondary_family)}"
                )
            lattice = self.app.inputs[f"{mode}_type"].currentText()
            equation = self._selected_structure_equation(mode, lattice, family)
            text = f"{lattice}\n{equation}"
            operation_note = mode_equation_note(mode)
            if operation_note:
                text = f"{text}\n\n{operation_note}"
            definition_note = mode_definition_note(mode)
            if definition_note:
                text = f"{text}\n\n{definition_note}"
            if mode == "Gradient":
                text = f"{text}\n\n{self._gradient_definition_text()}"
            return self._append_twist_note(text, mode)

        def _selected_structure_equation(self, mode: str, name: str, family: str) -> str:
            """Return the custom editor text or the selected catalog equation."""
            if not is_equation_structure(name):
                return self._display_equation(name, family)
            editor = self.app.inputs.get(f"{mode}_custom_eq")
            text = editor.toPlainText().strip() if editor is not None else ""
            return text or "Custom equation not provided."

        def _display_equation(self, name: str, family: str) -> str:
            custom = get_custom_equation(family, name)
            return custom.equation if custom is not None else get_lattice_equation(name, family)

        def _bind_mode_equation(self, mode, box):
            if mode in {"Hybrid", "Advanced", "Architecture Regions"} or self._is_fusion_mode(mode) or mode == CORE_LAYERS_MODE:
                self._set_equation_text(box, self._sequential_equation_text(mode))
                return

            def _update():
                self._set_equation_text(box, self._mode_equation_text(mode))

            self.app.inputs[f"{mode}_type"].currentTextChanged.connect(lambda _text: _update())
            custom_editor = self.app.inputs.get(f"{mode}_custom_eq")
            if custom_editor is not None:
                custom_editor.textChanged.connect(_update)
            if mode == "Gradient":
                self._bind_gradient_equation_controls(_update)
            twist_toggle = self.app.inputs.get(f"{mode}_twist_enabled")
            generated_toggle = self.app.inputs.get(f"{mode}_twist_after_generated")
            if twist_toggle is not None:
                twist_toggle.toggled.connect(lambda _checked: _update())
            if generated_toggle is not None:
                generated_toggle.toggled.connect(lambda _checked: _update())
            if mode == "Hierarchic":
                self.app.inputs["hi_family2"].currentTextChanged.connect(lambda _text: _update())
                self.app.inputs["hi_type2"].currentTextChanged.connect(lambda _text: _update())
            _update()

        def _bind_gradient_equation_controls(self, update) -> None:
            for key in self._gradient_equation_input_keys():
                widget = self.app.inputs.get(key)
                if hasattr(widget, "textChanged"):
                    widget.textChanged.connect(lambda _text: update())
                if hasattr(widget, "toggled"):
                    widget.toggled.connect(lambda _checked: update())
            selector = getattr(self.app, "_gradient_coord_selector", None)
            if selector is not None:
                selector.systemChanged.connect(lambda _system: update())
            for key in ("_gradient_btn_density", "_gradient_btn_cell"):
                button = getattr(self.app, key, None)
                if button is not None:
                    button.clicked.connect(lambda _checked=False: update())

        @staticmethod
        def _gradient_equation_input_keys() -> tuple[str, ...]:
            return (
                "g_cell", "g_cp_dens", "g_helical_en", "g_helical_turns",
                "g_helical_soft", "g_helical_softness", "g_x_en", "g_x_s",
                "g_x_m", "g_x_e", "g_y_en", "g_y_s", "g_y_m", "g_y_e",
                "g_z_en", "g_z_s", "g_z_m", "g_z_e",
            )

        def _gradient_definition_text(self) -> str:
            mode = self._active_gradient_mode()
            lines = ["Gradient method", f"Mode: {self._gradient_mode_label(mode)}"]
            lines.extend(self._gradient_equation_lines(mode))
            system = getattr(self.app, "_gradient_coord_system", "cartesian")
            lines.append(f"Coordinate system: {system}")
            lines.extend(self._gradient_coordinate_notes(system))
            lines.append(f"Base cell size: {self._gradient_input_text('g_cell', '1')} mm")
            if mode == "cell_pitch":
                lines.append(f"Fixed density for cell-pitch gradient: {self._gradient_input_text('g_cp_dens', '30')}%")
            lines.extend(self._gradient_axis_lines(mode))
            lines.extend(self._gradient_helical_lines())
            return "\n".join(lines)

        @staticmethod
        def _gradient_coordinate_notes(system: str) -> list[str]:
            if system == "cartesian":
                return []
            return [
                "Viewport and exported geometry remain in Cartesian XYZ coordinates.",
                "Angular/Azimuth uses atan2 in [-180, 180]; unequal endpoint values create a branch-cut transition.",
            ]

        @staticmethod
        def _gradient_equation_lines(mode: str) -> list[str]:
            common = [
                "For each enabled coordinate q_i:",
                "u_i = (q_i - q_i,min) / (q_i,max - q_i,min)",
            ]
            if mode == "cell_pitch":
                return [
                    *common,
                    "a_i,start/middle/end = L_i / N_i,start/middle/end.",
                    "a_i(u_i) is linear start-to-middle for u_i<=0.5 and middle-to-end after 0.5.",
                    "A blank middle keeps linear start-to-end cell size; density is fixed by cp_density.",
                    "If multiple coordinates are enabled, their local cell-pitch effects are combined in the sampled field.",
                ]
            return [
                *common,
                "T_i(u_i) is linear start-to-middle for u_i<=0.5 and middle-to-end after 0.5.",
                "A blank middle uses the legacy straight start-to-end threshold interpolation.",
                "T(x) = mean_i T_i(u_i) across enabled coordinates.",
            ]

        def _active_gradient_mode(self) -> str:
            if hasattr(self.app, "_is_gradient_parameter_menu_active") and not self.app._is_gradient_parameter_menu_active():
                return "density"
            return getattr(self.app, "_gradient_mode", "density")

        @staticmethod
        def _gradient_mode_label(mode: str) -> str:
            if mode == "cell_pitch":
                return "Cell-pitch gradient; n(u) changes across enabled coordinates."
            return "Density gradient; rho(u) changes across enabled coordinates."

        def _gradient_axis_lines(self, mode: str) -> list[str]:
            unit = "n" if mode == "cell_pitch" else "%"
            lines = ["Active coordinates:"]
            for key in ("x", "y", "z"):
                lines.append(self._gradient_axis_line(key, unit))
            return lines

        def _gradient_axis_line(self, key: str, unit: str) -> str:
            label = self._gradient_axis_label(key)
            enabled = "on" if self._input_checked(f"g_{key}_en") else "off"
            start = self._gradient_input_text(f"g_{key}_s", "0")
            middle = self._gradient_input_text(f"g_{key}_m", "") or "Auto"
            end = self._gradient_input_text(f"g_{key}_e", "0")
            middle_value = middle if middle == "Auto" else f"{middle}{unit}"
            return f"- {label}: {enabled}, start={start}{unit}, middle={middle_value}, end={end}{unit}"

        def _gradient_axis_label(self, key: str) -> str:
            label = getattr(self.app, "_gradient_axis_labels", {}).get(key)
            return label.text() if hasattr(label, "text") else key.upper()

        def _gradient_helical_lines(self) -> list[str]:
            if not self._input_checked("g_helical_en"):
                return ["Helical modulation: off"]
            lines = [f"Helical modulation: on, turns={self._gradient_input_text('g_helical_turns', '1.0')}"]
            if self._input_checked("g_helical_soft"):
                lines.append(f"Helical softness: {self._gradient_input_text('g_helical_softness', '1.1')}")
            return lines

        def _gradient_input_text(self, key: str, default: str) -> str:
            widget = self.app.inputs.get(key)
            return widget.text() if hasattr(widget, "text") else default

        def _input_checked(self, key: str) -> bool:
            widget = self.app.inputs.get(key)
            return bool(widget.isChecked()) if hasattr(widget, "isChecked") else False

        def _hybrid_equation_text(self):
            return self._sequential_equation_text("Hybrid")

        def _bind_hybrid_equation(self, box):
            self._set_equation_text(box, self._hybrid_equation_text())

        def _subtitle_for_mode(self, mode):
            family = self._family_for_mode(mode)
            if family == "lattice":
                lattice_subtitles = {
                    "EN": {
                        "Normal": f"Single {TRUSS_LATTICE_LABEL.lower()} architecture with shared density and size control.",
                        "Gradient": f"Directional density transitions for {TRUSS_LATTICE_LABEL.lower()} architectures.",
                        "Hybrid": f"Blend multiple {TRUSS_LATTICE_LABEL.lower()} architectures across the sample volume.",
                        "Architecture Regions": "Divide a generated Normal sample and assign an architecture to each region.",
                        "Advanced": "Build one sample with optional Gradient and Hybrid regions.",
                        "Anisotropic": "Independent strut-cell scaling along X, Y and Z axes.",
                        "Graded": "Vary strut cell size from start to end across the model.",
                        "Shift": "Apply phase shifting to a strut-based lattice along a selected axis.",
                        "Hierarchic": f"Combine primary and secondary {TRUSS_LATTICE_LABEL.lower()} scales in one model.",
                    },
                    "TR": {
                        "Normal": "Tek bir cubuk-tabanli lattice mimarisini ortak yogunluk ve hucre boyutu ile uretir.",
                        "Gradient": "Cubuk-tabanli lattice yapilar icin yonlu yogunluk gecisleri sunar.",
                        "Hybrid": "Numune hacmi boyunca birden fazla lattice mimarisini harmanlar.",
                        "Architecture Regions": "Uretilmis Normal numuneyi bolgelere ayirip her bolgeye mimari atar.",
                        "Advanced": "Tek numunede istege bagli Gradient ve Hybrid bolgeleri olusturur.",
                        "Anisotropic": "Lattice hucrelerini X, Y ve Z eksenlerinde bagimsiz olceklendirir.",
                        "Graded": "Lattice hucre boyutunu model boyunca baslangictan sona degistirir.",
                        "Shift": "Secilen eksende cubuk-tabanli lattice icin faz kaydirma uygular.",
                        "Hierarchic": "Birincil ve ikincil lattice olceklerini ayni modelde birlestirir.",
                    },
                }
                return lattice_subtitles.get(self.app.current_language, {}).get(mode, mode)
            return MODE_SUBTITLES.get(self.app.current_language, {}).get(
                mode,
                "Dedicated tools for this architecture family will appear here."
            )

        def _make_action_button(self, text, color):
            return make_action_button(text, color)
