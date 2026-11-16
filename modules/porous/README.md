# Porous module

The shared workbench hosts this feature through the existing page and model
registries. Public mode IDs, input names, navigation order and saved state remain
unchanged.

- `catalog.py`: main tab, ordered sub-tabs, advanced mode IDs and value collectors.
- `pages.py`: standard and advanced Porous inspector pages and equation helpers.
- `values.py`: mode-specific parameter collection using shared boundary helpers.
- `routes.py`: specialized page registrations, before placeholder fallbacks.
- `generation.py`: advanced generator entry point, with host validation/progress.

The package initializer only imports the catalog. Qt and numerical generators
are loaded through their existing paths when needed. Keep new package imports
explicit so PyInstaller can discover them without another release configuration.

Compatibility imports remain in `ui_components/porous_pages.py` and
`services/advanced_porous_mode_constants.py`. MainWindowModeValueMixin still
exposes its previous methods through PorousValueMixin.

Shared infrastructure stays in `ui_components`, `services` and `core`: viewport,
window/splitter persistence, project storage, validation, mesh extraction and
export. Existing numerical engines (`core/porous.py` and
`services/advanced_porous_*`) also remain available to Fusion, Multiple, CAD and
browser callers. This extraction changes feature ownership and integration,
without relocating those shared engines or changing generation algorithms.

For the next family, follow the same catalog/pages/values/routes structure and
contribute routes to the existing registries; preserve mode and input IDs. Add a
generation adapter only where a family already has specialized generation.
