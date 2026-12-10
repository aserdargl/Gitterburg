#include "theme.h"

namespace gitterburg::theme {

QColor defaultModelColor()
{
    return QColor(QStringLiteral("#8DA8BE"));
}

QString applicationStyleSheet()
{
    return QStringLiteral(R"(
QMainWindow, QWidget#CentralRoot {
    background-color: #F5F5F3;
    color: #18212F;
    font-family: "Segoe UI";
    font-size: 10pt;
}

QFrame#HeaderBar {
    background-color: #EFEFEF;
    border: 1px solid #CBD5E1;
    border-radius: 5px;
}

QFrame#PanelFrame {
    background-color: #FFFFFF;
    border: 1px solid #CBD5E1;
    border-radius: 6px;
}

QFrame#CommandBar {
    background-color: #E8EEE6;
    border: 1px solid #CBD5E1;
    border-radius: 6px;
}

QFrame#RightColumnFrame {
    background-color: #FFFFFF;
    border: 1px solid #CBD5E1;
    border-radius: 6px;
}

QScrollArea#InspectorScroll {
    background-color: transparent;
    border: none;
}

QWidget#InspectorContent {
    background-color: #FFFFFF;
}

QGroupBox {
    background-color: #F8FAFC;
    border: 1px solid #CBD5E1;
    border-radius: 5px;
    margin-top: 8px;
    padding-top: 24px;
    padding-left: 8px;
    padding-right: 8px;
    padding-bottom: 8px;
    font-size: 10pt;
    font-weight: 600;
    color: #18212F;
}

QGroupBox::title {
    subcontrol-origin: margin;
    subcontrol-position: top left;
    left: 10px;
    top: 10px;
    padding: 0px 4px;
    color: #18212F;
}

QLabel {
    color: #18212F;
    font-size: 10pt;
    background: transparent;
}

QLabel#MutedStatus {
    color: #334155;
    font-size: 10pt;
}

QLabel#SectionTitle {
    color: #1F4F80;
    font-size: 10pt;
    font-weight: 600;
}

QPushButton {
    background-color: #E4EDF6;
    color: #111827;
    border: 1px solid #94A3B8;
    border-radius: 4px;
    padding: 0px 10px;
    min-height: 28px;
    max-height: 28px;
    font-size: 10pt;
    font-weight: 500;
}

QPushButton:hover {
    background-color: #D6E4F2;
    border: 1px solid #475569;
}

QPushButton:pressed {
    background-color: #C5D8EC;
    border: 1px solid #1E293B;
}

QPushButton:checked {
    background-color: #2563EB;
    color: #FFFFFF;
    border: 1px solid #1D4ED8;
}

QPushButton:disabled {
    background-color: #E5E7EB;
    color: #94A3B8;
    border: 1px solid #CBD5E1;
}

QPushButton[role="primary"] {
    background-color: #15803D;
    color: #FFFFFF;
    border: 1px solid #166534;
    font-weight: 600;
}

QPushButton[role="primary"]:hover {
    background-color: #16A34A;
    border: 1px solid #14532D;
}

QPushButton[role="danger"] {
    background-color: #DC2626;
    color: #FFFFFF;
    border: 1px solid #991B1B;
    font-weight: 600;
}

QPushButton[role="danger"]:hover {
    background-color: #B91C1C;
    border: 1px solid #7F1D1D;
}

QPushButton:disabled,
QPushButton[role="primary"]:disabled,
QPushButton[role="danger"]:disabled {
    background-color: #E5E7EB;
    color: #94A3B8;
    border: 1px solid #CBD5E1;
}

QPushButton[role="mainTab"] {
    background-color: #FFFFFF;
    color: #1E293B;
    border: 1px solid #CBD5E1;
    border-radius: 4px;
    min-width: 96px;
    min-height: 30px;
    max-height: 30px;
    font-weight: 600;
}

QPushButton[role="mainTab"]:hover {
    background-color: #F1F5F9;
    border: 1px solid #94A3B8;
}

QPushButton[role="mainTab"]:checked {
    background-color: #1F4F80;
    color: #FFFFFF;
    border: 1px solid #1E3A5F;
}

QPushButton[role="subTab"] {
    background-color: #F8FAFC;
    color: #334155;
    border: 1px solid #CBD5E1;
    border-radius: 4px;
    min-width: 82px;
    min-height: 26px;
    max-height: 26px;
    font-weight: 500;
}

QPushButton[role="subTab"]:checked {
    background-color: #2563EB;
    color: #FFFFFF;
    border: 1px solid #1D4ED8;
}

QComboBox, QSpinBox, QDoubleSpinBox {
    background-color: #FFFFFF;
    color: #111827;
    border: 1px solid #CBD5E1;
    border-radius: 4px;
    padding: 2px 6px;
    min-height: 24px;
    max-height: 24px;
    font-size: 10pt;
}

QComboBox:hover, QSpinBox:hover, QDoubleSpinBox:hover {
    border: 1px solid #64748B;
}

QComboBox QAbstractItemView {
    background-color: #FFFFFF;
    color: #111827;
    selection-background-color: #DBEAFE;
    selection-color: #1E3A8A;
    font-size: 10pt;
}

QCheckBox {
    font-size: 10pt;
    spacing: 6px;
    color: #18212F;
}

QProgressBar {
    background-color: #FFFFFF;
    border: 1px solid #CBD5E1;
    border-radius: 4px;
    text-align: center;
    color: #111827;
    font-size: 9pt;
    min-height: 20px;
    max-height: 20px;
}

QProgressBar::chunk {
    background-color: #16A34A;
    border-radius: 3px;
}

QToolTip {
    background-color: #FFFFFF;
    color: #000000;
    border: 1px solid #CBD5E1;
    padding: 5px 8px;
    font-size: 10pt;
}
)");
}

} // namespace gitterburg::theme
