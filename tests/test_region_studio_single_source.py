from __future__ import annotations

import ast
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
MODE_PAGES_PATH = ROOT / "ui_components" / "mode_pages.py"
MIXIN_PATH = ROOT / "ui_components" / "region_studio_mixin.py"
GENERATION_MIXIN_PATH = ROOT / "ui_components" / "region_studio_generation_mixin.py"
TEXTURE_MIXIN_PATH = ROOT / "ui_components" / "texture_studio_mixin.py"
FDM_PRINTING_MIXIN_PATH = ROOT / "ui_components" / "fdm_printing_page.py"


def _parse(path: Path) -> ast.Module:
    return ast.parse(path.read_text(encoding="utf-8"))


def _class_node(tree: ast.Module, name: str) -> ast.ClassDef:
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and node.name == name:
            return node
    raise AssertionError(f"{name} class was not found.")


class RegionStudioSingleSourceTest(unittest.TestCase):
    """Regression checks for the centralized Region Studio implementation."""

    def test_mode_page_builder_uses_region_studio_mixin(self) -> None:
        """ModePageBuilder must inherit the Region Studio implementation."""
        mode_pages = _parse(MODE_PAGES_PATH)
        builder = _class_node(mode_pages, "ModePageBuilder")
        base_names = [base.id for base in builder.bases if isinstance(base, ast.Name)]
        self.assertIn("RegionStudioMixin", base_names)

    def test_mode_pages_does_not_redefine_region_studio_methods(self) -> None:
        """Region Studio page builders must not be duplicated in mode_pages."""
        mode_pages = _parse(MODE_PAGES_PATH)
        builder = _class_node(mode_pages, "ModePageBuilder")
        method_names = {node.name for node in builder.body if isinstance(node, ast.FunctionDef)}
        self.assertNotIn("_create_region_studio_page", method_names)
        self.assertNotIn("_create_region_contacts_page", method_names)

    def test_region_studio_mixin_owns_region_studio_methods(self) -> None:
        """The mixin must remain the owning source for Region Studio pages."""
        mixin_tree = _parse(MIXIN_PATH)
        generation_tree = _parse(GENERATION_MIXIN_PATH)
        mixin = _class_node(mixin_tree, "RegionStudioMixin")
        generation_mixin = _class_node(generation_tree, "RegionStudioGenerationMixin")
        method_names = {node.name for node in mixin.body if isinstance(node, ast.FunctionDef)}
        generation_method_names = {node.name for node in generation_mixin.body if isinstance(node, ast.FunctionDef)}
        self.assertIn("_create_region_studio_page", method_names)
        self.assertIn("_create_region_contacts_page", generation_method_names)

    def test_texture_studio_page_is_not_redefined_in_mode_pages(self) -> None:
        """Texture Studio page creation must stay in its focused mixin."""
        mode_pages = _parse(MODE_PAGES_PATH)
        builder = _class_node(mode_pages, "ModePageBuilder")
        base_names = [base.id for base in builder.bases if isinstance(base, ast.Name)]
        method_names = {node.name for node in builder.body if isinstance(node, ast.FunctionDef)}
        self.assertIn("TextureStudioPageMixin", base_names)
        self.assertNotIn("_create_texture_studio_page", method_names)

    def test_texture_studio_mixin_owns_texture_page(self) -> None:
        """The Texture Studio mixin must own the texture page builder."""
        texture_tree = _parse(TEXTURE_MIXIN_PATH)
        mixin = _class_node(texture_tree, "TextureStudioPageMixin")
        method_names = {node.name for node in mixin.body if isinstance(node, ast.FunctionDef)}
        self.assertIn("_create_texture_studio_page", method_names)

    def test_fdm_printing_page_is_not_redefined_in_mode_pages(self) -> None:
        """FDM page creation must stay in its focused mixin."""
        mode_pages = _parse(MODE_PAGES_PATH)
        builder = _class_node(mode_pages, "ModePageBuilder")
        base_names = [base.id for base in builder.bases if isinstance(base, ast.Name)]
        method_names = {node.name for node in builder.body if isinstance(node, ast.FunctionDef)}
        self.assertIn("FdmPrintingPageMixin", base_names)
        self.assertNotIn("_create_fdm_printing_page", method_names)

    def test_fdm_printing_mixin_owns_fdm_page(self) -> None:
        """The FDM page mixin must own the detailed printing page."""
        fdm_tree = _parse(FDM_PRINTING_MIXIN_PATH)
        mixin = _class_node(fdm_tree, "FdmPrintingPageMixin")
        method_names = {node.name for node in mixin.body if isinstance(node, ast.FunctionDef)}
        self.assertIn("_create_fdm_printing_page", method_names)


if __name__ == "__main__":
    unittest.main()
