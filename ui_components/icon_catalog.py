"""Load bundled icons through the application resource path."""

from PySide6.QtGui import QIcon

from resources import image_asset_path
from .icon_button_constants import IconName


def load_icon(name: IconName) -> QIcon:
    """Return a bundled UI icon."""
    return QIcon(str(image_asset_path(name.value)))

