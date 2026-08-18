"""Public lazy-export targets for the Texture service package."""


TEXTURE_PUBLIC_EXPORTS = {
    "subdivide_selected_faces": (".subdivision", "subdivide_selected_faces"),
    "apply_displacement": (".displacement", "apply_displacement"),
    "SelectionController": (".selection", "SelectionController"),
    "TextureGeometryHistory": (".history", "TextureGeometryHistory"),
    "remesh_selected_surface": (".selected_surface_remesh", "remesh_selected_surface"),
    "apply_bricks_to_stl_mesh": (".advanced_brick_stl_applier", "apply_bricks_to_stl_mesh"),
    "AdvancedBrickPattern": (".advanced_brick_pattern_definition", "AdvancedBrickPattern"),
    "build_advanced_brick_visual_patches": (
        ".advanced_brick_visual_preview",
        "build_advanced_brick_visual_patches",
    ),
}

