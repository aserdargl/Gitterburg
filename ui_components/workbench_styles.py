"""Central styling for the compact engineering workbench."""

from constants import C_BG_PANEL, C_BORDER, C_BTN_GREEN, C_BTN_BLUE, C_BTN_RED
from .datenburg_theme import graphcalc_workbench_surface_stylesheet
from resources import image_asset_path
from .button_styles import raised_button_stylesheet
from .command_bar_constants import (
    COMMAND_FONT_PX, COMMAND_FONT_FAMILY, COMMAND_MENU_ICON, COMMAND_MENU_ICON_SIZE,
    COMMAND_MENU_ICON_RIGHT, COMMAND_MENU_TEXT_PADDING, COMMAND_MENU_PROPERTY,
)
from .section_header_constants import (
    COMPACT_CARD_BACKGROUND, COMPACT_CARD_BORDER, COMPACT_CARD_RADIUS,
    COMPACT_HEADER_BACKGROUND, COMPACT_HEADER_TEXT, HEADER_END_INSET,
)


def inspector_section_stylesheet() -> str:
    return f"""
        QFrame#GroupedSettingsPanel {{
            background: {COMPACT_CARD_BACKGROUND}; border: 1px solid {COMPACT_CARD_BORDER};
            border-radius: {COMPACT_CARD_RADIUS}px;
        }}
        QLabel#InspectorSectionCaption {{
            background: {COMPACT_HEADER_BACKGROUND}; color: {COMPACT_HEADER_TEXT};
            border: 1px solid {COMPACT_CARD_BORDER}; border-radius: {COMPACT_CARD_RADIUS}px;
            padding: 0 {HEADER_END_INSET - 1}px; font-weight: 400;
        }}
        QLabel#InspectorSectionDivider {{
            color: #475569; padding: 0 4px; font-weight: 400;
        }}
    """


def command_button_style(role: str) -> str:
    """Return the shared bottom command style for its semantic role."""
    background = {"primary": C_BTN_GREEN, "preview": C_BTN_BLUE,
                  "stop": C_BTN_RED, "destructive": "#FFFFFF", "neutral": "#F1F5F9"}.get(role, C_BG_PANEL)
    color = "#FFFFFF" if role in ("primary", "preview", "stop") else C_BTN_RED if role == "destructive" else "#18212F"
    border = C_BTN_RED if role == "destructive" else "#A6B8CA"
    return raised_button_stylesheet(
        f"QPushButton {{ background: {background}; color: {color}; border: 1px solid {border}; "
        f"border-radius: 4px; padding: 0px; font-size: {COMMAND_FONT_PX}px; font-family: {COMMAND_FONT_FAMILY}; }}"
        "QPushButton:hover { border-color: #3978BE; }"
        "QPushButton:focus { border-color: #285EA6; }"
        f"QPushButton:pressed {{ background: {background}; border-color: #3978BE; }}"
        "QPushButton:checked { background: #BFDBFE; color: #194E7B; border-color: #83ACD1; }"
        "QPushButton:disabled { background: #F3F4F6; color: #929CAA; border-color: #D8DEE6; }"
        f"QPushButton#workspaceObjectsPlusButton {{ background: #BFDBFE; border-color: {C_BTN_BLUE}; }}"
        "QPushButton#workspaceObjectsPlusButton:hover { background: #DCEEFF; }"
        "QPushButton#workspaceObjectsPlusButton:pressed { background: #C8E0F2; }"
        "QPushButton#workspaceObjectsPlusButton:disabled { background: #F3F4F6; border-color: #D8DEE6; }"
        f'QPushButton[headerOutput="true"] {{ background: #BFDBFE; border-color: {C_BTN_BLUE}; }}'
        'QPushButton[headerOutput="true"]:hover { background: #DCEEFF; }'
        'QPushButton[headerOutput="true"]:pressed { background: #C8E0F2; }'
        'QPushButton[headerOutput="true"]:disabled { background: #F3F4F6; border-color: #D8DEE6; }'
        + (command_switch_style() if role == "switch" else "")
        + (f"QPushButton:enabled {{ border-color: {C_BTN_RED}; color: {C_BTN_RED}; }}" if role == "destructive" else "")
    ) + command_menu_indicator_style()


def command_switch_style() -> str:
    """Keep inactive options neutral and reserve red for cancellation/removal."""
    return (
        "QPushButton { background: #F1F5F9; color: #0F172A; }"
        f"QPushButton:checked {{ background: {C_BTN_GREEN}; color: #FFFFFF; border-color: {C_BORDER}; }}"
        "QPushButton:disabled { background: #F3F4F6; color: #929CAA; border-color: #D8DEE6; }"
    )


def command_menu_indicator_style() -> str:
    """Reserve label space and draw a clear shared chevron for command menus."""
    icon = image_asset_path(COMMAND_MENU_ICON).as_posix()
    return (
        f'QPushButton[{COMMAND_MENU_PROPERTY}="true"] {{ padding-right: {COMMAND_MENU_TEXT_PADDING}px; }}'
        f'QPushButton::menu-indicator {{ image: url("{icon}"); '
        f"width: {COMMAND_MENU_ICON_SIZE}px; height: {COMMAND_MENU_ICON_SIZE}px; "
        f"subcontrol-position: right center; right: {COMMAND_MENU_ICON_RIGHT}px; }}"
        "QPushButton#outputIconButton { padding: 0px; }"
        "QPushButton#outputIconButton::menu-indicator { image: none; width: 0px; }"
    )


def workbench_stylesheet() -> str:
    """Return the workbench-local classic Windows stylesheet."""
    return """
        QFrame#WorkbenchToolbar, QFrame#WorkbenchCommandBar,
        QFrame#WorkbenchPropertiesPanel {
            background: #F8FAFC;
            border: 1px solid #D5DBE3;
            border-radius: 3px;
        }
        QSplitter::handle:horizontal { background: transparent; }
        QSplitter::handle:horizontal:hover { background: #DCEEFF; }
        QLabel#WorkbenchPaneTitle {
            color: #202020;
            font-size: 12px;
            font-weight: 400;
            padding: 2px 4px;
        }
        QTreeWidget#FeatureTree {
            background: #FFFFFF;
            border: 1px solid #AFAFAF;
            border-radius: 3px;
            outline: none;
            font-size: 12px;
        }
        QTreeWidget#FeatureTree::item { height: 25px; }
        QTreeWidget#FeatureTree::item:selected {
            background: #DCEEFF;
            color: #111111;
        }
        QPushButton#WorkbenchCommand {
            min-height: 28px;
            border-radius: 4px;
            padding: 0px;
        }
        QPushButton#FeatureTreeButton {
            background: #E7E7E7;
            color: #202020;
            border: 1px solid #9B9B9B;
            border-radius: 4px;
            font-weight: 400;
            padding: 0px 8px;
        }
        QPushButton#FeatureTreeButton:hover { background: #DCECF8; }
        QPushButton#FeatureTreeButton:pressed { background: #C8E0F2; }
        QPushButton#PrimaryWorkbenchAction {
            min-height: 30px;
            background: #1769B0;
            color: #FFFFFF;
            border: 1px solid #0E5797;
            border-radius: 4px;
            font-weight: 400;
            padding: 0px;
        }
        QPushButton#PrimaryWorkbenchAction:hover { background: #0F5FAD; }
        QMenu { border: 1px solid #8E8E8E; padding: 2px; }
        QMenu::item { min-height: 24px; padding: 2px 22px; }
        QMenu::item:selected { background: #DCEEFF; color: #111111; }
    """ + graphcalc_workbench_surface_stylesheet()


def workspace_objects_menu_stylesheet() -> str:
    """Match the GraphCalc Edit command popup."""
    return """
        QMenu#workspaceObjectsMenu {
            background: #F8FAFC;
            border: 1px solid #334155;
            border-radius: 8px;
            padding: 4px;
            font-family: "Segoe UI";
            font-size: 11px;
        }
        QMenu#workspaceObjectsMenu::item {
            color: #111827;
            border: 1px solid transparent;
            border-radius: 4px;
            min-height: 20px;
            padding: 3px 22px 3px 10px;
        }
        QMenu#workspaceObjectsMenu::item:selected {
            background: #E2E8F0;
            border-color: #CBD5E1;
            color: #0F172A;
        }
        QMenu#workspaceObjectsMenu::item:disabled { color: #94A3B8; }
        QMenu#workspaceObjectsMenu::indicator {
            width: 6px;
            height: 6px;
            margin: 0 3px 0 2px;
        }
        QMenu#workspaceObjectsMenu::indicator:checked {
            background: #2563EB;
            border: 1px solid #1D4ED8;
            border-radius: 3px;
        }
        QMenu#workspaceObjectsMenu::separator {
            height: 1px;
            background: #334155;
            margin: 4px 6px;
        }
    """
