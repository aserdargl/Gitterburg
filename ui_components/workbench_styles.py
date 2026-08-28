"""Central stylesheet for the classic Windows workbench shell."""


def workbench_stylesheet() -> str:
    """Return the workbench-local classic Windows stylesheet."""
    return """
        QFrame#WorkbenchToolbar, QFrame#FeatureTreePanel,
        QFrame#WorkbenchPropertiesPanel {
            background: #F3F3F3;
            border: 1px solid #B8B8B8;
            border-radius: 0px;
        }
        QLabel#WorkbenchPaneTitle {
            color: #202020;
            font-size: 12px;
            font-weight: 600;
            padding: 2px 4px;
        }
        QFrame#SolidPrimitiveToolbar {
            background: transparent;
            border: 0px;
            border-radius: 0px;
        }
        QGroupBox#WorkbenchCommandGroup {
            background: #F3F3F3;
            border: 1px solid #B8B8B8;
            border-radius: 0px;
            margin-top: 8px;
        }
        QGroupBox#WorkbenchCommandGroup::title {
            subcontrol-origin: margin;
            subcontrol-position: top left;
            background: #D9D9D9;
            color: #202020;
            font-size: 11px;
            font-weight: 600;
            left: 7px;
            padding: 0px 4px;
        }
        QFrame#WorkbenchGroupSeparator { color: #8E8E8E; }
        QToolButton#SolidPrimitiveCommand {
            background: #F7F7F7;
            border: 1px solid #AFAFAF;
            border-radius: 2px;
            padding: 4px;
        }
        QToolButton#SolidPrimitiveCommand:hover { background: #E4F1FB; border-color: #5B91BD; }
        QToolButton#SolidPrimitiveCommand:pressed { background: #CCE4F7; }
        QTreeWidget#FeatureTree {
            background: #FFFFFF;
            border: 1px solid #AFAFAF;
            border-radius: 0px;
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
