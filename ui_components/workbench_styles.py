"""Central styling for the compact engineering workbench."""

from constants import C_BG_PANEL, C_BORDER, C_BTN_GREEN, C_BTN_BLUE, C_BTN_RED
from .command_bar_constants import COMMAND_FONT_PX, COMMAND_FONT_FAMILY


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
        "QPushButton::menu-indicator { subcontrol-position: right center; right: 4px; }"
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
