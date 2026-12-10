from __future__ import annotations

from enum import Enum

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QAbstractButton, QGraphicsDropShadowEffect, QPushButton

from constants import (
    BUTTON_BORDER_RADIUS_PX,
    C_BG_PANEL,
    C_BTN_BEIGE,
    C_BTN_BLUE,
    C_BTN_GREEN,
    C_BTN_RED,
    MATERIAL_COLOR_BUTTON_BORDER,
    MATERIAL_COLOR_BUTTON_DARK_TEXT,
    MATERIAL_COLOR_BUTTON_FONT_WEIGHT,
    MATERIAL_COLOR_BUTTON_HOVER_BORDER,
    MATERIAL_COLOR_BUTTON_LIGHT_TEXT,
    MATERIAL_COLOR_BUTTON_PRESSED_BORDER,
    MATERIAL_COLOR_CONTRAST_THRESHOLD,
    MATERIAL_COLOR_LUMA_BLUE_WEIGHT,
    MATERIAL_COLOR_LUMA_DIVISOR,
    MATERIAL_COLOR_LUMA_GREEN_WEIGHT,
    MATERIAL_COLOR_LUMA_RED_WEIGHT,
    MODEL_COLOR,
    SANDWICH_BUTTON_ACTIVE_TEXT,
    SANDWICH_BUTTON_INACTIVE_TEXT,
)


BUTTON_FAMILY_PROPERTY = "_gitterburg_button_family"
DISPLAY_CONTROL_FONT_SIZE = "10pt"


def raised_button_stylesheet(style: str) -> str:
    """Keep role colors flat without gradients, bevels, or shadows."""
    return style


class ButtonFamily(str, Enum):
    """Button families used to keep repeated controls visually consistent."""

    PRIMARY_ACTION = "primary_action"
    SECONDARY_ACTION = "secondary_action"
    NEUTRAL_ACTION = "neutral_action"
    DANGER_ACTION = "danger_action"
    HEADER_ACTION = "header_action"
    VIEW_TOOL = "view_tool"
    DISPLAY_TOGGLE = "display_toggle"
    MERGE_METHOD = "merge_method"
    MERGE_GROUP = "merge_group"
    COORDINATE_OPTION = "coordinate_option"
    SETTINGS_ALERT = "settings_alert"
    SETTINGS_UPDATE = "settings_update"
    COMPACT_TOGGLE = "compact_toggle"
    LOCAL_ACTION = "local_action"
    TEXTURE_SELECTION = "texture_selection"
    AXIS = "axis"
    MULTIPLE_SAMPLE = "multiple_sample"
    MULTIPLE_TOOL = "multiple_tool"
    MULTIPLE_VARIANT = "multiple_variant"


ACTION_COLOR_TO_FAMILY = {
    C_BTN_GREEN: ButtonFamily.PRIMARY_ACTION,
    C_BTN_BLUE: ButtonFamily.SECONDARY_ACTION,
    C_BTN_BEIGE: ButtonFamily.NEUTRAL_ACTION,
    C_BTN_RED: ButtonFamily.DANGER_ACTION,
}


def set_button_family(button: QPushButton, family: ButtonFamily) -> None:
    """Store the semantic family on a button for later refreshes/tests."""
    button.setProperty(BUTTON_FAMILY_PROPERTY, family.value)


def family_for_action_color(color: str) -> ButtonFamily:
    """Resolve the semantic action family for a known action color."""
    return ACTION_COLOR_TO_FAMILY.get(color, ButtonFamily.SECONDARY_ACTION)


def action_button_style(color: str, font_px: int) -> str:
    """Return the shared action button style."""
    return _filled_button_style(color, "white", font_px, radius=7)


def tight_action_button_style(color: str, font_px: int) -> str:
    """Return an action button style without horizontal padding."""
    return action_button_style(color, font_px)


def header_button_style(color: str, font_px: int | str, font_weight: int) -> str:
    """Return the shared header command button style."""
    return raised_button_stylesheet(
        f"QPushButton {{ background: {color}; color: white; font-weight: {font_weight}; "
        f"font-size: {_font_size(font_px)}; border-radius: {_button_radius(BUTTON_BORDER_RADIUS_PX)}px; "
        f"border: 1px solid {color}; padding: 4px 10px; text-align: center; }}"
        "QPushButton:hover { background: #1C3657; border-color: #1C3657; }"
        "QPushButton:pressed { background: #173154; border-color: #173154; }"
    )


def merge_method_button_style(active: bool, font_px: int) -> str:
    """Return the shared merge method choice style."""
    if active:
        return _choice_style(C_BTN_BLUE, "white", "#1C3555", font_px, 7)
    return _choice_style("#FFFFFF", "#4A4030", "#D2C7AE", font_px, 7, "#F6F2E7")


def sandwich_toggle_button_style(active: bool, font_px: int) -> str:
    """Return the Sandwich toggle style with state-specific text contrast."""
    if active:
        return _choice_style(C_BTN_BLUE, SANDWICH_BUTTON_ACTIVE_TEXT, "#1C3555", font_px, 7)
    return _choice_style("#FFFFFF", SANDWICH_BUTTON_INACTIVE_TEXT, "#D2C7AE", font_px, 7, "#F6F2E7")


def merge_group_button_style(active: bool, font_px: int) -> str:
    """Return the shared merge group choice style."""
    if active:
        return _choice_style("rgba(78,53,106,0.92)", "white", "rgba(58,38,82,0.20)", font_px, 8)
    return _choice_style("rgba(255,255,255,0.86)", "#5D4A71", "rgba(104,84,128,0.20)", font_px, 8, "#F4EFFA")


def unavailable_merge_button_style(font_px: int) -> str:
    """Return the disabled-looking merge option style."""
    return _choice_style("#F3F0EA", "#9B9285", "#DDD4C7", font_px, 7)


def coordinate_button_style(active: bool, font_px: int) -> str:
    """Return the shared coordinate selector button style."""
    if active:
        return _choice_style(C_BTN_BLUE, "white", "#1C3555", font_px, 6)
    return _choice_style("#F0ECD8", "#3A3020", "#C0AE7A", font_px, 6, "#E3D7AF")


def coordinate_icon_button_style(*, checked_color: str | None = None) -> str:
    """Return the shared style for compact coordinate and mode toggles."""
    checked_background = checked_color or "#E8EEF5"
    checked_text = "white" if checked_color else "#0F172A"
    checked_border = checked_color or C_BTN_BLUE
    return (
        "QPushButton { background: #FFFFFF; color: #0F172A; border: 1px solid #B8C3D1; "
        f"border-radius: {_button_radius(6)}px; padding: 0px; }}"
        "QPushButton:hover { background: #F3F6FA; border-color: #6A7F99; }"
        f"QPushButton:checked {{ background: {checked_background}; color: {checked_text}; "
        f"border: 2px solid {checked_border}; padding: 0px; }}"
        "QPushButton:pressed { background: #DCE6F1; color: #0F172A; }"
        "QPushButton:disabled { background: #F1F3F5; color: #526174; border-color: #D5DAE0; }"
    )


def axis_button_style(
    active: bool = False,
    checked: bool | None = None,
    font_px: int | str = DISPLAY_CONTROL_FONT_SIZE,
    radius: int = 8,
    font_weight: int = 400,
    inactive_bg: str = "#FFFFFF",
    inactive_text: str = "#18212F",
    inactive_border: str = "#CBD5E1",
    active_bg: str = "#6C735B",
    active_text: str = "#F8FAF6",
    active_border: str = "#565D48",
) -> str:
    """Return shared axis-like toggle styles."""
    is_active = active if checked is None else checked
    font_size = _font_size(font_px)
    radius = _button_radius(radius)
    if is_active:
        return (
            f"QPushButton {{ background: {active_bg}; color: {active_text}; font-weight: 400; "
            f"border-radius: {radius}px; border: 1px solid {active_border}; padding: 4px 8px; "
            f"text-align: center; font-size: {font_size}; }}"
            "QPushButton:hover { border-color: #3978BE; }"
        )
    return (
        f"QPushButton {{ background: {inactive_bg}; color: {inactive_text}; font-weight: 400; "
        f"border-radius: {radius}px; border: 1px solid {inactive_border}; padding: 4px 8px; "
        f"text-align: center; font-size: {font_size}; }}"
        "QPushButton:hover { background: #F8FAFC; border-color: #94A3B8; }"
        "QPushButton:pressed { background: #EEF2F7; border-color: #64748B; }"
    )


def multiple_sample_button_style(active: bool, font_px: int = 10) -> str:
    """Return the Multiple sample selector style."""
    if active:
        return _choice_style(C_BTN_GREEN, "white", "#2F5E2B", font_px, 6)
    return _choice_style("#FFFFFF", "#122033", "#B8C7D9", font_px, 6, "#F8FAFC")


def multiple_tool_button_style(color: str = C_BTN_GREEN, font_px: int = 10) -> str:
    """Return the Multiple compact command button style."""
    text_color = "#352E18" if color == C_BTN_BEIGE else "white"
    return _filled_button_style(color, text_color, font_px, radius=6, border="rgba(0,0,0,0.10)")


def multiple_variant_button_style(active: bool, font_px: int = 10) -> str:
    """Return the Multiple embedded variant selector style."""
    if active:
        return _choice_style(C_BTN_BLUE, "white", "#1C3555", font_px, 5)
    return _choice_style("#FFFFFF", "#122033", "#B8C7D9", font_px, 5, "#F8FAFC")


def density_thickness_mode_button_style(is_density: bool, font_px: int = 11) -> str:
    """Return the shared density/thickness mode button style."""
    if is_density:
        return _choice_style(C_BTN_BLUE, "white", "#1C3555", font_px, 5)
    return _choice_style(C_BTN_GREEN, "white", "#21491A", font_px, 5)


def menu_popup_style(
    bg: str = "#FFFFFF",
    text: str = "#18212F",
    border: str = "#D5DFEA",
    selected: str = "#DEE4D6",
    selected_text: str = "#0F172A",
    hover: str = "#F1F4EE",
    item_height: int = 20,
) -> str:
    """Return shared popup menu style."""
    return (
        f"QMenu {{ background: {bg}; color: {text}; border: 1px solid {border}; "
        "border-radius: 4px; padding: 4px; }"
        f"QMenu::item {{ background: {bg}; color: {text}; min-height: {item_height}px; "
        "padding: 3px 24px 3px 6px; border-radius: 4px; }}"
        f"QMenu::item:selected {{ background: {selected}; color: {selected_text}; }}"
        f"QMenu::item:checked {{ background: {selected}; color: {selected_text}; }}"
        f"QMenu::item:disabled {{ background: {bg}; color: #8B98A9; }}"
        f"QMenu::separator {{ height: 1px; background: {selected}; margin: 4px 3px; }}"
        f"QMenu::item:hover {{ background: {hover}; }}"
    )


def view_tool_button_style(active: bool = False) -> str:
    """Return the shared viewport tool button style."""
    if active:
        return _toolbar_style("#F0EEE7", "#5A604C", "#D3CFBE")
    return _toolbar_style("#FFFFFF", "#18212F", "#CBD5E1")


def viewport_toolbar_button_style(
    *, primary: bool = False, checked_color: str | None = None, material_color: str | None = None,
) -> str:
    """Keep each View and Display button visibly framed in every state."""
    selector = 'QPushButton[viewportToolbarButton="true"]'
    background = "#285EA6" if primary else "#F1F5F9"
    foreground = "#FFFFFF" if primary else "#0F172A"
    pressed_background = "#1E4D8D" if primary else "#A9CCF6"
    if material_color is not None:
        background = pressed_background = _normalized_hex_color(material_color)
        foreground = _contrast_text_color(background)
    checked_background = checked_color or "#BFDBFE"
    checked_foreground = "#FFFFFF" if checked_color else foreground
    checked_pressed = "#1E4D8D" if checked_color else "#A9CCF6"
    return (
        f"{selector} {{ background: {background}; color: {foreground}; border: 1px solid #A6B8CA; "
        "border-radius: 4px; padding: 0px; text-align: center; font-size: 11px; font-weight: 400; }"
        f"{selector}:hover {{ border-color: #3978BE; }}"
        f"{selector}:checked {{ background: {checked_background}; color: {checked_foreground}; border-color: #285EA6; }}"
        f"{selector}:checked:hover {{ border-color: #1E4D8D; }}"
        f"{selector}:pressed {{ background: {pressed_background}; border-color: #285EA6; }}"
        f"{selector}:checked:pressed {{ background: {checked_pressed}; }}"
        f"{selector}:focus, {selector}:checked:focus {{ border-color: #172554; }}"
        f"{selector}:disabled, {selector}:checked:disabled {{ background: #E9EDF2; color: #64748B; border-color: #CBD5E1; }}"
    )


def display_toggle_button_style(active: bool = False, font_px: str = DISPLAY_CONTROL_FONT_SIZE, checked_color: str | None = None) -> str:
    """Return the shared display toggle button style."""
    checked_bg = checked_color or "#6C735B"
    checked_border = checked_color or "#565D48"
    if active:
        return _toggle_style(checked_bg, "#FFFFFF", checked_border, font_px, checked_bg, checked_border)
    return _toggle_style("#FFFFFF", "#18212F", "#CBD5E1", font_px, checked_bg, checked_border)


def display_control_group_style() -> str:
    """Return the shared group title font for right-side display controls."""
    return (
        "QGroupBox { "
        f"font-size: {DISPLAY_CONTROL_FONT_SIZE}; font-weight: 400; margin-top: 13px; padding-top: 0; "
        "}"
        "QGroupBox::title { "
        f"background: {C_BG_PANEL}; padding: 0px 4px; "
        "}"
    )


def material_color_button_style(color: str, font_px: int | str = DISPLAY_CONTROL_FONT_SIZE) -> str:
    """Return the shared material-color swatch button style."""
    background = _normalized_hex_color(color)
    text_color = _contrast_text_color(background)
    return (
        f"QPushButton {{ background: {background}; color: {text_color}; border: 1px solid {MATERIAL_COLOR_BUTTON_BORDER}; "
        f"border-radius: {_button_radius(8)}px; padding: 2px 8px; text-align: center; font-size: {_font_size(font_px)}; "
        f"font-weight: {MATERIAL_COLOR_BUTTON_FONT_WEIGHT}; }}"
        f"QPushButton:hover {{ border: 1px solid {MATERIAL_COLOR_BUTTON_HOVER_BORDER}; }}"
        f"QPushButton:pressed {{ border: 1px solid {MATERIAL_COLOR_BUTTON_PRESSED_BORDER}; padding: 0px; }}"
    )


def settings_alert_button_style() -> str:
    """Return the flashing settings header button style."""
    from .navigation_styles import main_tab_action_style

    return main_tab_action_style(alert=True)


def settings_update_button_style(flash: bool, update_available: bool) -> str:
    """Return the settings dialog update button style."""
    if update_available:
        return _filled_button_style(C_BTN_RED if flash else "#8F1F1F", "white", 13, radius=7, border="#5E0F0F")
    return _filled_button_style(C_BTN_BLUE, "white", 13, radius=7, border="rgba(255,255,255,0.24)")


def compact_toggle_button_style(active: bool, font_px: int = 10, danger: bool = False) -> str:
    """Return a compact on/off button style for dense panels."""
    if active:
        color = C_BTN_RED if danger else C_BTN_GREEN
        border = "#7F241C" if danger else "#2F5E2B"
        return _compact_panel_button_style(color, "white", border, font_px)
    return _compact_panel_button_style("#F7F4E8", "#1E2E4A", "#6F7F91", font_px)


def tpms_morphology_icon_button_style(active: bool) -> str:
    """Return the shared square TPMS morphology icon-button style."""
    if active:
        return _choice_style("#DEE8D2", "#1E2E4A", C_BTN_GREEN, 9, 5)
    return _choice_style("#FFFFFF", "#1E2E4A", "#9AA8B8", 9, 5, "#F3F6FA")


def tpms_phase_button_style() -> str:
    """Return the compact Solid phase-switch style."""
    return _compact_panel_button_style(C_BTN_BLUE, "white", "#1C3555", 9)


def local_action_button_style(
    color: str, text_color: str = "white", font_px: int = 10, *, checked_color: str | None = None
) -> str:
    """Return a compact local action button style."""
    checked_style = (
        f"QPushButton:checked {{ background: {checked_color}; color: white; border-color: {checked_color}; }}"
        if checked_color else ""
    )
    return (
        f"QPushButton {{ background: {color}; color: {text_color}; border: 1px solid {color}; "
        f"border-radius: {_button_radius(3)}px; padding: 2px 8px; text-align: center; font-weight: 400; font-size: {font_px}px; }}"
        "QPushButton:hover { border: 1px solid rgba(30,46,74,0.45); }"
        f"{checked_style}"
        "QPushButton:pressed { padding: 2px 8px; }"
        "QPushButton:disabled { background: #D8D2C2; color: #8A8272; border: 1px solid #C9C0AD; }"
    )


def texture_selection_button_style(active: bool, font_px: int, *, destructive: bool = False) -> str:
    """Use the compact Datenburg command face for Texture actions and choices."""
    selector = 'QAbstractButton[textureCommand="true"]'
    background = "#285EA6" if active else "#F1F5F9"
    color = "#FFFFFF" if active else C_BTN_RED if destructive else "#0F172A"
    border = "#1E4D8D" if active else C_BTN_RED if destructive else "#A6B8CA"
    pressed = "#1E4D8D" if active else "#D7E6F6"
    return (
        f"{selector} {{ background: {background}; color: {color}; border: 1px solid {border}; "
        f"border-radius: 4px; text-align: center; padding: 0px; font-size: {font_px}px; "
        "font-weight: 400; }"
        f"{selector}:hover {{ border-color: #3978BE; }}"
        f"{selector}:pressed {{ background: {pressed}; border-color: #3978BE; }}"
        f"{selector}:focus {{ border: 2px solid #3978BE; }}"
        f"{selector}:disabled {{ background: #E9EDF2; color: #526174; border: 1px solid #CBD5E1; }}"
    )


def configure_texture_command(button: QAbstractButton, font_px: int, *, destructive: bool = False) -> None:
    """Keep the Texture command appearance and geometry through global style refreshes."""
    button.setProperty("textureCommand", True)
    button.setProperty("_gitterburg_keep_button_size", True)
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    button.setStyleSheet(texture_selection_button_style(False, font_px, destructive=destructive))
    CompactCommandShadow(button)


class CompactCommandShadow(QGraphicsDropShadowEffect):
    """Keep command elevation subtle and remove it for pressed/disabled buttons."""

    def __init__(self, button: QAbstractButton) -> None:
        super().__init__(button)
        self.setBlurRadius(2)
        self.setOffset(0, 1)
        self.setColor(QColor(15, 23, 42, 28))
        button.setGraphicsEffect(self)
        button.installEventFilter(self)
        button.pressed.connect(lambda: self.setEnabled(False))
        button.released.connect(lambda: self.setEnabled(button.isEnabled()))
        self.setEnabled(button.isEnabled())

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if event.type() == QEvent.Type.EnabledChange:
            self.setEnabled(watched.isEnabled() and not watched.isDown())
        return super().eventFilter(watched, event)


def neutral_compact_button_style(font_pt: int = 9, radius: int = 5) -> str:
    """Return a neutral compact command button style."""
    return (
        f"QPushButton {{ border-radius: {_button_radius(radius)}px; font-size: {font_pt}pt; "
        "padding: 2px 8px; text-align: center; }}"
    )


def beige_command_button_style(font_px: int = 11) -> str:
    """Return a beige command button style."""
    return _filled_button_style(C_BTN_BEIGE, "#352E18", font_px, radius=6, border="rgba(0,0,0,0.1)")


def _filled_button_style(bg: str, fg: str, font_px: int, radius: int, padding: str = "0px", border: str | None = None) -> str:
    border_color = border or QColor(bg).darker(135).name()
    radius = _button_radius(radius)
    button_padding = padding if padding is not None else "4px 10px"
    return raised_button_stylesheet(
        f"QPushButton {{ background: {bg}; color: {fg}; font-weight: 400; font-size: {font_px}px; "
        f"border-radius: {radius}px; border: 1px solid {border_color}; padding: {button_padding}; text-align: center; }}"
        f"QPushButton:hover {{ background: {QColor(bg).lighter(110).name()}; border-color: #3978BE; }}"
        f"QPushButton:pressed {{ background: {bg}; padding: {button_padding}; }}"
        "QPushButton:disabled { background: #E9EDF2; color: #526174; border-color: #CBD5E1; }"
    )


def _choice_style(bg: str, fg: str, border: str, font_px: int, radius: int, hover_bg: str | None = None) -> str:
    hover = f"QPushButton:hover {{ background: {hover_bg}; border: 1px solid {border}; }}" if hover_bg else ""
    radius = _button_radius(radius)
    return raised_button_stylesheet(
        f"QPushButton {{ background: {bg}; color: {fg}; font-weight: 400; border-radius: {radius}px; "
        f"border: 1px solid {border}; padding: 0px; text-align: center; font-size: {font_px}px; }}"
        f"{hover}"
    )


def _compact_panel_button_style(bg: str, fg: str, border: str, font_px: int) -> str:
    return raised_button_stylesheet(
        f"QPushButton {{ background: {bg}; color: {fg}; border: 1px solid {border}; "
        f"border-radius: {_button_radius(5)}px; padding: 0px; text-align: center; "
        f"font-size: {font_px}px; font-weight: 400; }}"
        "QPushButton:hover { border: 1px solid #34465A; }"
        "QPushButton:pressed { padding: 0px; }"
    )


def _toolbar_style(bg: str, fg: str, border: str) -> str:
    return raised_button_stylesheet(
        f"QPushButton {{ background: {bg}; color: {fg}; font-weight: 400; "
        f"border-radius: {_button_radius(8)}px; border: 1px solid {border}; "
        f"font-size: {DISPLAY_CONTROL_FONT_SIZE}; padding: 0px; text-align: center; }}"
        "QPushButton:hover { background: #F8FAFC; border: 1px solid #94A3B8; }"
        "QPushButton:checked { background: #6C735B; color: #FFFFFF; border: 1px solid #565D48; }"
        "QPushButton:pressed { background: #5C634D; color: #FFFFFF; border: 1px solid #4D5440; }"
    )


def _toggle_style(bg: str, fg: str, border: str, font_px: str, checked_bg: str, checked_border: str) -> str:
    return raised_button_stylesheet(
        f"QPushButton {{ background: {bg}; color: {fg}; font-weight: 400; "
        f"border: 1px solid {border}; font-size: {font_px}; border-radius: {_button_radius(8)}px; "
        "padding: 0px; text-align: center; }"
        "QPushButton:hover { background: #F8FAFC; border: 1px solid #94A3B8; }"
        f"QPushButton:checked {{ background: {checked_bg}; color: #FFFFFF; border: 1px solid {checked_border}; }}"
        "QPushButton:pressed { background: #EEF2F7; color: #18212F; border: 1px solid #64748B; padding: 0px; }"
    )


def _button_radius(value: int) -> int:
    """Clamp button corner radius to the project-style default."""
    if value < 0:
        return 0
    return min(value, BUTTON_BORDER_RADIUS_PX)


def _font_size(value: int | str) -> str:
    if isinstance(value, int):
        return f"{value}px"
    return str(value)


def _normalized_hex_color(color: str) -> str:
    raw = str(color or "").strip().lstrip("#")
    if len(raw) == 3:
        raw = "".join(ch * 2 for ch in raw)
    if len(raw) == 6 and all(ch in "0123456789abcdefABCDEF" for ch in raw):
        return f"#{raw.upper()}"
    return MODEL_COLOR


def _contrast_text_color(background: str) -> str:
    raw = background.lstrip("#")
    red, green, blue = (int(raw[index:index + 2], 16) for index in (0, 2, 4))
    luma = (
        red * MATERIAL_COLOR_LUMA_RED_WEIGHT
        + green * MATERIAL_COLOR_LUMA_GREEN_WEIGHT
        + blue * MATERIAL_COLOR_LUMA_BLUE_WEIGHT
    ) / MATERIAL_COLOR_LUMA_DIVISOR
    return MATERIAL_COLOR_BUTTON_DARK_TEXT if luma > MATERIAL_COLOR_CONTRAST_THRESHOLD else MATERIAL_COLOR_BUTTON_LIGHT_TEXT
