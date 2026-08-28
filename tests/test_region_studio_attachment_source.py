from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_region_studio_add_uses_central_attachment_use_case() -> None:
    contacts = (ROOT / "ui_components" / "region_studio_contacts_mixin.py").read_text(encoding="utf-8")
    mixin = (ROOT / "ui_components" / "region_attachment_mixin.py").read_text(encoding="utf-8")
    assert "_region_studio_open_attachment" in contacts
    assert "attach_region(" in mixin


def test_procedural_geometry_does_not_reintroduce_direct_file_loading() -> None:
    preview = (ROOT / "services" / "import_preview_mesh.py").read_text(encoding="utf-8")
    fields = (ROOT / "services" / "region_project_fields.py").read_text(encoding="utf-8")
    assert "load_imported_geometry(str(recipe.input))" not in preview
    assert "_load_imported_geometry(recipe.input)" not in fields

