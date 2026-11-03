from __future__ import annotations

from .inspector_sections import apply_inspector_section_language

from typing import Any

from services.model_service_constants import CORE_LAYERS_MODE
from services.texture.surface_style_catalog import TEXTURE_PROJECTION_LABELS, TEXTURE_PROJECTION_LABELS_TR


TEXTURE_STUDIO_MODE = "Texture Studio"
TEXTURE_STUDIO_BUTTON_LABELS = {
    "mode_brush": ("Brush", "Firca"),
    "mode_surface": ("Surface", "Yuzey"),
    "mode_object": ("Object", "Cisim"),
    "surface_angle": ("Edge Angle", "Kenar Acisi"),
    "import_btn": ("Import", "Ice Aktar"),
    "undo_btn": ("Undo", "Geri Al"),
    "redo_btn": ("Redo", "Yinele"),
    "clear_btn": ("Clear", "Temizle"),
    "subdivide_btn": ("Subdivide", "Subdivide"),
    "load_image": ("Load Image", "Gorsel Yukle"),
    "operation_relief": ("Relief", "Kabartma"),
    "operation_roughness": ("Roughness", "Puruzluluk"),
    "operation_equation": ("Equation", "Denklem"),
}
TEXTURE_STUDIO_PROJECTION_ITEMS = {
    False: list(TEXTURE_PROJECTION_LABELS),
    True: list(TEXTURE_PROJECTION_LABELS_TR),
}


def apply_sequential_region_language(app: Any, ui: dict[str, str], is_tr: bool) -> None:
    """Apply language labels to hybrid and fusion sequential region widgets."""
    for group_name in _sequential_group_names(app):
        _apply_region_group_language(app, group_name, is_tr)


def apply_texture_studio_language(app: Any, is_tr: bool) -> None:
    """Apply language labels to Texture Studio controls."""
    if TEXTURE_STUDIO_MODE not in app.page_meta:
        return
    app.page_meta[TEXTURE_STUDIO_MODE]["title"].setText("Doku Studyosu" if is_tr else "Texture Studio")
    _apply_texture_button_labels(app, is_tr)
    _replace_combo_items(app.inputs.get(f"{TEXTURE_STUDIO_MODE}_projection"), TEXTURE_STUDIO_PROJECTION_ITEMS[is_tr])
    for mode in (TEXTURE_STUDIO_MODE, "Pattern"):
        operation_tree = app.inputs.get(f"{mode}_operation_tree")
        if operation_tree is not None:
            operation_tree.set_language(is_tr)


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
    is_tr: bool,
) -> None:
    for index, region in enumerate(getattr(app, group_name, []), start=1):
        _apply_region_name_language(region, group_name, index, is_tr)


def _apply_region_name_language(region: dict[str, Any], group_name: str, index: int, is_tr: bool) -> None:
    current_name = region["name"].text().strip()
    default_en, default_tr = _region_default_names(group_name, index)
    old_defaults = {default_en, default_tr, f"Structure {index}", f"Yapi {index}"}
    if not current_name or current_name in old_defaults:
        region["name"].setText(default_tr if is_tr else default_en)


def _region_default_names(group_name: str, index: int) -> tuple[str, str]:
    if group_name == "hybrid_region_widgets":
        return f"S{index}", f"S{index}"
    return f"Structure {index}", f"Yapi {index}"


def _apply_texture_button_labels(app: Any, is_tr: bool) -> None:
    for key, labels in TEXTURE_STUDIO_BUTTON_LABELS.items():
        widget = app.inputs.get(f"{TEXTURE_STUDIO_MODE}_{key}")
        if widget is not None:
            _set_texture_widget_text(app, key, widget, labels[1] if is_tr else labels[0])


def _set_texture_widget_text(app: Any, key: str, widget: Any, text: str) -> None:
    """Set a Texture control or its registered field label text."""
    label = app.input_meta.get(f"{TEXTURE_STUDIO_MODE}_{key}", {}).get("label")
    (label or widget).setText(text)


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
    if mode in {"Texture Studio", "Pattern"}:
        apply_texture_workflow_titles(app, meta)
    apply_inspector_section_language(app, meta)


def apply_texture_workflow_titles(app: Any, meta: dict[str, Any]) -> None:
    """Keep Texture and Pattern headings consistent with their visible workflow."""
    from .texture_studio_constants import TEXTURE_WORKFLOW_SECTION_LABELS

    language_index = int(app.current_language == "TR")
    for key, group in meta.get("section_titles", {}).items():
        labels = TEXTURE_WORKFLOW_SECTION_LABELS.get(key)
        if labels is not None:
            if hasattr(group, "setTitle"):
                group.setTitle(labels[language_index])
            else:
                group.setText(labels[language_index])


def _apply_mode_subtitle_language(app: Any, mode: str, meta: dict[str, Any]) -> None:
    subtitle = meta.get("subtitle")
    if subtitle is not None:
        subtitle.setText(app.page_builder._subtitle_for_mode(mode))


def _apply_custom_editor_language(meta: dict[str, Any], ui: dict[str, str]) -> None:
    editor = meta.get("custom_editor")
    if editor is None:
        return
    editor.setPlaceholderText(ui["custom_placeholder"])


def _apply_section_title_language(meta: dict[str, Any], section_titles: dict[str, str]) -> None:
    for section_key, group in meta.get("section_titles", {}).items():
        if group is not None and section_key in section_titles and hasattr(group, "setTitle"):
            group.setTitle(section_titles[section_key])


def refresh_active_inspector_labels(owner, mode):
    """Refresh contextual text when the shared mode changes architecture family."""
    meta = owner.page_meta.get(mode)
    if meta is not None:
        _apply_mode_subtitle_language(owner, mode, meta)
        apply_inspector_section_language(owner, meta)
