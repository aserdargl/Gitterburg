"""Embedded-mode state handling for the Multiple workspace."""

from __future__ import annotations

from copy import deepcopy

from services.model_service_constants import DENSITY_CONTROL_MODE, FIELD_THICKNESS_KEY, THICKNESS_CONTROL_MODE_KEY
from services.multiple_design_constants import (
    MULTIPLE_DEFAULT_DENSITY,
    MULTIPLE_EMBEDDED_SEQUENTIAL_STATE_KEY,
    MULTIPLE_SAMPLE_MODE_INPUTS_KEY,
    MULTIPLE_SAMPLE_OPERATION_CHAIN_KEY,
    MULTIPLE_SAMPLE_VARIANT_KEY,
    MULTIPLE_SAMPLE_VARIANT_NORMAL,
    MULTIPLE_SAMPLE_VARIANTS,
)
from ui_components.mode_value_collectors import STRUCTURE_DENSITY_PROPERTY


class MultipleEmbeddedStateMixin:
    """Persist and restore embedded variant state for Multiple samples."""

    def _selected_multiple_chain(self) -> list[str]:
        chain = getattr(self.app, "multiple_operation_chain", [])
        if not isinstance(chain, list):
            return []
        return [str(item) for item in chain if str(item) in MULTIPLE_SAMPLE_VARIANTS]

    def _load_multiple_variant_values(self, sample: dict) -> None:
        self.app.multiple_selected_variant = str(sample.get(MULTIPLE_SAMPLE_VARIANT_KEY, MULTIPLE_SAMPLE_VARIANT_NORMAL))
        self.app.multiple_operation_chain = self._sample_operation_chain(sample)
        self._restore_embedded_mode_values(sample)
        self._sync_multiple_variant_panels()

    def _sample_operation_chain(self, sample: dict) -> list[str]:
        chain = sample.get(MULTIPLE_SAMPLE_OPERATION_CHAIN_KEY)
        if isinstance(chain, list):
            return [str(item) for item in chain if str(item) in MULTIPLE_SAMPLE_VARIANTS]
        variant = str(sample.get(MULTIPLE_SAMPLE_VARIANT_KEY, MULTIPLE_SAMPLE_VARIANT_NORMAL))
        return [variant] if variant in MULTIPLE_SAMPLE_VARIANTS else []

    def _restore_embedded_mode_values(self, sample: dict) -> None:
        variant = self._selected_multiple_variant()
        values = sample.get(MULTIPLE_SAMPLE_MODE_INPUTS_KEY, {})
        if not isinstance(values, dict):
            return
        for mode in MULTIPLE_SAMPLE_VARIANTS:
            inputs = self._embedded_inputs_for_variant(values, mode, variant)
            if inputs:
                self._write_embedded_inputs(mode, inputs)

    def _embedded_mode_values(self, mode: str) -> dict:
        self._ensure_multiple_variant_loaded(mode)
        context = getattr(self.app, "multiple_variant_contexts", {}).get(mode, {})
        proxy = context.get("app")
        if proxy is None:
            return {}
        collector = getattr(type(self.app), "_collect_mode_values")
        return dict(collector(proxy, mode))

    def _embedded_mode_values_by_chain(self, chain: list[str]) -> dict:
        return {mode: self._embedded_mode_values(mode) for mode in chain if mode in MULTIPLE_SAMPLE_VARIANTS}

    def _embedded_mode_inputs(self, mode: str) -> dict:
        context = getattr(self.app, "multiple_variant_contexts", {}).get(mode, {})
        if not self._multiple_variant_context_loaded(context):
            pending = getattr(self.app, "multiple_variant_pending_inputs", {}).get(mode, {})
            return deepcopy(pending) if isinstance(pending, dict) else {}
        proxy = context.get("app")
        if proxy is None:
            return {}
        values = proxy.snapshot_inputs()
        state = self._embedded_sequential_state(context, mode)
        if state:
            values[MULTIPLE_EMBEDDED_SEQUENTIAL_STATE_KEY] = state
        return values

    def _embedded_sequential_state(self, context: dict, mode: str) -> dict:
        if not self._is_embedded_sequential_mode(context, mode):
            return {}
        builder = context.get("builder")
        capture = getattr(builder, "_capture_sequential_state", None)
        if capture is None:
            return {}
        structures, merges = capture(mode)
        if not structures and not merges:
            return {}
        return {"region_count": len(structures), "regions": structures, "merge_regions": merges}

    def _is_embedded_sequential_mode(self, context: dict, mode: str) -> bool:
        if mode == "Hybrid":
            return True
        builder = context.get("builder")
        is_fusion = getattr(builder, "_is_fusion_mode", None)
        return bool(callable(is_fusion) and is_fusion(mode))

    def _embedded_mode_inputs_by_variant(self) -> dict:
        return {
            mode: self._embedded_mode_inputs(mode)
            for mode in MULTIPLE_SAMPLE_VARIANTS
            if mode in getattr(self.app, "multiple_variant_contexts", {})
        }

    def _restore_multiple_embedded_inputs(self, values: dict) -> None:
        for mode, inputs in values.items():
            if isinstance(inputs, dict):
                self._write_embedded_inputs(mode, inputs)

    def _embedded_inputs_for_variant(self, values: dict, mode: str, selected: str) -> dict:
        mode_values = values.get(mode)
        if isinstance(mode_values, dict):
            return mode_values
        if mode == selected and self._looks_like_legacy_embedded_inputs(values):
            return values
        return {}

    @staticmethod
    def _looks_like_legacy_embedded_inputs(values: dict) -> bool:
        return not any(key in MULTIPLE_SAMPLE_VARIANTS for key in values)

    def _write_embedded_inputs(self, mode: str, values: dict) -> None:
        context = getattr(self.app, "multiple_variant_contexts", {}).get(mode, {})
        if not self._multiple_variant_context_loaded(context):
            pending = getattr(self.app, "multiple_variant_pending_inputs", None)
            if isinstance(pending, dict):
                pending[mode] = deepcopy(values)
            return
        proxy = context.get("app")
        if proxy is not None:
            proxy.write_inputs(values)
            self._restore_embedded_sequential_state(context, mode, values)

    def _restore_embedded_sequential_state(self, context: dict, mode: str, values: dict) -> None:
        if not self._is_embedded_sequential_mode(context, mode):
            return
        state = values.get(MULTIPLE_EMBEDDED_SEQUENTIAL_STATE_KEY)
        if not isinstance(state, dict):
            return
        builder = context.get("builder")
        proxy = context.get("app")
        if builder is None or proxy is None:
            return
        self._rebuild_embedded_sequential_widgets(builder, proxy, mode, state)
        self._apply_embedded_sequential_widgets(builder, mode, state)

    def _rebuild_embedded_sequential_widgets(self, builder, proxy, mode: str, state: dict) -> None:
        count = self._embedded_sequential_count(state)
        builder._rebuild_sequential_regions(mode, count)
        count_attr = builder._sequential_mode_state(mode)["count_input_attr"]
        count_input = getattr(proxy, count_attr, None)
        if count_input is not None:
            proxy._write_widget(count_input, count)

    @staticmethod
    def _embedded_sequential_count(state: dict) -> int:
        regions = state.get("regions", [])
        return max(2, int(state.get("region_count", len(regions) or 3)))

    def _apply_embedded_sequential_widgets(self, builder, mode: str, state: dict) -> None:
        attrs = builder._sequential_mode_state(mode)
        structures = getattr(builder.app, attrs["structure_widgets_attr"], [])
        merges = getattr(builder.app, attrs["merge_widgets_attr"], [])
        self._apply_embedded_structure_states(builder.app, structures, state)
        self._apply_embedded_merge_states(builder.app, merges, state)
        builder._refresh_sequential_ui(mode)

    def _apply_embedded_structure_states(self, proxy, widgets: list, state: dict) -> None:
        for index, region_state in enumerate(state.get("regions", [])):
            if index < len(widgets):
                self._apply_embedded_structure_state(proxy, widgets[index], region_state, index)

    def _apply_embedded_merge_states(self, proxy, widgets: list, state: dict) -> None:
        for index, merge_state in enumerate(state.get("merge_regions", [])):
            if index < len(widgets):
                self._apply_embedded_merge_state(proxy, widgets[index], merge_state)

    def _apply_embedded_structure_state(self, proxy, widget: dict, state: dict, index: int) -> None:
        proxy._write_widget(widget["name"], state.get("name", f"S{index + 1}"))
        proxy._write_widget(widget["family"], self._family_label(state.get("family", "tpms")))
        proxy._write_widget(widget["tpms"], state.get("tpms"))
        proxy._write_widget(widget["custom"], state.get("custom_enabled"))
        proxy._write_widget(widget["eq"], state.get("custom_equation", ""))
        self._apply_embedded_structure_density_state(proxy, widget, state)
        proxy._write_widget(widget.get("cell"), state.get("cell"))
        self._apply_embedded_structure_color(widget, state)

    def _apply_embedded_structure_density_state(self, proxy, widget: dict, state: dict) -> None:
        field = widget.get("density")
        use_density = str(state.get(THICKNESS_CONTROL_MODE_KEY, DENSITY_CONTROL_MODE)) == DENSITY_CONTROL_MODE
        density = state.get("density", MULTIPLE_DEFAULT_DENSITY)
        thickness = state.get(FIELD_THICKNESS_KEY)
        if field is not None:
            field.setProperty(STRUCTURE_DENSITY_PROPERTY, str(density))
            field.setProperty(FIELD_THICKNESS_KEY, "" if thickness is None else str(thickness))
        proxy._write_widget(widget.get("density_mode"), use_density)
        proxy._write_widget(field, density if use_density else thickness)

    def _apply_embedded_structure_color(self, widget: dict, state: dict) -> None:
        color = state.get("color")
        chip = widget.get("color_chip")
        styler = widget.get("color_chip_style")
        if isinstance(color, str) and chip is not None and styler is not None:
            chip.setProperty("structure_color", color)
            chip.setStyleSheet(styler(color))

    def _apply_embedded_merge_state(self, proxy, widget: dict, state: dict) -> None:
        proxy._write_widget(widget["method"], state.get("method_display", state.get("method")))
        proxy._write_widget(widget.get("boundary_position"), state.get("boundary_position"))
        proxy._write_widget(widget.get("interphase_enabled"), state.get("interphase_enabled"))
        proxy._write_widget(widget.get("interphase_thickness"), state.get("interphase_thickness"))
        proxy._write_widget(widget.get("interphase_family"), state.get("interphase_family"))
        proxy._write_widget(widget.get("interphase_structure"), state.get("interphase_structure"))
        proxy._write_widget(widget.get("interphase_cell"), state.get("interphase_cell"))
        proxy._write_widget(widget.get("interphase_density"), state.get("interphase_density"))
        for key, value in state.get("parameters", {}).items():
            proxy._write_widget(widget.get("param_widgets", {}).get(key), value)

