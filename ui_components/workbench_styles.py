"""Central styling for the compact engineering workbench."""

from constants import C_BG_PANEL, C_BORDER, C_BTN_GREEN, C_BTN_BLUE, C_BTN_RED
from resources import image_asset_path
from .command_bar_constants import (
    COMMAND_FONT_PX, COMMAND_FONT_FAMILY, COMMAND_MENU_ICON, COMMAND_MENU_ICON_SIZE,
    COMMAND_MENU_ICON_RIGHT, COMMAND_MENU_TEXT_PADDING, COMMAND_MENU_PROPERTY,
)


def command_button_style(role: str) -> str:
    """Return the shared bottom command style for its semantic role."""
    background = {"primary": C_BTN_GREEN, "preview": C_BTN_BLUE}.get(role, C_BG_PANEL)
    color = "#FFFFFF" if role in ("primary", "preview") else C_BTN_RED if role == "destructive" else "#18212F"
    return (
        f"QPushButton {{ background: {background}; color: {color}; border: 1px solid {C_BORDER}; "
        f"border-radius: 4px; padding: 0px 5px; font-size: {COMMAND_FONT_PX}px; font-family: {COMMAND_FONT_FAMILY}; }}"
        "QPushButton:hover { border-color: #7C9CB8; }"
        "QPushButton:pressed { border-color: #3B82F6; }"
        "QPushButton:checked { background: #DFECF8; color: #194E7B; border-color: #83ACD1; }"
        "QPushButton:disabled { background: #F3F4F6; color: #929CAA; border-color: #D8DEE6; }"
        f"QPushButton#workspaceObjectsPlusButton {{ background: #DFECF8; border-color: {C_BTN_BLUE}; }}"
        "QPushButton#workspaceObjectsPlusButton:hover { background: #CCE4F7; }"
        "QPushButton#workspaceObjectsPlusButton:pressed { background: #C8E0F2; }"
        "QPushButton#workspaceObjectsPlusButton:disabled { background: #F3F4F6; border-color: #D8DEE6; }"
        f'QPushButton[headerOutput="true"] {{ background: #DFECF8; border-color: {C_BTN_BLUE}; }}'
        'QPushButton[headerOutput="true"]:hover { background: #CCE4F7; }'
        'QPushButton[headerOutput="true"]:pressed { background: #C8E0F2; }'
        'QPushButton[headerOutput="true"]:disabled { background: #F3F4F6; border-color: #D8DEE6; }'
        + command_menu_indicator_style()
        + (command_switch_style() if role == "switch" else "")
    )


def command_switch_style() -> str:
    """Show an on/off command as red while off and green while on."""
    return (
        f"QPushButton {{ background: {C_BTN_RED}; color: #FFFFFF; }}"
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
        "QPushButton#outputIconButton { padding: 0px 5px; }"
        "QPushButton#outputIconButton::menu-indicator { image: none; width: 0px; }"
    )


def workbench_stylesheet() -> str:
    """Return the workbench-local classic Windows stylesheet."""
    return """
        QFrame#WorkbenchToolbar, QFrame#WorkbenchCommandBar,
        QFrame#WorkbenchPropertiesPanel {
            background: #F7F8FA;
            border: 1px solid #D5DBE3;
            border-radius: 3px;
        }
        QSplitter::handle:horizontal { background: transparent; }
        QSplitter::handle:horizontal:hover { background: #DDE8F2; }
        QLabel#WorkbenchPaneTitle {
            color: #202020;
            font-size: 12px;
            font-weight: 600;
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
            background: #CCE4F7;
            color: #111111;
        }
        QPushButton#WorkbenchCommand {
            min-height: 28px;
            border-radius: 2px;
            padding: 0px 9px;
        }
        QPushButton#FeatureTreeButton {
            background: #E7E7E7;
            color: #202020;
            border: 1px solid #9B9B9B;
            border-radius: 2px;
            font-weight: 600;
            padding: 0px 8px;
        }
        QPushButton#FeatureTreeButton:hover { background: #DCECF8; }
        QPushButton#FeatureTreeButton:pressed { background: #C8E0F2; }
        QPushButton#PrimaryWorkbenchAction {
            min-height: 30px;
            background: #1769B0;
            color: #FFFFFF;
            border: 1px solid #0E5797;
            border-radius: 2px;
            font-weight: 600;
            padding: 0px 12px;
        }
        QPushButton#PrimaryWorkbenchAction:hover { background: #0F5FAD; }
        QMenu { border: 1px solid #8E8E8E; padding: 2px; }
        QMenu::item { min-height: 24px; padding: 2px 22px; }
        QMenu::item:selected { background: #CCE4F7; color: #111111; }
    """
