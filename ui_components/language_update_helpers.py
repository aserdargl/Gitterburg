from __future__ import annotations

from typing import Any

from services.model_service_constants import CORE_LAYERS_MODE


TEXTURE_STUDIO_MODE = "Texture Studio"
TEXTURE_STUDIO_BUTTON_LABELS = {
    "mode_single": ("Single", "Tekil"),
    "mode_brush": ("Brush", "Fircasi"),
    "mode_surface": ("Surface", "Yuzey"),
    "mode_solid": ("Solid", "Kati"),
    "import_btn": ("Import", "Ice Aktar"),
    "undo_btn": ("Undo", "Geri Al"),
    "redo_btn": ("Redo", "Yinele"),
    "clear_btn": ("Clear", "Temizle"),
    "subdivide_btn": ("Subdivide", "Subdivide"),
    "load_image": ("Load Image", "Gorsel Yukle"),
}
TEXTURE_STUDIO_PATTERN_ITEMS = {
    False: ["Perlin Noise", "Striped Wave", "Brick Pattern", "Custom Image..."],
    True: ["Perlin Gurultusu", "Cizgili Dalga", "Tugla Deseni", "Ozel Gorsel..."],
}
TEXTURE_STUDIO_PROJECTION_ITEMS = {
    False: ["Triplanar (Recommended)", "3D Volume Coordinate", "Z-Axis Projection", "Y-Axis Projection", "X-Axis Projection"],
    True: ["Triplanar (Onerilen)", "3B Hacim Koordinati", "Z-Ekseni Projeksiyonu", "Y-Ekseni Projeksiyonu", "X-Ekseni Projeksiyonu"],
}


def apply_sequential_region_language(app: Any, ui: dict[str, str], field_labels: dict[str, str], is_tr: bool) -> None:
    """Apply language labels to hybrid and fusion sequential region widgets."""
    for group_name in _sequential_group_names(app):
        _apply_region_group_language(app, group_name, ui, field_labels, is_tr)


def apply_texture_studio_language(app: Any, is_tr: bool) -> None:
    """Apply language labels to Texture Studio controls."""
    if TEXTURE_STUDIO_MODE not in app.page_meta:
        return
    app.page_meta[TEXTURE_STUDIO_MODE]["title"].setText("Doku Studyosu" if is_tr else "Texture Studio")
    _apply_texture_button_labels(app, is_tr)
    _replace_combo_items(app.inputs.get(f"{TEXTURE_STUDIO_MODE}_pattern"), TEXTURE_STUDIO_PATTERN_ITEMS[is_tr])
    _replace_combo_items(app.inputs.get(f"{TEXTURE_STUDIO_MODE}_projection"), TEXTURE_STUDIO_PROJECTION_ITEMS[is_tr])


def apply_mode_page_language(app: Any, ui: dict[str, str], section_titles: dict[str, str]) -> None:
    """Apply language labels to mode pages and twist controls."""
    for mode in app.all_modes:
        _apply_single_mode_page_language(app, mode, ui, section_titles)
    for mode in getattr(app, "twist_controls", {}).keys():
        app.page_builder._update_twist_ui_for_mode(mode)


def _sequential_group_names(app: Any) -> list[str]:
    groups = ["hybrid_region_widgets"]
    groups.extend(
        app._sequential_mode_state(mode)["structure_widgets_attr"]
        for mode in app.all_modes
        if app._is_fusion_mode(mode) or mode == CORE_LAYERS_MODE
    )
    return groups


def _apply_region_group_language(
    app: Any,
    group_name: str,
    ui: dict[str, str],
    field_labels: dict[str, str],
    is_tr: bool,
) -> None:
    for index, region in enumerate(getattr(app, group_name, []), start=1):
        _apply_region_name_language(region, group_name, index, is_tr)
        _apply_region_custom_label(region, group_name, ui, field_labels)


def _apply_region_name_language(region: dict[str, Any], group_name: str, index: int, is_tr: bool) -> None:
    current_name = region["name"].text().strip()
    default_en, default_tr = _region_default_names(group_name, index)
    old_defaults = {default_en, default_tr, f"Structure {index}", f"Yapi {index}"}
    if not current_name or current_name in old_defaults:
        region["name"].setText(default_tr if is_tr else default_en)


def _apply_region_custom_label(
    region: dict[str, Any],
    group_name: str,
    ui: dict[str, str],
    field_labels: dict[str, str],
) -> None:
    if group_name == "hybrid_region_widgets":
        region["custom"].setText(ui.get("equation_toggle", "Equation"))
        return
    region["custom"].setText(field_labels.get("Custom Eq.", "Custom Eq."))


def _region_default_names(group_name: str, index: int) -> tuple[str, str]:
    if group_name == "hybrid_region_widgets":
        return f"S{index}", f"S{index}"
    return f"Structure {index}", f"Yapi {index}"


def _apply_texture_button_labels(app: Any, is_tr: bool) -> None:
    for key, labels in TEXTURE_STUDIO_BUTTON_LABELS.items():
        button = app.inputs.get(f"{TEXTURE_STUDIO_MODE}_{key}")
        if button:
            button.setText(labels[1] if is_tr else labels[0])


def _replace_combo_items(combo: Any, labels: list[str]) -> None:
    if not combo:
        return
    current_index = combo.currentIndex()
    combo.blockSignals(True)
    combo.clear()
    combo.addItems(labels)
    combo.setCurrentIndex(current_index)
    combo.blockSignals(False)


def _apply_single_mode_page_language(app: Any, mode: str, ui: dict[str, str], section_titles: dict[str, str]) -> None:
    meta = app.page_meta.get(mode)
    if meta is None:
        return
    _apply_mode_subtitle_language(app, mode, meta)
    _apply_custom_editor_language(meta, ui)
    _apply_section_title_language(meta, section_titles)


def _apply_mode_subtitle_language(app: Any, mode: str, meta: dict[str, Any]) -> None:
    subtitle = meta.get("subtitle")
    if subtitle is not None:
        subtitle.setText(app.page_builder._subtitle_for_mode(mode))


def _apply_custom_editor_language(meta: dict[str, Any], ui: dict[str, str]) -> None:
    if "custom_toggle" not in meta:
        return
    meta["custom_toggle"].setText(ui.get("equation_toggle", "Equation"))
    meta["custom_editor"].setPlaceholderText(ui["custom_placeholder"])


def _apply_section_title_language(meta: dict[str, Any], section_titles: dict[str, str]) -> None:
    for section_key, group in meta.get("section_titles", {}).items():
        if group is not None and section_key in section_titles and hasattr(group, "setTitle"):
            group.setTitle(section_titles[section_key])
