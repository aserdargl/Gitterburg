from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class BrandProfile:
    """Defines all product identity values that may differ by distribution."""

    key: str
    display_name: str
    asset_directory: str
    app_data_environment_variable: str
    app_data_folder: str
    app_data_fallback_folder: str
    release_repository: str
    setup_asset_prefix: str
    update_download_folder: str
    update_helper_filename: str

    @property
    def icon_relative_path(self) -> str:
        """Return the branded application icon path."""
        return f"assets/brands/{self.asset_directory}/icon.png"

    @property
    def splash_relative_path(self) -> str:
        """Return the branded splash image path."""
        return f"assets/brands/{self.asset_directory}/splash.png"

    @property
    def about_relative_path(self) -> str:
        """Return the branded About image path."""
        return f"assets/brands/{self.asset_directory}/about.png"

    @property
    def export_prefix(self) -> str:
        """Return the product prefix used by default export filenames."""
        return self.display_name

