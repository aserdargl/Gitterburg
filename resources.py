from __future__ import annotations

import sys
from pathlib import Path


def resource_path(relative_path: str) -> Path:
    """Return an absolute resource path in source or frozen runtime."""
    base_dir = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base_dir / relative_path


def image_asset_path(filename: str) -> Path:
    """Return a path in the legacy shared image directory."""
    return resource_path(f"assets/images/{filename}")


def brand_asset_path(relative_path: str) -> Path:
    """Return a path to an asset owned by the active brand profile."""
    return resource_path(relative_path)


def audio_asset_path(filename: str) -> Path:
    """Return an audio asset path."""
    return resource_path(f"assets/audio/{filename}")


def font_asset_path(filename: str) -> Path:
    """Return a font asset path."""
    return resource_path(f"assets/fonts/{filename}")
