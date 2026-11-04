"""Pure catalog preparation for lazy inspector pages."""


def prepare_mode_page_data(family, mode=None):
    """Resolve catalog entries without accessing widgets or application state."""
    from services.structure_item_catalog import lattice_items, structure_items_for_family

    if mode == "Texture Studio":
        prepare_texture_thumbnails()
    items = lattice_items() if family == "lattice" else structure_items_for_family("tpms")
    return {"structure_items": items}


def prepare_texture_thumbnails():
    """Warm numerical thumbnail data in a worker; QPixmap creation stays in Qt."""
    from services.texture.effect_thumbnail import build_effect_thumbnail
    from services.texture.surface_style_catalog import TEXTURE_RELIEF_TYPES, TEXTURE_ROUGHNESS_TYPES

    for texture_type in (*TEXTURE_RELIEF_TYPES, *TEXTURE_ROUGHNESS_TYPES):
        build_effect_thumbnail(texture_type)
