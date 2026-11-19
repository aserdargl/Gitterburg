from constants import (
    C_BG_SOFT, C_BG_PANEL, C_BORDER,
    C_BTN_GREEN, C_BTN_BEIGE, C_BTN_BLUE, C_BTN_RED,
    C_ERROR_BG, C_ERROR_TEXT,
    C_TEXT_BLUE,
    DROPDOWN_BACKGROUND,
)
from resources import image_asset_path
from ui_components.datenburg_theme import datenburg_stylesheet
from ui_components.dropdown_styles import standard_dropdown_popup_style
from tooltip_style import tooltip_stylesheet_rule


def get_topology_inspector_stylesheet() -> str:
    """Style the topology inspector without changing other workbench pages."""
    return f"""
        QWidget#TopologyInspector {{ background: transparent; }}
        QWidget#TopologyInspector QLabel {{ background: transparent; }}
        QWidget#TopologyInspector QDoubleSpinBox,
        QWidget#TopologyInspector QComboBox {{
            background: {C_BG_PANEL}; border: 1px solid {C_BORDER};
            border-radius: 5px; padding-left: 7px;
        }}
        QWidget#TopologyInspector QDoubleSpinBox:focus,
        QWidget#TopologyInspector QComboBox:focus {{ border-color: {C_BTN_BLUE}; }}
        QWidget#TopologyInspector QDoubleSpinBox:disabled {{ background: {C_BG_SOFT}; }}
        QWidget#TopologyInspector QListWidget {{
            background: {C_BG_PANEL}; border: 1px solid {C_BORDER};
            border-radius: 5px; padding: 3px;
        }}
        QWidget#TopologyInspector QLabel#TopologyMeshSummary {{ color: {C_TEXT_BLUE}; }}
        QWidget#TopologyInspector QLabel#TopologyMeshSummary[invalid="true"] {{ color: {C_ERROR_TEXT}; }}
        QWidget#TopologyInspector QProgressBar {{
            border: 1px solid {C_BORDER}; border-radius: 5px;
            background: {C_BG_SOFT}; text-align: center;
        }}
        QWidget#TopologyInspector QProgressBar::chunk {{ background: {C_BTN_GREEN}; border-radius: 4px; }}
    """


def get_global_stylesheet(theme: dict | None = None) -> str:
    theme = theme or {}
    c_bg_main = theme.get("bg_main", "#EEF2F7")
    c_bg_soft = theme.get("bg_soft", "#E7EDF5")
    c_bg_panel = theme.get("bg_panel", "#FFFFFF")
    c_border = theme.get("border", "#D5DFEA")
    c_btn_green = theme.get("btn_green", "#3F8C62")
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
    dropdown_bg = DROPDOWN_BACKGROUND
    popup_bg = DROPDOWN_BACKGROUND
    popup_hover = "#F1F4EE"
    popup_selected = "#DEE4D6"
    scrollbar_handle = "#B6C4D6"
    scrollbar_handle_hover = "#94A8C0"
    return f"""
        QMainWindow {{ background: {c_bg_main}; }}

        QFrame#PanelFrame, QGroupBox {{
            background: {c_bg_panel};
            border: 1px solid {c_border};
            border-radius: 2px;
        }}
        QFrame#InlineLiveSliderPopup {{
            background: {c_bg_panel};
            border: 1px solid {c_border};
            border-radius: 8px;
        }}
        QFrame#LiveInputValidationPopup {{
            background: {C_ERROR_BG};
            border: 1px solid {C_BTN_RED};
            border-radius: 6px;
        }}
        QFrame#LiveInputValidationPopup QLabel {{
            background: transparent;
            color: {C_ERROR_TEXT};
            font-size: 12px;
        }}
        QGroupBox {{
            margin-top: 9px;
            font-weight: 600;
            font-size: 12px;
            color: {text_secondary};
            letter-spacing: 0px;
        }}
        QGroupBox::title {{
            subcontrol-origin: margin;
            left: 8px;
            padding: 0 4px;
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

        QLineEdit, QPlainTextEdit {{
            background-color: {field_bg} !important;
            background: {field_bg} !important;
            color: {text_primary} !important;
            border: 1px solid {field_border};
            border-radius: 2px;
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
            padding: 0px;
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
            background: {dropdown_bg} !important;
        }}
        QComboBox {{
            padding: 2px 0px 2px 6px;
            background: {dropdown_bg} !important;
            background-color: {dropdown_bg} !important;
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
        {standard_dropdown_popup_style()}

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
            border-radius: 2px;
            padding: 4px 10px;
            text-align: center;
            border: 1px solid #97A4B7;
            font-size: 13px;
            font-weight: 400;
            min-height: 22px;
        }}
        QPushButton:hover {{
            background: #E9EEF5;
            border-color: #6C7F97;
        }}
        QPushButton:pressed {{
            background: #DEE6F0;
            border-color: #4B607A;
        }}
        QPushButton:checked {{
            background: #DDE7F3;
            border-color: #4B607A;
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

        QScrollArea#ModePageScroll QScrollBar:vertical {{
            border: none;
            background: transparent;
            width: 6px;
            margin: 0px;
            border-radius: 3px;
        }}
        QScrollArea#ModePageScroll QScrollBar::handle:vertical {{
            background: {c_border};
            min-height: 24px;
            border-radius: 3px;
        }}
        QScrollArea#ModePageScroll QScrollBar::handle:vertical:hover {{
            background: {field_focus};
        }}

        QSplitter::handle {{
            background: #CBD7E5;
            border-radius: 3px;
        }}

        {tooltip_stylesheet_rule()}
        """ + datenburg_stylesheet()


_SECTION_DIALOG_SURFACES = """
    QFrame#sectionSettingsPanel, QFrame#sectionCommandPanel {
        background: #FCFCFB; border: 1px solid #D5DBE2; border-radius: 7px;
    }
    QFrame#sectionSettingsPanel QLabel, QLabel#sectionAdvancedStatus {
        color: #475569; font-size: 11px; font-weight: 400; padding: 0;
    }
    QPushButton {
        background: #F1F5F9; color: #0F172A; border: 1px solid #A6B8CA;
        border-radius: 4px; padding: 0; font-size: 11px; font-weight: 400;
    }
    QPushButton:checked, QPushButton[primary="true"] {
        background: #285EA6; color: white; border-color: #A6B8CA;
    }
    QPushButton:hover { border-color: #3B82F6; }
    QPushButton:focus { border-color: #2563EB; outline: 1px solid #2563EB; }
    QPushButton:pressed { background: #D7E6F6; color: #0F172A; }
    QPushButton:disabled {
        background: #E9EDF2; color: #526174; border-color: #CBD5E1;
    }
    QAbstractSpinBox QLineEdit { border: none; background: transparent; padding: 0; }
    QAbstractSpinBox:disabled { background: #F1F5F9; color: #526174; }
"""


def get_section_control_stylesheet(theme: dict | None = None) -> str:
    accent = (theme or {}).get("btn_blue", C_BTN_BLUE)
    return datenburg_stylesheet() + _SECTION_DIALOG_SURFACES + f"""
        QWidget#sectionAreaBar {{
            background: #E5ECF4; border: 1px solid #D5DBE2; border-radius: 5px;
        }}
        QLabel#sectionAreaLabel {{ color: #0F172A; font-size: 12px; font-weight: 400; }}
        QSlider::groove:horizontal {{
            height: 6px; border-radius: 3px; background: #D9E2EC;
        }}
        QSlider::sub-page:horizontal {{ border-radius: 3px; background: {accent}; }}
        QSlider::handle:horizontal {{
            width: 14px; height: 14px; margin: -5px 0; border-radius: 8px;
            background: #FFFFFF; border: 1px solid #64748B;
        }}
        QSlider::handle:horizontal:hover, QSlider::handle:horizontal:focus {{
            border-color: {accent};
        }}
        QSlider::sub-page:horizontal:disabled {{ background: #CBD5E1; }}
        QSlider::handle:horizontal:disabled {{ background: #F1F5F9; border-color: #CBD5E1; }}
    """


def get_export_dialog_stylesheet(theme: dict | None = None) -> str:
    theme = theme or {}
    c_bg_panel = theme.get("bg_panel", C_BG_PANEL)
    c_bg_soft = theme.get("bg_soft", C_BG_SOFT)
    c_border = theme.get("border", C_BORDER)
    c_btn_blue = theme.get("btn_blue", C_BTN_BLUE)
    c_btn_beige = theme.get("btn_beige", C_BTN_BEIGE)
    text_primary = theme.get("text_primary", C_TEXT_BLUE)
    text_secondary = "#5F6B7C"
    field_border = "#B8C3D1"

    return f"""
        QDialog#viewportExportDialog {{
            background: {c_bg_panel};
            border: 1px solid {c_border};
            border-radius: 14px;
        }}
        QLabel#viewportExportTitle {{
            color: {text_primary};
            font-size: 16px;
            font-weight: 700;
            letter-spacing: 0.2px;
            margin-bottom: 2px;
            border: none;
        }}
        QLabel#viewportExportSubtitle {{
            color: {text_secondary};
            font-size: 11px;
            margin-bottom: 4px;
            border: none;
        }}
        QFrame#viewportExportChoiceCard {{
            background: {c_bg_soft};
            border: 1px solid {field_border};
            border-radius: 10px;
            padding: 6px 10px;
        }}
        QRadioButton {{
            color: {text_primary};
            font-size: 12px;
            spacing: 8px;
            font-weight: 500;
            padding: 2px 2px;
        }}
        QRadioButton::indicator {{
            width: 14px;
            height: 14px;
            border: 1.5px solid {field_border};
            border-radius: 8px;
            background: #FFFFFF;
        }}
        QRadioButton::indicator:checked {{
            background: {c_btn_blue};
            border: 1.5px solid {c_btn_blue};
        }}
        QLineEdit[liveInputInvalid="true"],
        QPlainTextEdit[liveInputInvalid="true"],
        QSpinBox[liveInputInvalid="true"],
        QDoubleSpinBox[liveInputInvalid="true"] {{
            border: 1px solid {C_BTN_RED};
        }}
        QCheckBox#viewportExportBackgroundCheckbox {{
            color: {text_primary};
            font-size: 12px;
            spacing: 8px;
            padding: 2px;
        }}
        QCheckBox#viewportExportBackgroundCheckbox:disabled {{
            color: {text_secondary};
        }}
        QDialog#viewportExportDialog QPushButton, QDialog#meshExportDialog QPushButton {{
            min-width: 90px;
            min-height: 28px;
            max-height: 28px;
            border-radius: 2px;
            padding: 0px;
            text-align: center;
            font-size: 11px;
            font-weight: 400;
        }}
        QPushButton#viewportExportPrimaryButton, QPushButton#meshExportPrimaryButton {{
            background: {c_btn_blue};
            color: #FFFFFF;
            border: 1px solid {c_btn_blue};
        }}
        QPushButton#viewportExportPrimaryButton:hover, QPushButton#meshExportPrimaryButton:hover {{
            background: #245aa2;
            border-color: #245aa2;
        }}
        QPushButton#viewportExportPrimaryButton:pressed, QPushButton#meshExportPrimaryButton:pressed {{
            background: #1d4a8b;
        }}
        QPushButton#viewportExportSecondaryButton, QPushButton#meshExportSecondaryButton {{
            background: #FFFFFF;
            color: {text_primary};
            border: 1px solid {field_border};
        }}
        QPushButton#viewportExportSecondaryButton:hover, QPushButton#meshExportSecondaryButton:hover {{
            background: {c_bg_soft};
            border-color: {c_btn_beige};
        }}
        """


def get_section_advanced_stylesheet(theme: dict | None = None) -> str:
    progress = (theme or {}).get("btn_green", C_BTN_GREEN)
    arrow = image_asset_path("spin-down-blue.svg").as_posix()
    return datenburg_stylesheet() + _SECTION_DIALOG_SURFACES + f"""
        QWidget#sectionProfileChart, QTableWidget {{
            background: #FFFFFF; border: 1px solid #D5DBE2; border-radius: 7px;
        }}
        QToolButton#sectionAdvancedAxisButton {{
            background: #FFFFFF; color: #0F172A; border: 1px solid #CBD5E1;
            border-radius: 4px; padding: 0 10px 0 0; font-size: 11px; font-weight: 400;
        }}
        QToolButton#sectionAdvancedAxisButton:hover {{ border-color: #93C5FD; }}
        QToolButton#sectionAdvancedAxisButton:focus {{ border-color: #3B82F6; }}
        QToolButton#sectionAdvancedAxisButton:pressed {{ background: #EFF6FF; }}
        QToolButton#sectionAdvancedAxisButton::menu-indicator {{
            image: url("{arrow}"); subcontrol-origin: padding;
            subcontrol-position: center right; right: 4px; width: 8px; height: 8px;
        }}
        QMenu#sectionAdvancedAxisMenu {{
            background: #FFFFFF; border: 1px solid #CBD5E1; border-radius: 4px; padding: 2px;
        }}
        QPushButton#sectionAdvancedAxisMenuItem {{
            background: #FFFFFF; border: 1px solid transparent;
        }}
        QPushButton#sectionAdvancedAxisMenuItem:hover,
        QPushButton#sectionAdvancedAxisMenuItem:focus {{
            background: #DBEAFE; border-color: #93C5FD;
        }}
        QProgressBar#sectionAdvancedProgressBar {{
            background: #E5ECF4; border: 1px solid #D5DBE2; border-radius: 5px;
        }}
        QProgressBar#sectionAdvancedProgressBar::chunk {{
            background: {progress}; border-radius: 4px;
        }}
    """


def chunked_generation_stylesheet() -> str:
    """Style the command-bar RAM readout using the shared workstation palette."""
    from ui_components.command_bar_constants import CHUNKED_READOUT_FONT_PX

    return f"""
        QWidget#ChunkedGeneration {{ background: {C_BG_PANEL}; border: 1px solid {C_BORDER}; border-radius: 4px; }}
        QWidget#ChunkedGeneration[collapsed="true"] {{ background: transparent; border: none; }}
        QWidget#ChunkedGeneration QLabel {{ background: transparent; border: none; color: {C_TEXT_BLUE}; font-size: {CHUNKED_READOUT_FONT_PX}px; padding: 0px; }}
    """
