from constants import (
    C_BG_MAIN, C_BG_SOFT, C_BG_PANEL, C_BORDER,
    C_BTN_GREEN, C_BTN_BEIGE, C_BTN_RED, C_BTN_BLUE,
    MODEL_COLOR,
)


def get_global_stylesheet(theme: dict | None = None) -> str:
    theme = theme or {}
    c_bg_main = theme.get("bg_main", "#EEF2F7")
    c_bg_soft = theme.get("bg_soft", "#E7EDF5")
    c_bg_panel = theme.get("bg_panel", "#FFFFFF")
    c_border = theme.get("border", "#D5DFEA")
    c_btn_green = theme.get("btn_green", "#3F8C62")
    c_btn_beige = theme.get("btn_beige", "#7A8699")
    c_btn_red = theme.get("btn_red", "#D05A5A")
    c_btn_blue = theme.get("btn_blue", "#3B82F6")
    text_primary = "#18212F"
    text_secondary = "#5F6B7C"
    text_heading = "#0F172A"
    field_bg = "#FFFFFF"
    field_border = "#B8C3D1"
    field_hover = "#909EB1"
    field_focus = "#7F8B9D"
    field_disabled_bg = "#ECF1F7"
    field_disabled_text = "#8B98A9"
    popup_bg = "#FFFFFF"
    popup_hover = "#F1F4EE"
    popup_selected = "#DEE4D6"
    scrollbar_handle = "#B6C4D6"
    scrollbar_handle_hover = "#94A8C0"
    return f"""
        QMainWindow {{ background: {c_bg_main}; }}

        QFrame#PanelFrame, QGroupBox {{
            background: {c_bg_panel};
            border: 1px solid {c_border};
            border-radius: 16px;
        }}
        QGroupBox {{
            margin-top: 11px;
            font-weight: 600;
            font-size: 12px;
            color: {text_secondary};
            letter-spacing: 0.3px;
        }}
        QGroupBox::title {{
            subcontrol-origin: margin;
            left: 12px;
            padding: 0 8px;
            background: {c_bg_panel};
        }}

        QLabel {{ color: {text_primary}; font-size: 13px; }}
        QLabel[role="heading"] {{
            color: {text_heading};
            font-size: 19px;
            font-weight: 700;
            letter-spacing: 0.2px;
        }}
        QLabel[role="subtle"] {{
            color: {text_secondary};
            font-size: 12px;
        }}

        QLineEdit, QComboBox, QPlainTextEdit {{
            background-color: {field_bg} !important;
            background: {field_bg} !important;
            color: {text_primary} !important;
            border: 1px solid {field_border};
            border-radius: 4px;
            padding: 3px 10px;
            min-height: 18px;
            font-size: 10pt;
        }}

        QPlainTextEdit:disabled {{
            background-color: {field_disabled_bg} !important;
            background: {field_disabled_bg} !important;
            color: {field_disabled_text} !important;
            border: 1px solid {c_border};
        }}

        QPlainTextEdit:enabled {{
            background-color: {field_bg} !important;
            background: {field_bg} !important;
            color: {text_primary} !important;
            border: 1px solid {field_border};
        }}

        QLineEdit {{
            background: {field_bg} !important;
            background-color: {field_bg} !important;
            selection-background-color: {popup_selected};
        }}
        QLineEdit:focus {{
            border: 1px solid {field_focus};
            background: #FCFDFF !important;
        }}
        QPlainTextEdit:focus {{
            border: 1px solid {field_focus};
            background: #FCFDFF !important;
        }}
        QComboBox:focus, QComboBox:hover {{
            border: 1px solid {field_focus};
            background: #FFFFFF !important;
        }}
        QComboBox {{
            padding: 2px 20px 2px 6px;
            background: #FFFFFF !important;
            background-color: #FFFFFF !important;
            color: {text_primary} !important;
            border: 1px solid {field_border};
            border-radius: 4px;
            min-height: 22px;
            max-height: 22px;
            font-size: 10pt;
        }}
        QComboBox::item {{ background: {popup_bg}; }}
        QComboBox::drop-down {{
            subcontrol-origin: padding;
            subcontrol-position: top right;
            width: 18px;
            border: none;
            background: transparent;
        }}
        QComboBox::down-arrow {{
            image: none;
            width: 0px;
            height: 0px;
            border: 0px;
            margin-right: 0px;
        }}
        QComboBox QAbstractItemView, QComboBox QListView {{
            background-color: {popup_bg} !important;
            background: {popup_bg} !important;
            color: {text_primary} !important;
            border: 1px solid {c_border};
            border-radius: 4px;
            padding: 4px;
            selection-background-color: {popup_selected};
            selection-color: {text_heading} !important;
            outline: none;
        }}
        QComboBox QAbstractItemView::viewport {{
            background: {popup_bg} !important;
            background-color: {popup_bg} !important;
        }}
        QComboBox QAbstractItemView::item {{
            min-height: 24px;
            padding: 4px 10px;
            border-radius: 8px;
            margin: 2px;
            font-size: 10pt;
        }}
        QComboBox QAbstractItemView::item:selected {{
            background: {popup_selected};
            color: {text_heading};
        }}
        QComboBox QAbstractItemView::item:hover {{
            background: {popup_hover};
            color: {text_heading};
        }}

        QPlainTextEdit {{ min-height: 74px; }}

        QSpinBox {{
            background: #FFFFFF;
            color: {text_primary};
            border: 1px solid {field_border};
            border-radius: 4px;
            padding: 0px 10px;
            min-height: 20px;
            max-height: 20px;
            font-size: 10pt;
        }}
        QSpinBox:focus {{
            border: 1px solid {field_focus};
            background: #FCFDFF;
        }}
        QSpinBox::up-button, QSpinBox::down-button {{
            width: 0px;
            border: none;
        }}

        QPushButton {{
            background: {field_bg};
            color: {text_primary};
            border-radius: 12px;
            padding: 6px 14px;
            border: 1px solid {field_border};
            font-size: 13px;
            font-weight: 600;
        }}
        QPushButton:hover {{
            background: #FFFFFF;
            border: 1px solid {field_hover};
        }}
        QPushButton:pressed {{
            background: #E9EEF5;
            border: 1px solid {field_hover};
        }}

        QCheckBox {{
            color: {text_primary};
            font-size: 13px;
            spacing: 8px;
        }}
        QCheckBox::indicator {{
            width: 16px;
            height: 16px;
            border: 1.5px solid {field_border};
            border-radius: 5px;
            background: #FFFFFF;
        }}
        QCheckBox::indicator:checked {{
            background: {c_btn_green};
            border: 1.5px solid {c_btn_green};
        }}
        QCheckBox::indicator:hover {{
            border: 1.5px solid {field_focus};
        }}

        QSlider::groove:horizontal {{
            height: 6px;
            border-radius: 3px;
            background: #D9E2EC;
        }}
        QSlider::sub-page:horizontal {{
            border-radius: 3px;
            background: {c_btn_blue};
        }}
        QSlider::handle:horizontal {{
            width: 18px;
            height: 18px;
            margin: -6px 0;
            border-radius: 9px;
            background: #FFFFFF;
            border: 1.5px solid {field_focus};
        }}
        QSlider::handle:horizontal:hover {{
            background: #FFFFFF;
            border: 1.5px solid {field_hover};
        }}

        QScrollArea {{ border: none; background: transparent; }}

        QScrollBar:vertical {{
            border: none;
            background: {c_bg_soft};
            width: 8px;
            margin: 0px;
            border-radius: 4px;
        }}
        QScrollBar::handle:vertical {{
            background: {scrollbar_handle};
            min-height: 24px;
            border-radius: 4px;
        }}
        QScrollBar::handle:vertical:hover {{
            background: {scrollbar_handle_hover};
        }}
        QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0px; }}
        QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: none; }}

        QScrollBar:horizontal {{
            border: none;
            background: {c_bg_soft};
            height: 8px;
            margin: 0px;
            border-radius: 4px;
        }}
        QScrollBar::handle:horizontal {{
            background: {scrollbar_handle};
            min-width: 24px;
            border-radius: 4px;
        }}
        QScrollBar::handle:horizontal:hover {{
            background: {scrollbar_handle_hover};
        }}
        QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ width: 0px; }}

        QSplitter::handle {{
            background: #CBD7E5;
            border-radius: 3px;
        }}

        QToolTip {{
            background: #FFFFFF;
            color: {text_primary};
            border: 1px solid {c_border};
            padding: 5px 8px;
            border-radius: 10px;
        }}
        """
