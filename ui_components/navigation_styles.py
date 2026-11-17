"""Central classic-Windows stylesheet for mode navigation tabs."""

from constants import C_BG_MAIN, C_BG_PANEL, C_TEXT_BLUE

# Preserve the original navigation palette independently of the form theme.
C_BORDER = "#D1D9E2"
C_BTN_BLUE = "#245A92"
from .navigation_constants import (
    MAIN_MODE_TAB_BACKGROUND,
    MAIN_MODE_TAB_BORDER_WIDTH,
    MAIN_MODE_TAB_CONTENT_WIDTH,
    MAIN_MODE_TAB_HORIZONTAL_PADDING,
    MAIN_MODE_TAB_HOVER_BACKGROUND,
    MAIN_MODE_TAB_RADIUS,
    SUB_MODE_TAB_CONTENT_WIDTH,
)


def main_tab_action_style(alert: bool = False) -> str:
    """Return the main-tab appearance for adjacent toolbar actions."""
    background = "#F2C94C" if alert else MAIN_MODE_TAB_BACKGROUND
    text = "#231A05" if alert else C_TEXT_BLUE
    border = "#8A6A00" if alert else C_BTN_BLUE
    return (
        f"QPushButton {{ background: {background}; color: {text}; border: {MAIN_MODE_TAB_BORDER_WIDTH}px solid {border}; "
        f"border-radius: {MAIN_MODE_TAB_RADIUS}px; font-weight: 600; padding: 1px {MAIN_MODE_TAB_HORIZONTAL_PADDING}px; }}"
        f"QPushButton:hover {{ background: {MAIN_MODE_TAB_HOVER_BACKGROUND}; border-color: {C_BTN_BLUE}; }}"
        f"QPushButton:pressed {{ background: {C_BTN_BLUE}; color: {C_BG_PANEL}; }}"
        "QPushButton:disabled { background: #F3F4F6; color: #929CAA; border-color: #D8DEE6; }"
    )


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
            background: #EEEEEE; color: #202020; border: 1px solid {C_BORDER};
            border-radius: 0px; font-weight: 400;
            min-height: 22px; padding: 1px 10px; margin-right: 1px;
            width: {SUB_MODE_TAB_CONTENT_WIDTH}px;
            min-width: {SUB_MODE_TAB_CONTENT_WIDTH}px;
            max-width: {SUB_MODE_TAB_CONTENT_WIDTH}px;
        }}
        QTabBar#SubModeTabs::tab:selected {{
            background: #CCE4F7; border-color: {C_BTN_BLUE};
        }}
        QTabBar#SubModeTabs::tab:hover:!selected {{ background: #E4F1FB; }}
    """
