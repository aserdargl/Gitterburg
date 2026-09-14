"""Qt VTK interactor that delegates wheel zoom to a focused controller."""

from PySide6.QtCore import Qt
from vtkmodules.qt.QVTKRenderWindowInteractor import QVTKRenderWindowInteractor


class CursorZoomVTKInteractor(QVTKRenderWindowInteractor):
    """Route wheel input through pointer-anchored viewport zoom."""

    def __init__(self, parent, zoom_controller) -> None:
        super().__init__(parent)
        self._zoom_controller = zoom_controller
        self._surface_controller = None

    def bind_surface_controller(self, controller) -> None:
        """Route Qt pointer events to the global viewport surface controller."""
        self._surface_controller = controller

    def mousePressEvent(self, event) -> None:
        """Start surface click tracking before the VTK camera handles the press."""
        if event.button() == Qt.MouseButton.LeftButton and self._surface_controller is not None:
            self._surface_controller.pointer_press(self._vtk_position(event))
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        """Update the hovered engineering surface without blocking camera motion."""
        if self._surface_controller is not None:
            self._surface_controller.pointer_move(self._vtk_position(event))
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        """Complete a surface click before the VTK camera consumes the release."""
        if event.button() == Qt.MouseButton.LeftButton and self._surface_controller is not None:
            control_pressed = bool(event.modifiers() & Qt.KeyboardModifier.ControlModifier)
            self._surface_controller.pointer_release(self._vtk_position(event), control_pressed)
        super().mouseReleaseEvent(event)

    def _vtk_position(self, event) -> tuple[int, int]:
        position = event.position()
        scale = self._getPixelRatio()
        x_position = round(position.x() * scale)
        y_position = round((self.height() - position.y() - 1) * scale)
        return x_position, y_position

    def wheelEvent(self, event) -> None:
        """Zoom toward the mouse pointer when an orthographic scene is active."""
        delta = event.angleDelta().y()
        position = event.position()
        scale = self._getPixelRatio()
        x = position.x() * scale
        y = (self.height() - position.y() - 1) * scale
        renderer = self.GetRenderWindow().GetRenderers().GetFirstRenderer()
        if not self._zoom_controller.zoom(renderer, x, y, delta):
            super().wheelEvent(event)
            return
        event.accept()
