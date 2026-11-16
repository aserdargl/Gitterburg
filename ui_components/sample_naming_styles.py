"""Component-local presentation for the sample naming editor."""

from constants import C_BG_MAIN, C_BG_PANEL, C_BG_SOFT, C_BORDER, C_BTN_BLUE


def naming_stylesheet():
    return f"""
    QDialog#SampleNamingDialog {{ background: {C_BG_MAIN}; }}
    QWidget#NamingBody {{ background: {C_BG_MAIN}; }}
    QDialog#SampleNamingDialog QLabel {{ background: transparent; border: none; }}
    QLabel#NamingTitle {{ font-size: 14px; font-weight: 700; color: {C_BTN_BLUE}; }}
    QLabel#NamingSection {{ font-size: 13px; font-weight: 700; color: {C_BTN_BLUE}; }}
    QLabel#NamingHint {{ color: #687789; font-size: 12px; }}
    QListWidget {{ background: {C_BG_PANEL}; border: 1px solid {C_BORDER}; border-radius: 3px; padding: 2px; outline: none; }}
    QListWidget#NamingAvailable::item {{ padding: 2px; border-bottom: 1px solid {C_BG_SOFT}; color: #243449; }}
    QListWidget#NamingAvailable::item:selected {{ background: {C_BG_SOFT}; color: {C_BTN_BLUE}; border-radius: 4px; }}
    QTableWidget#NamingAvailable {{ background: {C_BG_PANEL}; alternate-background-color: {C_BG_SOFT}; border: 1px solid {C_BORDER}; border-radius: 3px; color: #243449; selection-background-color: #E3EDF7; selection-color: {C_BTN_BLUE}; outline: none; }}
    QTableView#SampleMatrix {{ background: {C_BG_PANEL}; alternate-background-color: {C_BG_SOFT}; border: 1px solid {C_BORDER}; color: #243449; gridline-color: {C_BORDER}; selection-background-color: #E3EDF7; selection-color: {C_BTN_BLUE}; }}
    QTableWidget#NamingAvailable::item {{ border: none; border-right: 1px solid {C_BORDER}; padding: 2px; }}
    QHeaderView::section {{ background: {C_BG_SOFT}; color: {C_BTN_BLUE}; border: none; border-right: 1px solid {C_BORDER}; border-bottom: 1px solid {C_BORDER}; padding: 2px; font-weight: 600; }}
    QHeaderView::section:last {{ border-right: none; }}
    QLineEdit {{ background: {C_BG_PANEL}; border: 1px solid {C_BORDER}; border-radius: 3px; padding: 2px; color: #243449; }}
    QDoubleSpinBox, QSpinBox {{ background: {C_BG_PANEL}; border: 1px solid {C_BORDER}; padding: 2px; }}
    QTabWidget::pane {{ border: 1px solid {C_BORDER}; background: {C_BG_PANEL}; }}
    QTabBar::tab {{ background: {C_BG_SOFT}; border: 1px solid {C_BORDER}; border-bottom: 3px solid {C_BORDER}; padding: 3px 8px; font-weight: 600; color: {C_BTN_BLUE}; border-top-left-radius: 6px; border-top-right-radius: 6px; margin-right: 4px; }}
    QTabBar::tab:selected {{ background: {C_BG_PANEL}; border-bottom: 3px solid {C_BTN_BLUE}; }}
    QTabBar::tab:hover {{ background: {C_BG_MAIN}; }}
    QSplitter::handle:vertical {{ background: {C_BG_SOFT}; border-top: 1px solid {C_BORDER}; border-bottom: 1px solid {C_BORDER}; margin: 2px 0; }}
    QSplitter::handle:vertical:hover {{ background: {C_BTN_BLUE}; }}
    QLineEdit:focus {{ border-color: {C_BTN_BLUE}; }}
    QLineEdit#NamingPreview {{ background: {C_BG_SOFT}; font-size: 12px; font-weight: 600; color: {C_BTN_BLUE}; padding: 2px; }}
    QPushButton {{ background: {C_BG_PANEL}; border: 1px solid {C_BORDER}; border-radius: 3px; padding: 2px; color: #243449; }}
    QPushButton:hover {{ border-color: {C_BTN_BLUE}; }}
    QPushButton#NamingPrimary {{ background: {C_BTN_BLUE}; color: {C_BG_PANEL}; border-color: {C_BTN_BLUE}; }}
    QPushButton:disabled {{ color: #97A1AE; }}
    """


def compact_naming_widgets(widget):
    """Keep the naming workbench dense without changing the main application."""
    from PySide6.QtWidgets import QLayout, QPushButton, QTableView, QLineEdit, QComboBox, QAbstractSpinBox, QSplitter, QSizePolicy

    for layout in widget.findChildren(QLayout):
        margins = layout.contentsMargins()
        layout.setContentsMargins(*(min(2, value) for value in (margins.left(), margins.top(), margins.right(), margins.bottom())))
        layout.setSpacing(2)
    buttons = widget.findChildren(QPushButton)
    for button in buttons:
        button.ensurePolished()
    batch_actions = [button for button in buttons if button.property("sampleBatchAction")]
    action_width = max((max(button.sizeHint().width(),
                            button.fontMetrics().horizontalAdvance(button.text()) + 24)
                        for button in batch_actions), default=0)
    action_height = max((max(24, button.sizeHint().height()) for button in batch_actions), default=24)
    for button in buttons:
        if button.property("sampleBatchAction"):
            button.setFixedSize(action_width, action_height)
        else:
            button.setFixedHeight(24)
            button.setFixedWidth(button.fontMetrics().horizontalAdvance(button.text()) + 12)
        button.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
    for table in widget.findChildren(QTableView):
        table.verticalHeader().setMinimumSectionSize(20)
        table.verticalHeader().setDefaultSectionSize(24)
        table.horizontalHeader().setFixedHeight(24)
    for kind in (QLineEdit, QComboBox, QAbstractSpinBox):
        for control in widget.findChildren(kind):
            if isinstance(control, QLineEdit) and isinstance(control.parentWidget(), (QAbstractSpinBox, QComboBox)):
                continue
            control.setFixedHeight(24)
    for splitter in widget.findChildren(QSplitter):
        splitter.setHandleWidth(8)
