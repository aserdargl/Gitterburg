"""Shared architectural pattern controls and viewport preview rendering."""

from PySide6.QtGui import QColor

from services.responsiveness_constants import ADVANCED_BRICK_PREVIEW_STATUS, ADVANCED_BRICK_PREVIEW_TASK_ID


class AdvancedBrickPreviewMixin:
    def _advanced_brick_definition(self):
        """Read the immutable parameter definition for proxy and bake."""
        from services.texture.advanced_brick_pattern_definition import AdvancedBrickPattern
        from services.texture.surface_style_catalog import TEXTURE_PATTERN_PREFIX
        names = ("brick_width", "brick_height", "joint_width", "relief_depth")
        values = [self.inputs[f"{TEXTURE_PATTERN_PREFIX}_{name}"].value() for name in names]
        joint_enabled = self.inputs.get(f"{TEXTURE_PATTERN_PREFIX}_joint_enabled")
        if joint_enabled is not None and not joint_enabled.isChecked():
            values[2] = 0.0
        from services.texture.architectural_patterns import ARCHITECTURAL_LABELS
        selector = self.inputs.get(f"{TEXTURE_PATTERN_PREFIX}_coating_shape")
        label = selector.currentText() if selector is not None else "Brick"
        kind = next((key for key, value in ARCHITECTURAL_LABELS.items() if value == label), "brick")
        return AdvancedBrickPattern(*values, kind=kind)

    def _advanced_brick_alignment_definition(self):
        """Return the globally anchored direction definition for the brick grid."""
        from services.texture.advanced_brick_pattern_definition import AdvancedBrickAlignment
        from services.texture.surface_style_catalog import TEXTURE_PATTERN_PREFIX
        angle = self.inputs.get(f"{TEXTURE_PATTERN_PREFIX}_grid_angle")
        return AdvancedBrickAlignment(angle.value() if angle is not None else 0.0)

    def choose_advanced_brick_color(self) -> None:
        """Choose the viewport color used by advanced brick relief cells."""
        from PySide6.QtWidgets import QColorDialog

        selected = QColorDialog.getColor(QColor(self._advanced_brick_color()), self, "Brick Color")
        if not selected.isValid():
            return
        self.advanced_brick_color = selected.name()
        self._sync_advanced_brick_color_button()
        self._refresh_advanced_brick_color()

    def _advanced_brick_color(self) -> str:
        """Return the current advanced brick viewport color."""
        from services.texture.advanced_brick_visual_constants import ADVANCED_BRICK_COLOR_DEFAULT

        return str(getattr(self, "advanced_brick_color", ADVANCED_BRICK_COLOR_DEFAULT))

    def _sync_advanced_brick_color_button(self) -> None:
        """Update the compact color selector swatch."""
        from ui_components.button_styles import material_color_button_style

        from services.texture.surface_style_catalog import TEXTURE_PATTERN_PREFIX
        button = self.inputs.get(f"{TEXTURE_PATTERN_PREFIX}_color_btn")
        if button is not None:
            button.setStyleSheet(material_color_button_style(self._advanced_brick_color()))

    def _refresh_advanced_brick_color(self) -> None:
        """Refresh an active texture preview or applied brick viewport color."""
        overlays = getattr(self, "_brick_pattern_preview", None)
        if overlays:
            self.preview_advanced_brick_pattern()
            return
        self.apply_render_settings(reset_camera=False)

    def _show_brick_pattern_preview(self, patches) -> None:
        """Render procedural brick shading over existing selected triangles."""
        self._clear_brick_pattern_preview()
        if not patches or self.plotter is None:
            return
        texture = self._advanced_brick_preview_texture() if patches[0].texture_bounds is None else None
        overlays = [self._create_brick_texture_overlay(patch, texture if patch.texture_bounds is None
                    else self._advanced_brick_preview_texture(patch.texture_bounds)) for patch in patches]
        self._brick_pattern_preview = overlays
        for overlay in overlays:
            self.plotter.add(overlay)
        self.plotter.render()

    def _advanced_brick_preview_texture(self, bounds=None):
        """Build the current colorized procedural brick image."""
        from services.texture.advanced_brick_visual_texture import build_advanced_brick_visual_texture

        return build_advanced_brick_visual_texture(self._advanced_brick_definition(), self._brick_preview_color(), bounds)

    @staticmethod
    def _create_brick_texture_overlay(patch, texture):
        """Create one non-pickable texture actor without new brick topology."""
        import vedo

        from services.texture.advanced_brick_visual_constants import ADVANCED_BRICK_TEXTURE_ALPHA
        overlay = vedo.Mesh(patch.surface)
        overlay.texture(texture, tcoords=patch.texture_coordinates, repeat=patch.texture_bounds is None)
        overlay.alpha(ADVANCED_BRICK_TEXTURE_ALPHA).pickable(False)
        overlay.mapper.SetResolveCoincidentTopologyToPolygonOffset()
        return overlay

    def _brick_preview_color(self) -> str:
        """Return the selected embedded Pattern color."""
        return self._advanced_brick_color()

    def _clear_brick_pattern_preview(self) -> None:
        """Remove the temporary Pattern overlay without changing the mesh."""
        overlays = getattr(self, "_brick_pattern_preview", None)
        if not overlays or self.plotter is None:
            return
        for overlay in overlays:
            self.plotter.remove(overlay)
        self._brick_pattern_preview = None
        self.plotter.render()

    def preview_advanced_brick_pattern(self) -> None:
        """Show a texture-only brick preview without generating brick geometry."""
        from ui_components.texture_coating_controls import pattern_uses_coating
        if pattern_uses_coating(self):
            self.preview_texture_operation()
            return
        context = self._advanced_brick_preview_context()
        if context is None:
            return
        payload, selected, pattern, alignment = context
        self._start_advanced_brick_preview(payload, selected, pattern, alignment)

    def _advanced_brick_preview_context(self):
        """Collect validated UI state for a worker-owned brick preview."""
        from services.advanced_brick_apply_log import log_advanced_brick_apply
        controller = getattr(self, "selection_controller", None)
        if controller is None or not controller.selected_face_indices or self.current_mesh is None:
            log_advanced_brick_apply("UI visual preview rejected: no selected surface")
            self.status.setText("Select surface faces before previewing the architectural pattern.")
            return None
        payload = self._texture_mesh_payload(self.current_mesh)
        selected = set(controller.selected_face_indices)
        pattern = self._advanced_brick_definition()
        alignment = self._advanced_brick_alignment_definition()
        return payload, selected, pattern, alignment

    def _start_advanced_brick_preview(self, payload, selected, pattern, alignment) -> None:
        """Dispatch procedural brick preview preparation."""
        self._start_background_task(
            ADVANCED_BRICK_PREVIEW_TASK_ID,
            ADVANCED_BRICK_PREVIEW_STATUS,
            lambda: self._build_advanced_brick_preview(payload, selected, pattern, alignment),
            self._commit_advanced_brick_preview,
            self._handle_advanced_brick_preview_failed,
        )

    def set_advanced_brick_angle(self, _value: float) -> None:
        """Discard an outdated preview after its in-plane rotation changes."""
        self._clear_brick_pattern_preview()
        self.status.setText("Grid angle changed. Preview the brick pattern again.")

    def rotate_advanced_brick_angle_quarter_turn(self, direction: int) -> None:
        """Rotate the advanced brick grid by one signed 90-degree step."""
        from services.texture.advanced_brick_pattern_definition import ADVANCED_BRICK_QUARTER_TURN, rotated_advanced_brick_angle

        from services.texture.surface_style_catalog import TEXTURE_PATTERN_PREFIX
        angle = self.inputs.get(f"{TEXTURE_PATTERN_PREFIX}_grid_angle")
        if angle is None:
            return
        angle.setValue(rotated_advanced_brick_angle(angle.value(), direction))
        self.status.setText(f"Grid rotated {direction * ADVANCED_BRICK_QUARTER_TURN:+.0f}\N{DEGREE SIGN}. Preview the brick pattern again.")
