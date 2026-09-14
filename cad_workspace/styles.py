"""Central stylesheet for the isolated CAD prototype."""

CAD_WORKSPACE_STYLESHEET = """
        QMainWindow, QWidget { background: #F3F4F6; color: #1F2937; font-size: 11px; }
        QMenuBar { background: #F8F9FA; border-bottom: 1px solid #B8BEC7; }
        QTabWidget#CommandRibbon::pane { border: 1px solid #B8BEC7; background: #F8F9FA; }
        QTabBar::tab { min-width: 88px; height: 24px; padding: 0 8px; }
        QTabBar::tab:selected { background: #FFFFFF; border: 1px solid #9BA3AF; }
        QToolButton#RibbonCommand { min-width: 82px; height: 52px; margin: 3px; }
        QTreeWidget { background: #FFFFFF; border: 1px solid #B8BEC7; }
        QTreeWidget::item { height: 24px; }
        QTreeWidget::item:selected { background: #DCEBFA; color: #172033; }
        QLabel#PaneTitle { font-weight: 600; padding: 5px 2px; }
        QPushButton { min-height: 25px; padding: 0 10px; }
        QStatusBar { background: #F8F9FA; border-top: 1px solid #B8BEC7; }
    """


def cad_workspace_stylesheet() -> str:
    """Return the compact Windows-like prototype stylesheet."""
    return CAD_WORKSPACE_STYLESHEET
