from source_behavior_fixtures import clean_widgets  # noqa: F401
import re

from styles import get_global_stylesheet
from ui_components.main_window_form_mixin import MainWindowFormMixin


def declarations(style, selector):
    block = re.search(re.escape(selector) + r"\s*\{([^}]+)\}", style)
    assert block, selector
    return dict(
        item.strip().split(":", 1) for item in block[1].split(";") if ":" in item
    )


def test_global_line_edit_padding_is_zero():
    # Form controls use the shared Datenburg form stylesheet; its line edits
    # keep a 3 px horizontal text inset and no vertical padding.
    from ui_components.datenburg_theme import datenburg_stylesheet

    style = MainWindowFormMixin()._global_line_edit_style()
    assert style.startswith(datenburg_stylesheet())
    values = declarations(style, "QLineEdit")
    assert values["padding"].strip() == "0px 3px"
    assert values["border-radius"].strip() == "4px"
    assert values["font-size"].strip() == "11px"


def test_app_stylesheet_line_edit_padding_is_zero():
    assert (
        declarations(get_global_stylesheet(), "QLineEdit")["padding"].strip() == "0px"
    )


@__import__("pytest").mark.usefixtures("clean_widgets")
def test_dropdown_right_padding_is_zero_in_shared_styles():
    assert (
        declarations(get_global_stylesheet(), "QComboBox")["padding"].strip()
        == "2px 0px 2px 6px"
    )
    # Widget-level form dropdowns use the shared Datenburg form stylesheet.
    assert (
        declarations(MainWindowFormMixin()._global_dropdown_style(), "QComboBox")[
            "padding"
        ].strip()
        == "0 2px"
    )
    # The sticky mesh unit is a borderless text selector; one rule covers
    # every state, so match it through its last selector.
    from ui_components.sticky_actions_bar_constants import STICKY_MESH_UNIT_TEXT_STYLE

    assert (
        declarations(STICKY_MESH_UNIT_TEXT_STYLE, "QComboBox:disabled")["padding"].strip()
        == "0px"
    )

    from types import SimpleNamespace
    from PySide6.QtWidgets import QComboBox
    from ui_components.mode_page_fields_mixin import ModePageFieldsMixin
    from ui_components.ui_edit_mixin import UiEditMixin

    fields = ModePageFieldsMixin()
    fields.app = SimpleNamespace(inputs={})
    combo = fields._mesh_unit_combo("Normal_mesh", "mm")
    assert (
        declarations(combo.styleSheet(), "QComboBox")["padding"].strip()
        == "0px 0px 0px 2px"
    )
    editor = UiEditMixin()
    editor._ui_edit_qss_selector = lambda widget: "QComboBox"
    style = editor._style_from_ui_layout_overrides(
        QComboBox(), {"padding_x": 6, "padding_y": 2}
    )
    assert declarations(style, "QComboBox")["padding-right"].strip() == "0px"
    assert declarations(style, "QComboBox")["padding-left"].strip() == "6px"
