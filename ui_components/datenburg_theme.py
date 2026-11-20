"""Local GraphCalc Edit presentation port; Datenburg is a read-only reference."""
from pathlib import Path
import re
import sys

from .dropdown_styles import standard_dropdown_popup_style

_ASSETS = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1])) / "assets" / "datenburg"


def datenburg_stylesheet(scope: str = "") -> str:
    style = (_STYLE + standard_dropdown_popup_style()).replace("@UP@", (_ASSETS / "spin-up-blue.svg").as_posix()).replace("@DOWN@", (_ASSETS / "spin-down-blue.svg").as_posix())
    if not scope:
        return style
    return "\n".join(
        ", ".join(f"{scope} {part.strip()}" for part in selector.split(",")) + " {" + body + "}"
        for selector, body in re.findall(r"([^{}]+)\{([^{}]*)\}", style)
    )


def graphcalc_workbench_surface_stylesheet() -> str:
    return """
        QFrame#WorkbenchToolbar, QFrame#WorkbenchCommandBar, QFrame#WorkbenchPropertiesPanel {
            background: #FFFFFF; border: 1px solid #D5DBE2; border-radius: 7px;
        }
        QLabel#WorkbenchPaneTitle { background: #E5ECF4; color: #0F172A; font-weight: 400; }
        QTreeWidget#FeatureTree { background: #FFFFFF; border: 1px solid #D5DBE2; border-radius: 7px; }
    """


def file_picker_stylesheet() -> str:
    return datenburg_stylesheet() + """
        QFileDialog QLabel { color: #475569; }
        QFileDialog #stackedWidget QAbstractItemView {
            border: 1px solid #D5DBE2; border-radius: 4px;
        }
        QFileDialog #stackedWidget QAbstractItemView::item { min-height: 22px; }
        QFileDialog QToolButton {
            background: #F1F5F9; border-color: #CBD5E1; min-width: 23px;
        }
        QFileDialog QToolButton:hover { background: #EFF6FF; border-color: #93C5FD; }
        QFileDialog QToolButton:checked, QFileDialog QToolButton:pressed {
            background: #DBEAFE; border-color: #93C5FD;
        }
        QFileDialog QToolButton:focus { border-color: #3B82F6; }
        QFileDialog QToolButton:disabled { background: #E9EDF2; border-color: #CBD5E1; }
        QFileDialog QDialogButtonBox QPushButton {
            background: #F1F5F9; border-color: #A6B8CA; font-weight: 400;
            min-width: 76px; min-height: 28px; padding: 0 10px;
        }
        QFileDialog QDialogButtonBox QPushButton:hover { background: #E2E8F0; }
        QFileDialog QDialogButtonBox QPushButton:pressed { background: #CBD5E1; }
        QFileDialog QDialogButtonBox QPushButton[primary="true"] {
            background: #285EA6; color: #FFFFFF; border-color: #1E4D8D;
        }
        QFileDialog QDialogButtonBox QPushButton[primary="true"]:hover { background: #316DB9; }
        QFileDialog QDialogButtonBox QPushButton[primary="true"]:pressed { background: #1E4D8D; }
        QFileDialog QDialogButtonBox QPushButton:focus,
        QFileDialog QDialogButtonBox QPushButton[primary="true"]:focus { border-color: #60A5FA; }
        QFileDialog QDialogButtonBox QPushButton:disabled,
        QFileDialog QDialogButtonBox QPushButton[primary="true"]:disabled {
            background: #E9EDF2; color: #526174; border-color: #CBD5E1;
        }
    """


_STYLE = r"""
QWidget { font-family: "Segoe UI"; font-size: 12px; font-weight: 400; color: #0F172A; }
QMainWindow, QDialog { background: #F5F5F3; }
QLabel { background: transparent; }
QLabel:disabled { color: #A8B3C2; }
QLabel[role="heading"] { font-size: 14px; font-weight: 400; }
QGroupBox { background: #FFFFFF; border: 1px solid #D5DBE2; border-radius: 7px; margin-top: 15px; padding-top: 3px; font-weight: 400; }
QGroupBox::title { subcontrol-origin: margin; left: 5px; padding: 0 3px; color: #475569; font-size: 11px; font-weight: 400; }
QLineEdit { background: #FFFFFF; color: #0F172A; border: 1px solid #CBD5E1; border-radius: 4px; padding: 0px 3px; min-height: 23px; font-size: 11px; selection-background-color: #BFDBFE; }
QLineEdit:hover { border-color: #93C5FD; }
QLineEdit:focus { background: #FFFFFF; border-color: #3B82F6; }
QLineEdit:disabled { background: #F1F5F9; color: #A8B3C2; }
QTextEdit, QPlainTextEdit { background: #FFFFFF; color: #0F172A; border: 1px solid #CBD5E1; border-radius: 5px; padding: 3px; selection-background-color: #BFDBFE; }
QTextEdit:focus, QPlainTextEdit:focus { border-color: #3B82F6; }
QPushButton, QToolButton { min-height: 23px; padding: 0px; font-weight: 400; }
QAbstractSpinBox QLineEdit { border: none; background: transparent; min-height: 0px; padding: 0px; }
QSpinBox, QDoubleSpinBox { min-height: 23px; qproperty-alignment: AlignCenter; }
QTabWidget::pane { background: #FFFFFF; border: 1px solid #D5DBE2; }
QTabBar::tab { background: #F1F5F9; color: #475569; border: 1px solid #D5DBE2; border-top-left-radius: 8px; border-top-right-radius: 8px; border-bottom-left-radius: 0px; border-bottom-right-radius: 0px; padding: 0px 6px; min-height: 23px; font-weight: 400; }
QTabBar::tab:selected { background: #BFDBFE; color: #0F172A; border-color: #2563EB; }
QTableView, QTableWidget { background: #FFFFFF; color: #0F172A; gridline-color: #E2E8F0; border: 1px solid #DADCE0; selection-background-color: #DCEEFF; selection-color: #0F172A; }
QHeaderView::section { background: #DCEBFF; color: #0F172A; border: 0px; border-right: 1px solid #E2E8F0; border-bottom: 1px solid #E2E8F0; padding: 2px 5px; font-weight: 400; }
QListView, QTreeView { background: #FFFFFF; color: #0F172A; border: 1px solid #D5DBE2; selection-background-color: #DCEEFF; selection-color: #0F172A; }
QScrollBar:vertical { width: 4px; background: transparent; border: none; }
QScrollBar:horizontal { height: 4px; background: transparent; border: none; }
QScrollBar::handle:vertical { background: #64748B; min-height: 15px; }
QScrollBar::handle:horizontal { background: #64748B; min-width: 15px; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0px; height: 0px; border: none; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
QMenu { background: #F8FAFC; border: 1px solid #334155; color: #111827; padding: 4px; }
QMenu::item { min-height: 20px; padding: 3px 22px 3px 10px; border: 1px solid transparent; border-radius: 4px; }
QMenu::item:selected { background: #E2E8F0; border-color: #CBD5E1; color: #0F172A; }
QMenu::item:disabled { color: #94A3B8; }

        QDoubleSpinBox {
            background: #E5E7EB;
            border: 1px solid #9CA3AF;
            border-radius: 5px;
            color: #111827;
            font-size: 11px;
            padding: 0px;
            selection-background-color: #BFDBFE;
            selection-color: #0F172A;
        }
        QDoubleSpinBox QLineEdit {
            padding: 0px;
            margin: 0px;
        }
        QDoubleSpinBox:hover {
            background: #ECEFF1;
            border-color: #6B7280;
        }
        QDoubleSpinBox:focus {
            background: #F8FAFC;
            border-color: #2563EB;
        }
        QDoubleSpinBox::up-button,
        QDoubleSpinBox::down-button {
            subcontrol-origin: padding;
            width: 16px;
            right: 2px;
            border: none;
            border-radius: 4px;
            background: transparent;
            margin: 0;
            padding: 0px;
        }
        QDoubleSpinBox::up-button {
            subcontrol-position: top right;
            top: 1px;
            height: 11px;
        }
        QDoubleSpinBox::down-button {
            subcontrol-position: bottom right;
            bottom: 1px;
            height: 11px;
        }
        QDoubleSpinBox::up-arrow {
            width: 8px;
            height: 8px;
            image: url("@UP@");
        }
        QDoubleSpinBox::down-arrow {
            width: 8px;
            height: 8px;
            image: url("@DOWN@");
        }
        QDoubleSpinBox::up-button:hover,
        QDoubleSpinBox::down-button:hover {
            background: rgba(37, 99, 235, 0.10);
        }
        QDoubleSpinBox::up-button:pressed,
        QDoubleSpinBox::down-button:pressed {
            background: rgba(37, 99, 235, 0.18);
        }

        QSpinBox {
            background: #E5E7EB;
            border: 1px solid #9CA3AF;
            border-radius: 5px;
            color: #111827;
            font-size: 11px;
            padding: 0px;
            selection-background-color: #BFDBFE;
            selection-color: #0F172A;
        }
        QSpinBox QLineEdit {
            padding: 0px;
            margin: 0px;
        }
        QSpinBox:hover {
            background: #ECEFF1;
            border-color: #6B7280;
        }
        QSpinBox:focus {
            background: #F8FAFC;
            border-color: #2563EB;
        }
        QSpinBox::up-button,
        QSpinBox::down-button {
            subcontrol-origin: padding;
            width: 16px;
            right: 2px;
            border: none;
            border-radius: 4px;
            background: transparent;
            margin: 0;
            padding: 0px;
        }
        QSpinBox::up-button {
            subcontrol-position: top right;
            top: 1px;
            height: 11px;
        }
        QSpinBox::down-button {
            subcontrol-position: bottom right;
            bottom: 1px;
            height: 11px;
        }
        QSpinBox::up-arrow {
            width: 8px;
            height: 8px;
            image: url("@UP@");
        }
        QSpinBox::down-arrow {
            width: 8px;
            height: 8px;
            image: url("@DOWN@");
        }
        QSpinBox::up-button:hover,
        QSpinBox::down-button:hover {
            background: rgba(37, 99, 235, 0.10);
        }
        QSpinBox::up-button:pressed,
        QSpinBox::down-button:pressed {
            background: rgba(37, 99, 235, 0.18);
        }

        QComboBox {
            background: #FFFFFF;
            border: 1px solid #CBD5E1;
            border-radius: 4px;
            color: #0F172A;
            padding: 0 2px;
            margin: 0;
            min-height: 23px;
            max-height: 23px;
            font-size: 11px;
        }
        QComboBox:hover {
            border-color: #93C5FD;
            background: #FFFFFF;
        }
        QComboBox:focus {
            border-color: #3B82F6;
            background: #FFFFFF;
        }
        QComboBox::drop-down {
            subcontrol-origin: padding;
            subcontrol-position: center right;
            width: 18px;
            border: none;
            border-top-right-radius: 4px;
            border-bottom-right-radius: 4px;
            margin: 0;
            background: transparent;
        }
        QComboBox::drop-down:hover {
            background: #EFF6FF;
        }
        QComboBox::down-arrow {
            width: 8px;
            height: 8px;
            image: url("@DOWN@");
        }
        GraphCalcContentComboBox#GraphCalcCombo {
            padding: 0;
        }
        GraphCalcContentComboBox#GraphCalcCombo::drop-down {
            width: 8px;
        }
        QComboBox QLineEdit {
            border: none;
            background: transparent;
            padding: 0;
            margin: 0;
            color: #0F172A;
            selection-background-color: #BFDBFE;
        }

QPushButton {
    color: #0F172A; padding: 0; border: 1px solid #6A8FB5; border-radius: 4px;
    background: #E4EFF9; font-weight: 600;
}
QPushButton[primary="true"], QPushButton:checked {
    color: white; border-color: #1E4D8D;
    background: #285EA6;
}
QPushButton:hover { border-color: #3978BE; }
QPushButton:focus { border: 1px solid #245A92; }
QPushButton:pressed { background: #D7E6F6; color: #0F172A; }
QPushButton:disabled {
    background: #E9EDF2; color: #526174; border-color: #CBD5E1;
}

QToolButton {
    color: #0F172A; padding: 0; border: 1px solid #6A8FB5; border-radius: 4px;
    background: #E4EFF9; font-weight: 600;
}
QToolButton[primary="true"], QToolButton:checked {
    color: white; border-color: #1E4D8D;
    background: #285EA6;
}
QToolButton:hover { border-color: #3978BE; }
QToolButton:focus { border: 1px solid #245A92; }
QToolButton:pressed { background: #D7E6F6; color: #0F172A; }
QToolButton:disabled {
    background: #E9EDF2; color: #526174; border-color: #CBD5E1;
}

"""


def configure_button_shadow(button, enabled=True):
    """Keep buttons flat and preserve unrelated component effects."""
    from PySide6.QtWidgets import QGraphicsDropShadowEffect

    button.setProperty("subtleButtonShadowEnabled", False)
    effect = button.graphicsEffect()
    if isinstance(effect, QGraphicsDropShadowEffect):
        effect.setEnabled(False)


def _update_button_shadow(button, pressed=False):
    effect = button.graphicsEffect()
    if effect is not None:
        effect.setEnabled(bool(button.property("subtleButtonShadowEnabled"))
                          and button.isEnabled() and not pressed)


def install_button_shadows(app):
    """Install once at the composition root, including later-created dialogs."""
    from PySide6.QtCore import QEvent, QObject, Qt
    from PySide6.QtWidgets import QAbstractSpinBox, QPushButton, QToolButton

    if hasattr(app, "_subtle_button_shadow_filter"):
        return

    class ButtonShadowFilter(QObject):
        def eventFilter(self, obj, event):
            if isinstance(obj, (QPushButton, QToolButton)):
                if event.type() == QEvent.Type.Polish:
                    # Arrow columns and auto-raised glyphs remain integrated.
                    parent = obj.parentWidget()
                    in_stepper = False
                    while parent is not None:
                        if isinstance(parent, QAbstractSpinBox) or parent.metaObject().className() in {
                            "CompactButtonStepper", "CompactDoubleButtonStepper"
                        }:
                            in_stepper = True
                            break
                        parent = parent.parentWidget()
                    if (not in_stepper
                            and not (isinstance(obj, QToolButton) and obj.autoRaise())
                            and obj.graphicsEffect() is None
                            and obj.property("_custom_ui_3d_enabled") is not False):
                        configure_button_shadow(obj)
                elif event.type() == QEvent.Type.EnabledChange:
                    if obj.property("subtleButtonShadowConnected"):
                        _update_button_shadow(obj, obj.isDown())
            return False

    guard = ButtonShadowFilter(app)
    app.installEventFilter(guard)
    app._subtle_button_shadow_filter = guard
    for widget in app.allWidgets():
        if isinstance(widget, (QPushButton, QToolButton)) and widget.testAttribute(
            Qt.WidgetAttribute.WA_WState_Polished
        ):
            # Reuse the same eligibility rules for controls created before install.
            guard.eventFilter(widget, QEvent(QEvent.Type.Polish))
