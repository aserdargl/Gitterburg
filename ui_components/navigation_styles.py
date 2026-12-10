"""Central classic-Windows stylesheet for mode navigation tabs."""

from constants import C_BG_MAIN, C_BG_PANEL, C_TEXT_BLUE
from resources import image_asset_path

# Preserve the original navigation palette independently of the form theme.
C_BORDER = "#D1D9E2"
C_BTN_BLUE = "#245A92"
SUB_TAB_BACKGROUND = "#EEEEEE"
SUB_TAB_TEXT = "#202020"
SUB_TAB_SELECTED_BACKGROUND = "#CCE4F7"
SUB_TAB_HOVER_BACKGROUND = "#E4F1FB"
from .navigation_constants import (
    MAIN_MODE_TAB_BACKGROUND,
    MAIN_MODE_TAB_BORDER_WIDTH,
    MAIN_MODE_TAB_CONTENT_WIDTH,
    MAIN_MODE_TAB_HORIZONTAL_PADDING,
    MAIN_MODE_TAB_HEIGHT,
    MAIN_MODE_TAB_HOVER_BACKGROUND,
    MAIN_MODE_TAB_RADIUS,
    SUB_MODE_TAB_CONTENT_WIDTH,
)


def main_tab_action_style(alert: bool = False, *, selector: str = "QPushButton") -> str:
    """Return the main-tab appearance for adjacent toolbar actions."""
    background = "#F2C94C" if alert else MAIN_MODE_TAB_BACKGROUND
    text = "#231A05" if alert else C_TEXT_BLUE
    border = "#8A6A00" if alert else C_BTN_BLUE
    return (
        f"{selector} {{ background: {background}; color: {text}; border: {MAIN_MODE_TAB_BORDER_WIDTH}px solid {border}; "
        f"border-radius: {MAIN_MODE_TAB_RADIUS}px; font-weight: 600; padding: 1px {MAIN_MODE_TAB_HORIZONTAL_PADDING}px; }}"
        f"{selector}:hover {{ background: {MAIN_MODE_TAB_HOVER_BACKGROUND}; border-color: {C_BTN_BLUE}; }}"
        f"{selector}:pressed {{ background: {C_BTN_BLUE}; color: {C_BG_PANEL}; }}"
        f"{selector}:disabled {{ background: #F3F4F6; color: #929CAA; border-color: #D8DEE6; }}"
    )


def mode_selector_style(*, main: bool) -> str:
    """Give a workspace dropdown the appearance of its matching tab row."""
    selector = "QComboBox"
    if main:
        appearance = main_tab_action_style(selector=selector)
        appearance += f"{selector}:on {{ background: {MAIN_MODE_TAB_HOVER_BACKGROUND}; }}"
    else:
        appearance = f"""
            {selector} {{ background: {SUB_TAB_BACKGROUND}; color: {SUB_TAB_TEXT};
                border: 1px solid {C_BORDER}; border-radius: 0; font-weight: 400; }}
            {selector}:hover {{ background: {SUB_TAB_HOVER_BACKGROUND}; }}
            {selector}:on {{ background: {SUB_TAB_SELECTED_BACKGROUND}; border-color: {C_BTN_BLUE}; }}
            {selector}:disabled {{ color: #929CAA; }}
        """
    arrow = image_asset_path("dropdown_chevron.svg").as_posix()
    border_width = MAIN_MODE_TAB_BORDER_WIDTH if main else 1
    content_height = MAIN_MODE_TAB_HEIGHT - 2 * border_width
    return appearance + f"""
        {selector} {{ padding: 0 20px 0 8px; min-height: {content_height}px; max-height: {content_height}px; }}
        {selector}:focus {{ border-color: {C_BTN_BLUE}; }}
        {selector}::drop-down {{ subcontrol-origin: border; subcontrol-position: center right;
            width: 20px; border: none; background: transparent; }}
        {selector}::down-arrow {{ image: url("{arrow}"); width: 12px; height: 12px; }}
    """


def mode_navigation_stylesheet() -> str:
    """Return the shared stylesheet for both native tab rows."""
    return f"""
        QFrame#ModeNavigationFrame {{ background: {C_BG_MAIN}; border: 0px; }}
        QTabBar#MainModeTabs, QTabBar#SubModeTabs {{ background: {C_BG_MAIN}; }}
        QTabBar#MainModeTabs::tab {{
            background: {MAIN_MODE_TAB_BACKGROUND}; color: {C_TEXT_BLUE};
            border: {MAIN_MODE_TAB_BORDER_WIDTH}px solid {C_BTN_BLUE}; border-radius: {MAIN_MODE_TAB_RADIUS}px; font-weight: 600;
            height: 29px; padding: 1px {MAIN_MODE_TAB_HORIZONTAL_PADDING}px; margin-right: 1px;
            width: {MAIN_MODE_TAB_CONTENT_WIDTH}px;
        }}
        QTabBar#MainModeTabs::tab:selected {{
            background: {C_BTN_BLUE}; color: {C_BG_PANEL};
        }}
        QTabBar#MainModeTabs::tab:hover:!selected {{ background: {MAIN_MODE_TAB_HOVER_BACKGROUND}; }}
        QTabBar#SubModeTabs::tab {{
            background: {SUB_TAB_BACKGROUND}; color: {SUB_TAB_TEXT}; border: 1px solid {C_BORDER};
            border-radius: 0px; font-weight: 400;
            min-height: 22px; padding: 1px 10px; margin-right: 1px;
            width: {SUB_MODE_TAB_CONTENT_WIDTH}px;
            min-width: {SUB_MODE_TAB_CONTENT_WIDTH}px;
            max-width: {SUB_MODE_TAB_CONTENT_WIDTH}px;
        }}
        QTabBar#SubModeTabs::tab:selected {{
            background: {SUB_TAB_SELECTED_BACKGROUND}; border-color: {C_BTN_BLUE};
        }}
        QTabBar#SubModeTabs::tab:hover:!selected {{ background: {SUB_TAB_HOVER_BACKGROUND}; }}
    """
