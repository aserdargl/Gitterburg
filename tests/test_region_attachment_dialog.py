import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from services.region_attachment_constants import ATTACHMENT_GAP, ATTACHMENT_TOUCH
from ui_components.region_attachment_dialog import create_region_attachment_dialog


def test_attachment_dialog_exposes_six_directions_and_safe_distance_state() -> None:
    app = QApplication.instance() or QApplication([])
    handle = create_region_attachment_dialog(None, (10.0, 20.0, 30.0))
    assert handle.direction.count() == 6
    assert handle.placement.currentData() == ATTACHMENT_TOUCH
    assert not handle.distance.isEnabled()
    handle.placement.setCurrentIndex(handle.placement.findData(ATTACHMENT_GAP))
    app.processEvents()
    assert handle.distance.isEnabled()
    handle.dialog.close()

