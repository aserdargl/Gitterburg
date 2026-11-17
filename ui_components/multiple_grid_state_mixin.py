"""Grid-origin and persistence helpers for the Multiple workspace."""

from __future__ import annotations

from constants import TRUSS_LATTICE_LABEL
from services.multiple_design_constants import (
    MULTIPLE_DEFAULT_SPACING_MM,
    MULTIPLE_FAMILY_LATTICE,
    MULTIPLE_FAMILY_POROUS,
    MULTIPLE_FAMILY_TPMS,
    MULTIPLE_ORIGIN_MATCH_TOLERANCE,
    MULTIPLE_SAMPLE_MESH_KEY,
    MULTIPLE_SAMPLE_SPACING_KEY,
    MULTIPLE_SAMPLE_ORIGIN_AUTO,
    MULTIPLE_SAMPLE_ORIGIN_MANUAL,
    MULTIPLE_SAMPLE_ORIGIN_MODE_KEY,
    MULTIPLE_SAMPLE_ORIGIN_X_KEY,
    MULTIPLE_SAMPLE_ORIGIN_Y_KEY,
    MULTIPLE_SAMPLE_ORIGIN_Z_KEY,
    MULTIPLE_SPACING_INPUT_KEY,
)
from services.multiple_workspace_state import (
    default_color,
    default_origin,
    default_sample,
    grid_position,
    inferred_origin_mode,
    origin_cell,
)


_LEFT_PANEL_RESTORED_MULTIPLE_ATTR = "_left_panel_restored_multiple_state"


class MultipleGridStateMixin:
    """Own grid placement, shared geometry, and saved-state binding."""

    def _sync_pending_multiple_spacing(self) -> None:
        pending = self._pending_multiple_state()
        if pending:
            spacing = self._pending_multiple_spacing()
            self.app.multiple_sample_spacing = spacing
            self._write_pending_multiple_spacing_widget(spacing)

    def _write_pending_multiple_spacing_widget(self, spacing: float) -> None:
        widget = getattr(self.app, "inputs", {}).get(MULTIPLE_SPACING_INPUT_KEY)
        if widget is not None and hasattr(widget, "setText"):
            if hasattr(widget, "blockSignals"):
                widget.blockSignals(True)
            widget.setText(str(spacing))
            if hasattr(widget, "blockSignals"):
                widget.blockSignals(False)

    def _pending_multiple_spacing(self) -> float:
        state = self._pending_multiple_state()
        try:
            return float(state.get(MULTIPLE_SAMPLE_SPACING_KEY, MULTIPLE_DEFAULT_SPACING_MM))
        except (TypeError, ValueError):
            return float(MULTIPLE_DEFAULT_SPACING_MM)

    def _pending_multiple_state(self) -> dict:
        state = getattr(self.app, _LEFT_PANEL_RESTORED_MULTIPLE_ATTR, {})
        return state if isinstance(state, dict) else {}

    def _default_multiple_sample(self, index: int) -> dict:
        return default_sample(index, self._default_multiple_origin(index))

    def _default_color(self, index: int) -> str:
        return default_color(index)

    def _apply_default_multiple_origins(self) -> None:
        for index, sample in enumerate(self.app.multiple_samples):
            if self._is_auto_multiple_origin(sample):
                sample.update(self._default_multiple_origin(index))

    def _default_multiple_origin(self, index: int) -> dict[str, float]:
        return default_origin(
            index,
            getattr(self.app, "multiple_grid_x", 1),
            getattr(self.app, "multiple_grid_y", 1),
            getattr(self.app, "multiple_samples", []) or [],
            self._multiple_spacing_value(),
        )

    def _multiple_grid_position(self, index: int) -> tuple[int, int, int]:
        return grid_position(
            index,
            getattr(self.app, "multiple_grid_x", 1),
            getattr(self.app, "multiple_grid_y", 1),
        )
    def _multiple_origin_cell(self) -> tuple[float, float, float]:
        return origin_cell(
            getattr(self.app, "multiple_samples", []) or [],
            self._multiple_spacing_value(),
        )

    def _multiple_spacing_value(self) -> float:
        if MULTIPLE_SPACING_INPUT_KEY in getattr(self.app, "inputs", {}):
            spacing = float(self.app.get_val(MULTIPLE_SPACING_INPUT_KEY))
            self.app.multiple_sample_spacing = spacing
            return spacing
        return self._initial_multiple_spacing_value()

    def _initial_multiple_spacing_value(self) -> float:
        try:
            return float(getattr(self.app, "multiple_sample_spacing", MULTIPLE_DEFAULT_SPACING_MM))
        except (TypeError, ValueError):
            return float(MULTIPLE_DEFAULT_SPACING_MM)

    def _connect_multiple_origin_controls(self) -> None:
        for key in ("Multiple_origin_x", "Multiple_origin_y", "Multiple_origin_z"):
            widget = self.app.inputs.get(key)
            if widget is not None and hasattr(widget, "editingFinished"):
                widget.editingFinished.connect(self._mark_multiple_origin_manual)

    def _connect_multiple_spacing_control(self) -> None:
        widget = self.app.inputs.get(MULTIPLE_SPACING_INPUT_KEY)
        if widget is not None and hasattr(widget, "textChanged"):
            widget.textChanged.connect(self._on_multiple_spacing_text_changed)
        if widget is not None and hasattr(widget, "editingFinished"):
            widget.editingFinished.connect(self._on_multiple_spacing_changed)

    def _connect_multiple_shared_geometry_controls(self, keys: tuple[str, ...] | None = None) -> None:
        for key in keys or self._shared_multiple_geometry_input_keys():
            widget = self.app.inputs.get(key)
            if widget is not None and hasattr(widget, "editingFinished"):
                widget.editingFinished.connect(self._on_multiple_shared_geometry_changed)

    def _mark_multiple_origin_manual(self) -> None:
        sample = self.app.multiple_samples[self.app.multiple_selected_index]
        sample[MULTIPLE_SAMPLE_ORIGIN_MODE_KEY] = MULTIPLE_SAMPLE_ORIGIN_MANUAL

    def _on_multiple_spacing_changed(self) -> None:
        self._store_selected_multiple_sample()
        self.app.multiple_sample_spacing = self._multiple_spacing_value()
        self._apply_default_multiple_origins()
        self._load_multiple_sample(self.app.multiple_selected_index)
        self._refresh_multiple_preview()
        self._schedule_multiple_state_save()

    def _on_multiple_spacing_text_changed(self, text: str) -> None:
        try:
            self.app.multiple_sample_spacing = float(text)
        except (TypeError, ValueError):
            return
        self._schedule_multiple_state_save()

    def _selected_origin_mode(self, existing: dict) -> str:
        return str(existing.get(MULTIPLE_SAMPLE_ORIGIN_MODE_KEY, MULTIPLE_SAMPLE_ORIGIN_AUTO))

    def _is_auto_multiple_origin(self, sample: dict) -> bool:
        return sample.get(MULTIPLE_SAMPLE_ORIGIN_MODE_KEY) == MULTIPLE_SAMPLE_ORIGIN_AUTO

    def _normalize_multiple_origin_modes(self) -> None:
        for index, sample in enumerate(getattr(self.app, "multiple_samples", []) or []):
            if MULTIPLE_SAMPLE_ORIGIN_MODE_KEY in sample:
                continue
            sample[MULTIPLE_SAMPLE_ORIGIN_MODE_KEY] = self._inferred_origin_mode(sample, index)

    def _inferred_origin_mode(self, sample: dict, index: int) -> str:
        return inferred_origin_mode(sample, self._default_multiple_origin(index))

    def _origin_matches(self, sample: dict, expected: dict[str, float]) -> bool:
        for key, expected_value in expected.items():
            delta = abs(self._sample_float(sample, key, expected_value) - expected_value)
            if delta > MULTIPLE_ORIGIN_MATCH_TOLERANCE:
                return False
        return True

    def _sample_float(self, sample: dict, key: str, default: float) -> float:
        return float(sample.get(key, default) or default)

    def _multiple_numeric_keys(self) -> dict[str, str]:
        return {
            "Multiple_density": "density",
            "Multiple_cell": "cell",
            "Multiple_lx": "length",
            "Multiple_ly": "width",
            "Multiple_lz": "height",
            "Multiple_origin_x": MULTIPLE_SAMPLE_ORIGIN_X_KEY,
            "Multiple_origin_y": MULTIPLE_SAMPLE_ORIGIN_Y_KEY,
            "Multiple_origin_z": MULTIPLE_SAMPLE_ORIGIN_Z_KEY,
            "Multiple_mesh": MULTIPLE_SAMPLE_MESH_KEY,
            "Multiple_seed_count": "seed_count",
            "Multiple_random_seed": "random_seed",
            "Multiple_smoothing_sigma": "smoothing_sigma",
        }

    @staticmethod
    def _shared_multiple_geometry_input_keys() -> tuple[str, ...]:
        return (
            "Multiple_density",
            "Multiple_cell",
            "Multiple_lx",
            "Multiple_ly",
            "Multiple_lz",
        )

    def _family_key(self, label: str) -> str:
        if label == TRUSS_LATTICE_LABEL:
            return MULTIPLE_FAMILY_LATTICE
        if label == "Porous":
            return MULTIPLE_FAMILY_POROUS
        return MULTIPLE_FAMILY_TPMS

    def _family_label(self, key: str) -> str:
        if key == MULTIPLE_FAMILY_LATTICE:
            return TRUSS_LATTICE_LABEL
        if key == MULTIPLE_FAMILY_POROUS:
            return "Porous"
        return "TPMS"

    def _main_tab_for_multiple_family(self) -> str:
        family = self._family_key(self._multiple_family_combo().currentText())
        if family == MULTIPLE_FAMILY_LATTICE:
            return "lattice"
        return "tpms"

    def _bind_multiple_state_save_widgets(self, widgets) -> None:
        binder = getattr(self.app, "_bind_left_panel_state_save_widget", None)
        if binder is None:
            return
        for widget in widgets:
            binder(widget)

    def _schedule_multiple_state_save(self) -> None:
        scheduler = getattr(self.app, "_schedule_left_panel_state_save", None)
        if scheduler is not None:
            scheduler()

