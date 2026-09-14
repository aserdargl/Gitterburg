"""Central classic-Windows stylesheet for mode navigation tabs."""

from constants import C_BG_MAIN, C_BG_PANEL, C_BORDER, C_BTN_BLUE, C_TEXT_BLUE
from .navigation_constants import (
    MAIN_MODE_TAB_BACKGROUND,
    MAIN_MODE_TAB_CONTENT_WIDTH,
    MAIN_MODE_TAB_HORIZONTAL_PADDING,
    MAIN_MODE_TAB_HOVER_BACKGROUND,
)


def mode_navigation_stylesheet() -> str:
    """Return the shared stylesheet for both native tab rows."""
    return f"""
        QFrame#ModeNavigationFrame {{ background: {C_BG_MAIN}; border: 0px; }}
        QTabBar#MainModeTabs, QTabBar#SubModeTabs {{ background: {C_BG_MAIN}; }}
        QTabBar#MainModeTabs::tab {{
            background: {MAIN_MODE_TAB_BACKGROUND}; color: {C_TEXT_BLUE};
            border: 2px solid {C_BTN_BLUE}; border-radius: 4px; font-weight: 600;
            height: 29px; padding: 1px {MAIN_MODE_TAB_HORIZONTAL_PADDING}px; margin-right: 1px;
            width: {MAIN_MODE_TAB_CONTENT_WIDTH}px;
        }}
        QTabBar#MainModeTabs::tab:selected {{
            background: {C_BTN_BLUE}; color: {C_BG_PANEL};
        }}
        QTabBar#MainModeTabs::tab:hover:!selected {{ background: {MAIN_MODE_TAB_HOVER_BACKGROUND}; }}
        QTabBar#SubModeTabs::tab {{
            background: #EEEEEE; color: #202020; border: 1px solid {C_BORDER};
            min-height: 22px; padding: 1px 10px; margin-right: 1px;
        }}
        QTabBar#SubModeTabs::tab:selected {{
            background: #CCE4F7; border-color: {C_BTN_BLUE};
        }}
        QTabBar#SubModeTabs::tab:hover:!selected {{ background: #E4F1FB; }}
    """
