from __future__ import annotations

import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from branding import (
    active_brand,
    brand_profile,
    configure_brand_from_arguments,
    select_brand,
    supported_brand_keys,
)
from resources import brand_asset_path
from services.app_data_paths import app_data_dir
from version_display import app_version_title


ROOT = Path(__file__).resolve().parents[1]


class BrandProfileTests(unittest.TestCase):
    """Protect the single-codebase, dual-brand distribution boundary."""

    def tearDown(self) -> None:
        """Restore the default brand for tests importing shared modules."""
        select_brand("gitterburg")

    def test_catalog_exposes_both_distinct_profiles(self) -> None:
        """Both public brands must resolve without duplicating application code."""
        self.assertEqual(("gitterburg", "kafes"), supported_brand_keys())
        self.assertEqual("Gitterburg", brand_profile("gitterburg").display_name)
        self.assertEqual("Kafes", brand_profile("kafes").display_name)

    def test_cli_brand_is_selected_and_removed_from_qt_arguments(self) -> None:
        """The brand flag must not leak into QApplication argument parsing."""
        arguments = configure_brand_from_arguments(["app.py", "--brand", "kafes", "--safe"])
        self.assertEqual(["app.py", "--safe"], arguments)
        self.assertEqual("Kafes", active_brand().display_name)

    def test_each_brand_owns_complete_visual_assets(self) -> None:
        """Icon, splash, and About assets must exist for every distribution."""
        for key in supported_brand_keys():
            profile = brand_profile(key)
            self.assertTrue(brand_asset_path(profile.icon_relative_path).is_file())
            self.assertTrue(brand_asset_path(profile.splash_relative_path).is_file())
            self.assertTrue(brand_asset_path(profile.about_relative_path).is_file())

    def test_kafes_settings_never_fall_back_to_gitterburg_directory(self) -> None:
        """Switching brands must keep writable settings paths isolated."""
        with TemporaryDirectory() as temporary_directory:
            environment = {"KAFES_APP_DATA_DIR": temporary_directory,
                           "GITTERBURG_APP_DATA_DIR": str(Path(temporary_directory) / "other-brand")}
            with patch.dict(os.environ, environment, clear=True):
                select_brand("kafes")
                target = app_data_dir(create=False)
        self.assertEqual(Path(temporary_directory), target)
        self.assertNotEqual(Path(environment["GITTERBURG_APP_DATA_DIR"]), target)

    def test_title_follows_active_brand_without_code_copy(self) -> None:
        """The public window title must be computed from the active profile."""
        select_brand("kafes")
        self.assertTrue(app_version_title().startswith("Kafes "))
        select_brand("gitterburg")
        self.assertTrue(app_version_title().startswith("Gitterburg "))

    def test_each_desktop_distribution_has_a_thin_launcher_and_spec(self) -> None:
        """Both executable names must point to the shared source tree."""
        expected = (("Gitterburg", "launch_gitterburg.py"), ("Kafes", "launch_kafes.py"))
        for name, launcher in expected:
            spec_text = (ROOT / f"{name}.spec").read_text(encoding="utf-8")
            self.assertIn(launcher, spec_text)
            self.assertTrue((ROOT / launcher).is_file())


if __name__ == "__main__":
    unittest.main()
