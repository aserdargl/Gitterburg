"""Shared icon-button names, assets, labels, and dimensions."""

from enum import Enum


class IconName(str, Enum):
    """Names of UI icons bundled with the application."""

    CARTESIAN = "coordinate_cartesian.svg"
    CYLINDRICAL = "coordinate_cylindrical.svg"
    SPHERICAL = "coordinate_spherical.svg"
    OPEN_PROJECT = "project_open.svg"
    SAVE_PROJECT = "project_save.svg"
    UPLOAD_GEOMETRY = "geometry_upload.svg"
    OUTPUT = "geometry_output.svg"
    OBJECTS = "objects_add.svg"
    NEW_PROJECT = "project_new.svg"
    SETTINGS = "settings.svg"
    LIVE = "preview_live.svg"
    NEGATIVE = "geometry_negative.svg"
    DRAW_AREA = "draw_area.svg"
    DRAW_FRAME = "draw_frame.svg"
    PLATE_VIEW_UNLOCKED = "plate_view_unlocked.svg"
    PLATE_VIEW_LOCKED = "plate_view_locked.svg"


COORDINATE_SYSTEM_ICONS = {
    "cartesian": IconName.CARTESIAN,
    "cylindrical": IconName.CYLINDRICAL,
    "spherical": IconName.SPHERICAL,
}
HEADER_ICON_BUTTON_SIZE = 34
HEADER_ICON_SIZE = 19
COORDINATE_ICON_BUTTON_SIZE = 30
COORDINATE_ICON_SIZE = 20
ICON_BUTTON_MARKER = "_gitterburg_icon_button"
COORDINATE_SYSTEM_PROPERTY = "coordinateSystem"
COORDINATE_SELECTOR_SPACING = 3
HEADER_ICON_PURPOSES = {
    "EN": {
        IconName.OPEN_PROJECT: "Open project",
        IconName.SAVE_PROJECT: "Save project",
        IconName.UPLOAD_GEOMETRY: "Import geometry",
        IconName.NEW_PROJECT: "New project",
        IconName.SETTINGS: "Settings",
    },
    "TR": {
        IconName.OPEN_PROJECT: "Proje ac",
        IconName.SAVE_PROJECT: "Projeyi kaydet",
        IconName.UPLOAD_GEOMETRY: "Geometri ice aktar",
        IconName.NEW_PROJECT: "Yeni proje",
        IconName.SETTINGS: "Ayarlar",
    },
}


def header_icon_purpose(name: IconName, language: str) -> str:
    """Return the localized purpose of a header icon button."""
    purposes = HEADER_ICON_PURPOSES.get(language, HEADER_ICON_PURPOSES["EN"])
    return purposes[name]
