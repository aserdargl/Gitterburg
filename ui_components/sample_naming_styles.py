"""Component-local presentation for the sample naming editor."""

from constants import C_BG_MAIN, C_BG_PANEL, C_BG_SOFT, C_BORDER, C_BTN_BLUE, C_BTN_GREEN


def doe_stylesheet():
    from resources import image_asset_path

    check = image_asset_path("doe_check.svg").as_posix()
    return f"""
    QWidget#DoePage, QDialog#DoeStudio, QDialog#DoeRunSettings, QDialog#DoeRename {{ background: #F5F5F3; }}
    QWidget#DoePage, QDialog#DoeRunSettings, QDialog#DoeRename {{
        color: #111827; font-family: "Segoe UI"; font-size: 12px; font-weight: normal;
    }}
    #DoePage QPushButton, #DoeRunSettings QPushButton, #DoeRename QPushButton {{
        background: #EFF3F7; border: 1px solid #A5BACF; border-radius: 4px;
        color: #111827; padding: 0 8px; font-weight: normal;
    }}
    #DoePage QPushButton:hover, #DoeRunSettings QPushButton:hover, #DoeRename QPushButton:hover {{
        background: #E7EFF8; border-color: #3978BE;
    }}
    #DoePage QPushButton#DoeAutoMesh:checked, QPushButton#DoePrimary {{
        background: #265AA1; color: white; border-color: #1E4D8D;
    }}
    #DoePage QPushButton:disabled, #DoeRename QPushButton:disabled {{
        background: #E9EDF2; color: #526174; border-color: {C_BORDER};
    }}
    #DoePage QPushButton#DoeGenerate:enabled {{
        background: {C_BTN_GREEN}; color: white; border-color: #166534;
    }}
    #DoePage QPushButton#DoeGenerate:hover:enabled {{ border-color: #14532D; }}
    #DoePage QPushButton#DoeSectionHeader {{
        text-align: left; padding-left: 12px; padding-right: 15px; background: #E5ECF4;
        border-color: #D5DBE2;
    }}
    #DoePage QPushButton#DoeParameterDropdown {{ padding: 0 5px; text-align: left; border: 0; background: transparent; }}
    #DoePage QPushButton#DoeParameterDropdown:hover {{ background: #E7EFF8; }}
    #DoePage QLabel#DoeSelectedValue {{
        background: transparent; border: 1px solid {C_BORDER}; border-radius: 3px; padding: 0 3px;
    }}
    #DoePage QLabel#DoeSelectedValue:focus {{ background: #DDE9F9; color: #111827; border-color: #3978BE; }}
    #DoePage QLabel#DoeSelectedValue:disabled {{ color: #526174; }}
    #DoePage QToolButton#DoeSectionArrow {{ background: transparent; border: 0; padding: 0; margin: 0; }}
    QFrame#DoeSection {{ background: white; border: 1px solid #D5DBE2; border-radius: 5px; }}
    QWidget#DoePaneHeading {{
        background: {C_BG_SOFT}; border: 1px solid {C_BORDER}; border-radius: 4px;
    }}
    QLabel#DoePaneTitle {{ color: #243449; font-size: 13px; font-weight: 600; }}
    QLabel#DoeMatrixCount {{ color: #526174; font-size: 12px; }}
    #DoePage QScrollArea, #DoePage QScrollArea > QWidget > QWidget {{ background: transparent; border: none; }}
    #DoePage QTableView {{
        background: {C_BG_PANEL}; alternate-background-color: {C_BG_SOFT}; border: 1px solid {C_BORDER};
        color: #111827; gridline-color: #CDD4DB; selection-background-color: #DDE9F9;
        selection-color: #111827; border-radius: 0;
    }}
    #DoePage QHeaderView::section {{
        background: #EEF2F6; color: #243449; border: 0; border-right: 1px solid #CDD4DB;
        border-bottom: 1px solid #CDD4DB; padding: 1px 3px; font-weight: normal;
    }}
    #DoePage QHeaderView {{ background: #EEF2F6; }}
    #DoePage QTableView::item {{ padding: 1px 3px; }}
    #DoeRename QListWidget {{
        background: #FEFEFE; border: 1px solid #AAAAAA; selection-background-color: #DDE9F9;
        selection-color: #111827;
    }}
    #DoeRename QListWidget::item {{ padding: 1px 4px; }}
    #DoePage QCheckBox#DoeVariable {{ background: transparent; padding: 0; spacing: 0; }}
    #DoePage QCheckBox#DoeVariable::indicator {{
        width: 13px; height: 13px; background: white; border: 1px solid #AAAAAA; border-radius: 2px;
    }}
    #DoePage QCheckBox#DoeVariable::indicator:checked {{ image: url("{check}"); border-color: #0067C0; }}
    #DoePage QLineEdit, #DoeRunSettings QLineEdit {{
        background: white; color: #111827; border: 1px solid {C_BORDER};
        border-radius: 4px; padding: 1px 4px;
    }}
    #DoePage QLineEdit:focus, #DoeRunSettings QLineEdit:focus {{ border-color: #3978BE; }}
    #DoePage QLineEdit:disabled {{ background: #FDFDFD; color: #526174; }}
    #DoePage QLineEdit#DoeLevelEditor, #DoePage QComboBox#DoeLevelEditor {{
        background: transparent; border: 0; border-radius: 0; padding: 0 4px;
    }}
    #DoePage QLineEdit#DoeLevelEditor:focus, #DoePage QComboBox#DoeLevelEditor:focus {{
        background: #E7EFF8; border: 0;
    }}
    #DoePage QComboBox#DoeLevelEditor {{
        min-height: 0; max-height: 16777215px;
    }}
    #DoePage QSplitter::handle:horizontal {{
        background: transparent; border-left: 1px solid #D5DBE2; margin: 0 4px;
    }}
    #DoePage QSplitter::handle:hover {{ border-color: #3978BE; }}
    """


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
    QSplitter::handle:horizontal {{ background: {C_BG_SOFT}; border-left: 1px solid {C_BORDER}; border-right: 1px solid {C_BORDER}; margin: 0 2px; }}
    QSplitter::handle:vertical:hover {{ background: {C_BTN_BLUE}; }}
    QSplitter::handle:horizontal:hover {{ background: {C_BTN_BLUE}; }}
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
    for button in buttons:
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
