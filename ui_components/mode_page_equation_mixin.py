from PySide6.QtWidgets import (
    QGroupBox, QSizePolicy, QVBoxLayout,
)

from constants import (
    EQUATION_TEXT_MAX_HEIGHT,
    EQUATION_TEXT_MIN_HEIGHT,
    EQUATION_TEXT_USER_MAX_HEIGHT,
    EQUATION_TEXT_VERTICAL_PADDING,
)
from core.libraries import get_lattice_equation
from localization import MODE_SUBTITLES
from services.custom_equation_catalog import get_custom_equation
from services.equation_box_height_state import load_equation_box_height, save_equation_box_height
from services.model_service_constants import CORE_LAYERS_MODE
from services.transformation_equation_notes import mode_equation_note
from .custom_widgets import (
    _ResizableDragScrollPlainTextEdit,
)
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
            group = QGroupBox(title)
            group.setLayout(QVBoxLayout())
            group.layout().setContentsMargins(8, 11, 8, 8)
            group.layout().setSpacing(5)
            return group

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
            box.setPlainText(text)

        def _mode_equation_text(self, mode):
            if mode == "Hybrid" or self._is_fusion_mode(mode) or mode == CORE_LAYERS_MODE:
                return self._sequential_equation_text(mode)
            family = self._family_for_mode(mode)
            if mode == "Hierarchic":
                primary = self.app.inputs[f"{mode}_type"].currentText()
                secondary_family = self._family_key_from_text(self.app.inputs["hi_family2"].currentText())
                secondary = self.app.inputs["hi_type2"].currentText()
                return (
                    f"Primary Lattice\n{primary}:\n{self._display_equation(primary, family)}\n\n"
                    f"Secondary Lattice ({self.app.inputs['hi_family2'].currentText()})\n{secondary}:\n{self._display_equation(secondary, secondary_family)}"
                )
            lattice = self.app.inputs[f"{mode}_type"].currentText()
            text = f"{lattice}\n{self._display_equation(lattice, family)}"
            operation_note = mode_equation_note(mode)
            if operation_note:
                text = f"{text}\n\n{operation_note}"
            return self._append_twist_note(text, mode)

        def _display_equation(self, name: str, family: str) -> str:
            if family == "auxetic":
                return get_lattice_equation(name, family)
            custom = get_custom_equation(family, name)
            return custom.equation if custom is not None else get_lattice_equation(name, family)

        def _bind_mode_equation(self, mode, box):
            if mode == "Hybrid" or self._is_fusion_mode(mode) or mode == CORE_LAYERS_MODE:
                self._set_equation_text(box, self._sequential_equation_text(mode))
                return

            def _update():
                self._set_equation_text(box, self._mode_equation_text(mode))

            self.app.inputs[f"{mode}_type"].currentTextChanged.connect(lambda _text: _update())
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

        def _hybrid_equation_text(self):
            return self._sequential_equation_text("Hybrid")

        def _bind_hybrid_equation(self, box):
            self._set_equation_text(box, self._hybrid_equation_text())

        def _subtitle_for_mode(self, mode):
            family = self._family_for_mode(mode)
            if family == "lattice":
                lattice_subtitles = {
                    "EN": {
                        "Normal": "Single strut-based lattice architecture with shared density and size control.",
                        "Gradient": "Directional density transitions for strut-based lattice architectures.",
                        "Hybrid": "Blend multiple lattice architectures across the sample volume.",
                        "Anisotropic": "Independent strut-cell scaling along X, Y and Z axes.",
                        "Graded": "Vary strut cell size from start to end across the model.",
                        "Shift": "Apply phase shifting to a strut-based lattice along a selected axis.",
                        "Hierarchic": "Combine primary and secondary lattice scales in one model.",
                    },
                    "TR": {
                        "Normal": "Tek bir cubuk-tabanli lattice mimarisini ortak yogunluk ve hucre boyutu ile uretir.",
                        "Gradient": "Cubuk-tabanli lattice yapilar icin yonlu yogunluk gecisleri sunar.",
                        "Hybrid": "Numune hacmi boyunca birden fazla lattice mimarisini harmanlar.",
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
