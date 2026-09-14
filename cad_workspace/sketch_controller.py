"""Mouse-driven sketch tool state for the CAD prototype."""

from __future__ import annotations

from collections.abc import Callable

from .document import CadDocument
from .models import ProfileKind, SketchProfile


class SketchInteractionController:
    """Convert two-click mouse gestures into planar sketch profiles."""

    def __init__(self, document: CadDocument, viewport, on_changed: Callable[[], None]) -> None:
        self.document = document
        self.viewport = viewport
        self.on_changed = on_changed
        self.active_kind: ProfileKind | None = None
        self.anchor: tuple[float, float] | None = None
        viewport.point_clicked.connect(self.accept_point)
        viewport.pointer_moved.connect(self.preview_point)

    def activate(self, kind: ProfileKind) -> None:
        """Activate a two-click profile drawing tool."""
        self.active_kind = kind
        self.anchor = None
        self.viewport.clear_preview()
        self.viewport.set_sketch_interaction(True)
        self.on_changed()

    def accept_point(self, x: float, y: float) -> None:
        """Accept one mouse point for the active drawing tool."""
        if self.active_kind is None:
            return
        if self.anchor is None:
            self.anchor = (x, y)
            return
        self._commit_profile((x, y))

    def preview_point(self, x: float, y: float) -> None:
        """Update the temporary profile after the first point."""
        if self.anchor is None or self.active_kind is None:
            return
        self.viewport.show_profile(self._profile((x, y)), preview=True)

    def cancel(self) -> None:
        """Cancel the active drawing tool and its preview."""
        self.active_kind = None
        self.anchor = None
        self.viewport.set_sketch_interaction(False)
        self.viewport.clear_preview()
        self.on_changed()

    def _commit_profile(self, point: tuple[float, float]) -> None:
        profile = self._profile(point)
        result = self.document.set_profile(profile)
        if result.is_success:
            self.viewport.show_profile(profile)
        self.cancel()

    def _profile(self, point: tuple[float, float]) -> SketchProfile:
        return SketchProfile(self.active_kind, self.anchor, point)

