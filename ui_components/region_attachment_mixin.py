"""Region Studio UI orchestration for adjacent region creation."""

from __future__ import annotations

from PySide6.QtWidgets import QDialog

from services.region_attachment import attach_region
from services.region_geometry_loader import region_geometry_bounds
from ui_components.region_attachment_dialog import (
    attachment_request,
    create_region_attachment_dialog,
)
from ui_components.message_dialogs import show_warning_box


class RegionAttachmentMixin:
    """Connect the Region Studio Add command to the attachment use case."""

    def _region_studio_open_attachment(self, parent_index: int) -> None:
        self._region_studio_sync_region_cards_only()
        parent = self._region_studio_attachment_parent(parent_index)
        if parent is None:
            return
        handle = create_region_attachment_dialog(self.app, self._region_studio_region_lengths(parent))
        if handle.dialog.exec() != QDialog.DialogCode.Accepted:
            return
        self._region_studio_commit_attachment(parent_index, handle)

    def _region_studio_attachment_parent(self, index: int):
        regions = self.app.region_studio_project.regions
        return regions[index] if 0 <= index < len(regions) else None

    @staticmethod
    def _region_studio_region_lengths(recipe) -> tuple[float, float, float]:
        minimum, maximum = region_geometry_bounds(recipe)
        return tuple(float(value) for value in maximum - minimum)

    def _region_studio_commit_attachment(self, parent_index: int, handle) -> None:
        result = attach_region(self.app.region_studio_project, parent_index, attachment_request(handle))
        if not result.is_success or result.value is None:
            show_warning_box(self.app, "Add Region", result.error or "Region could not be added.")
            return
        self._region_studio_attachment_added(result.value)

    def _region_studio_attachment_added(self, child) -> None:
        self._region_studio_refresh_table()
        self._region_contacts_refresh()
        self._region_studio_show_attachment_preview()
        message = f"Added {child.name} at {child.attachment.direction}."
        self.app.region_studio_status.setText(message)
        self.app.status.setText(message)

    def _region_studio_show_attachment_preview(self) -> None:
        from services.import_preview_mesh import load_region_import_preview

        preview = load_region_import_preview(self.app.region_studio_project.regions)
        self.app._show_imported_mesh(preview.mesh, reset_camera=True, overlay_info=preview.overlay_info)
