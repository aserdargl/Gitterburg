"""UI coordination for user-defined Render preset buttons."""

from __future__ import annotations

from uuid import uuid4

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QDialog,
    QGridLayout,
    QInputDialog,
    QMenu,
    QPushButton,
)

from constants import VEDO_COMPARE_BUTTON_HEIGHT, VEDO_COMPARE_BUTTON_WIDTH
from services.render_preset_constants import (
    BUILT_IN_RENDER_BACKGROUNDS,
    DEFAULT_RENDER_BACKGROUND,
    RENDER_PRESET_GRID_COLUMNS,
    RENDER_PRESET_MENU_RENAME,
    RENDER_PRESET_MENU_SETTINGS,
    RENDER_PRESET_NAME_MAX_LENGTH,
    RENDER_PRESET_NAME_PREFIX,
    RENDER_CONTROL_SLIDER_ATTRIBUTES,
    RENDER_CONTROL_SLIDER_DEFAULTS,
)
from services.render_preset_repository import RenderPresetRepository
from services.render_preset_state import RenderPresetCollection, RenderPresetState
from ui_components.render_preset_settings_dialog import RenderPresetSettingsDialog


class RenderPresetControlsMixin:
    """Owns Add, selection, rename, restore, and automatic preset saves."""

    def _initialize_render_presets(self, repository: RenderPresetRepository) -> None:
        self._render_preset_repository = repository
        result = repository.load()
        self._render_presets = result.value or RenderPresetCollection()
        self._render_preset_buttons: dict[str, QPushButton] = {}
        self._restoring_render_preset = False
        if not result.is_success:
            self._report_render_preset_error(result.error)

    def _add_render_preset_controls(
        self,
        grid: QGridLayout,
        start_index: int,
    ) -> None:
        self._render_preset_grid = grid
        self._render_preset_start_index = start_index
        self._add_render_preset_command()
        for preset in self._render_presets.presets:
            self._append_render_preset_button(preset)

    def _add_render_preset_command(self) -> None:
        button = QPushButton("Add")
        button.setFixedSize(VEDO_COMPARE_BUTTON_WIDTH, VEDO_COMPARE_BUTTON_HEIGHT)
        button.setStyleSheet(self._command_button_style())
        button.clicked.connect(self._add_render_preset)
        self._place_render_preset_control(button, 0)

    def _append_render_preset_button(self, preset: RenderPresetState) -> None:
        button = self._make_preset_button(preset.name, self._is_active_preset(preset))
        button.clicked.connect(lambda _, identifier=preset.identifier: self._select_render_preset(identifier))
        button.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        button.customContextMenuRequested.connect(
            lambda position, identifier=preset.identifier, source=button:
            self._show_render_preset_menu(identifier, source.mapToGlobal(position))
        )
        self._render_preset_buttons[preset.identifier] = button
        self._place_render_preset_button(button)

    def _place_render_preset_button(self, button: QPushButton) -> None:
        self._place_render_preset_control(button, len(self._render_preset_buttons))

    def _place_render_preset_control(self, button: QPushButton, offset: int) -> None:
        index = self._render_preset_start_index + offset
        row = index // RENDER_PRESET_GRID_COLUMNS
        column = index % RENDER_PRESET_GRID_COLUMNS
        self._render_preset_grid.addWidget(button, row, column)

    def _add_render_preset(self) -> None:
        identifier = uuid4().hex
        name = self._next_render_preset_name()
        preset = self._capture_render_preset(identifier, name)
        self._render_presets = self._render_presets.upsert(preset).activate(identifier)
        self._append_render_preset_button(preset)
        self._apply_render_preset(preset, render=False)
        self._sync_render_preset_buttons()
        self._persist_render_presets()

    def _select_render_preset(self, identifier: str) -> None:
        preset = self._render_presets.find(identifier)
        if preset is None:
            return
        self._render_presets = self._render_presets.activate(identifier)
        self._apply_render_preset(preset)
        self._sync_render_preset_buttons()
        self._persist_render_presets()

    def _rename_render_preset(self, identifier: str) -> None:
        preset = self._render_presets.find(identifier)
        if preset is None:
            return
        name, accepted = QInputDialog.getText(self, "Rename Render Preset", "Name:", text=preset.name)
        if not accepted or not name.strip():
            return
        renamed = preset.renamed(self._unique_render_preset_name(name.strip(), identifier))
        self._render_presets = self._render_presets.upsert(renamed)
        self._render_preset_buttons[identifier].setText(renamed.name)
        self._persist_render_presets()

    def _show_render_preset_menu(self, identifier: str, global_position) -> None:
        menu = QMenu(self)
        settings = menu.addAction(RENDER_PRESET_MENU_SETTINGS)
        rename = menu.addAction(RENDER_PRESET_MENU_RENAME)
        selected = menu.exec(global_position)
        if selected == settings:
            self._edit_render_preset(identifier)
        elif selected == rename:
            self._rename_render_preset(identifier)

    def _edit_render_preset(self, identifier: str) -> None:
        preset = self._render_presets.find(identifier)
        if preset is None:
            return
        dialog = RenderPresetSettingsDialog(preset, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        updated = preset.configured(*dialog.values())
        self._render_presets = self._render_presets.upsert(updated).activate(identifier)
        self._apply_render_preset(updated)
        self._persist_render_presets()

    def _restore_active_render_preset(self) -> None:
        identifier = self._render_presets.active_identifier
        preset = self._render_presets.find(identifier) if identifier else None
        if preset is not None:
            self._apply_render_preset(preset, render=False)
        self._sync_render_preset_buttons()

    def _apply_render_preset(self, preset: RenderPresetState, render: bool = True) -> None:
        self._restoring_render_preset = True
        self._custom_background_colors = (
            _hex_to_rgb(preset.bottom_color),
            _hex_to_rgb(preset.top_color),
        )
        self._sync_background_buttons()
        if render:
            self._full_refresh()
        self._restoring_render_preset = False

    def _save_active_render_preset(self) -> None:
        identifier = self._render_presets.active_identifier
        preset = self._render_presets.find(identifier) if identifier else None
        if preset is None or self._restoring_render_preset:
            return
        updated = self._capture_render_preset(identifier, preset.name)
        self._render_presets = self._render_presets.upsert(updated)
        self._persist_render_presets()

    def _capture_render_preset(self, identifier: str, name: str) -> RenderPresetState:
        return RenderPresetState(identifier, name, *_background_hex_colors(self))

    def _reset_render_controls(self) -> None:
        self._restoring_render_preset = True
        for key, attribute in RENDER_CONTROL_SLIDER_ATTRIBUTES.items():
            widget = getattr(self, attribute)
            widget.blockSignals(True)
            widget.setValue(RENDER_CONTROL_SLIDER_DEFAULTS[key])
            widget.blockSignals(False)
        self._bg_preset = DEFAULT_RENDER_BACKGROUND
        self._custom_background_colors = None
        self._set_default_render_toggles()
        self._sync_background_buttons()
        self._restoring_render_preset = False

    def _set_default_render_toggles(self) -> None:
        for widget, checked in (
            (self._cb_axes, False),
            (self._cb_planes, False),
            (self._cb_ortho, True),
        ):
            widget.blockSignals(True)
            widget.setChecked(checked)
            widget.blockSignals(False)

    def _sync_background_buttons(self) -> None:
        for name, button in self._bg_buttons.items():
            active = self._custom_background_colors is None and name == self._bg_preset
            button.setStyleSheet(self._bg_btn_style(active))

    def _current_background_colors(self):
        if self._custom_background_colors is not None:
            return self._custom_background_colors
        return BUILT_IN_RENDER_BACKGROUNDS.get(
            self._bg_preset,
            BUILT_IN_RENDER_BACKGROUNDS[DEFAULT_RENDER_BACKGROUND],
        )

    def _sync_render_preset_buttons(self) -> None:
        active = self._render_presets.active_identifier
        for identifier, button in self._render_preset_buttons.items():
            button.blockSignals(True)
            button.setChecked(identifier == active)
            button.blockSignals(False)

    def _persist_render_presets(self) -> None:
        result = self._render_preset_repository.save(self._render_presets)
        if not result.is_success:
            self._report_render_preset_error(result.error)

    def _next_render_preset_name(self) -> str:
        used = {preset.name for preset in self._render_presets.presets}
        index = 1
        while f"{RENDER_PRESET_NAME_PREFIX} {index}" in used:
            index += 1
        return f"{RENDER_PRESET_NAME_PREFIX} {index}"

    def _unique_render_preset_name(self, requested: str, identifier: str) -> str:
        base = requested[:RENDER_PRESET_NAME_MAX_LENGTH]
        used = {item.name for item in self._render_presets.presets if item.identifier != identifier}
        if base not in used:
            return base
        index = 2
        while f"{base} {index}" in used:
            index += 1
        return f"{base} {index}"[:RENDER_PRESET_NAME_MAX_LENGTH]

    def _is_active_preset(self, preset: RenderPresetState) -> bool:
        return preset.identifier == self._render_presets.active_identifier

    def _report_render_preset_error(self, error: str | None) -> None:
        status = getattr(self._owner, "status", None)
        if status is not None:
            status.setText(error or "Render preset persistence failed.")


def _background_hex_colors(owner) -> tuple[str, str]:
    bottom, top = owner._current_background_colors()
    return _rgb_to_hex(bottom), _rgb_to_hex(top)


def _rgb_to_hex(color) -> str:
    values = [max(0, min(255, round(float(channel) * 255))) for channel in color]
    return QColor(*values).name()


def _hex_to_rgb(color: str) -> tuple[float, float, float]:
    value = QColor(color)
    return value.redF(), value.greenF(), value.blueF()
