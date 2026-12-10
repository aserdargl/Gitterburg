"""Pure catalog preparation for lazy inspector pages."""


def prepare_mode_page_data(family, mode=None):
    """Resolve catalog entries without accessing widgets or application state."""
    from services.structure_item_catalog import lattice_items, structure_items_for_family

    if mode in {"Texture Studio", "Pattern"}:
        from importlib import import_module

        # Import the selection libraries here; picker creation stays with Qt.
        import_module("services.texture.selection")
    if mode == "Texture Studio":
        prepare_texture_thumbnails()
    if mode == "Equation":
        from services.advanced_equation_notes import DEFAULT_ADVANCED_EQUATION, advanced_equation_summary

        return {"equation_summary": advanced_equation_summary(DEFAULT_ADVANCED_EQUATION)}
    if mode == "SLA":
        from PySide6.QtCore import QSettings
        from services.app_data_paths import app_data_file
        from services.sla_slicer import find_prusa_executable, load_bundled_sla_profiles

        settings = QSettings(str(app_data_file("sla_slicer.ini", create_parent=False)), QSettings.Format.IniFormat)
        executable = find_prusa_executable(settings.value("executable", "", str))
        return {"sla_printers": (executable, load_bundled_sla_profiles(executable) if executable else {})}
    items = lattice_items() if family == "lattice" else structure_items_for_family("tpms")
    return {"structure_items": items}


def prepare_texture_thumbnails():
    """Warm numerical thumbnail data in a worker; QPixmap creation stays in Qt."""
    from services.texture.effect_thumbnail import build_effect_thumbnail
    from services.texture.surface_style_catalog import TEXTURE_RELIEF_TYPES, TEXTURE_ROUGHNESS_TYPES

    for texture_type in (*TEXTURE_RELIEF_TYPES, *TEXTURE_ROUGHNESS_TYPES):
        build_effect_thumbnail(texture_type)
