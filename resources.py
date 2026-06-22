from __future__ import annotations

import sys
from pathlib import Path


def resource_path(relative_path: str) -> Path:
    base_dir = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base_dir / relative_path


def image_asset_path(filename: str) -> Path:
    return resource_path(f"assets/images/{filename}")


def audio_asset_path(filename: str) -> Path:
    return resource_path(f"assets/audio/{filename}")


def font_asset_path(filename: str) -> Path:
    return resource_path(f"assets/fonts/{filename}")
