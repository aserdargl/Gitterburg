
from PyQt6.QtCore import QEvent, QObject, pyqtSignal as Signal, pyqtSlot as Slot

from constants import (
    SECTION_AXIS_ITEMS,
)


class _SectionProfileWorker(QObject):
    """Background worker that calculates section profile area values."""

    profile_ready = Signal(int, list)
    progress = Signal(int, int, int)
    failed = Signal(int, str)
    finished = Signal(int)

    def __init__(self, app, axis: str, steps: int, run_id: int) -> None:
        super().__init__()
        self.app = app
        self.axis = axis if axis in SECTION_AXIS_ITEMS else "Z"
        self.steps = max(2, int(steps))
        self.run_id = run_id
        self._cancel_requested = False

    @Slot()
    def run(self) -> None:
        profile: list[tuple[float, float | None]] = []
        mesh = getattr(self.app, "current_mesh", None)
        if mesh is None or getattr(self.app, "current_model", None) is None:
            self.failed.emit(self.run_id, "No mesh loaded for section profile.")
            self.profile_ready.emit(self.run_id, profile)
            self.finished.emit(self.run_id)
            return
        for index in range(self.steps):
            if self._cancel_requested:
                self.finished.emit(self.run_id)
                return
            ratio = index / (self.steps - 1)
            normal, origin = self.app._section_profile_origin(self.axis, ratio)
            section_mesh, area_is_exact = self.app._cross_section_mesh_with_quality(normal, origin)
            area = self._area_value(section_mesh, area_is_exact)
            profile.append((ratio * 100.0, area))
            self.progress.emit(self.run_id, index + 1, self.steps)
        self.profile_ready.emit(self.run_id, profile)
        self.finished.emit(self.run_id)

    def request_cancel(self) -> None:
        self._cancel_requested = True

    def _area_value(self, section_mesh, area_is_exact: bool) -> float | None:
        if not area_is_exact or section_mesh is None:
            return None
        return self.app._cross_section_area(section_mesh)


class _SettingsWheelBlocker(QObject):
    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.Wheel:
            return True
        return super().eventFilter(obj, event)


from .appearance_theme_mixin import AppearanceThemeMixin
from .appearance_section_mixin import AppearanceSectionMixin

class AppearanceMixin(AppearanceThemeMixin, AppearanceSectionMixin):
    pass
