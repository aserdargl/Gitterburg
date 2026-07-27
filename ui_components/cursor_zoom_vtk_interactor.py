"""Qt VTK interactor that delegates wheel zoom to a focused controller."""

from vtkmodules.qt.QVTKRenderWindowInteractor import QVTKRenderWindowInteractor


class CursorZoomVTKInteractor(QVTKRenderWindowInteractor):
    """Route wheel input through pointer-anchored viewport zoom."""

    def __init__(self, parent, zoom_controller) -> None:
        super().__init__(parent)
        self._zoom_controller = zoom_controller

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

