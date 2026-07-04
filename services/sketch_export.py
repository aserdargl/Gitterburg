from __future__ import annotations

from pathlib import Path

from services.app_data_paths import app_data_dir
from services.mesh_export_constants import MESH_EXPORT_FORMAT_STL
from services.mesh_exporter import export_mesh
from services.sketch_extrusion import build_extruded_profile_mesh
from services.sketch_mesh_constants import SKETCH_OUTPUT_FILE_NAME, SKETCH_OUTPUT_FOLDER_NAME
from services.sketch_profile import SketchProfile


def export_sketch_profile(profile: SketchProfile, height_mm: float, path: str | None = None) -> str:
    """Export an extruded sketch profile to STL and return its path."""
    output_path = Path(path) if path else _default_output_path()
    vertices, faces = build_extruded_profile_mesh(profile, height_mm)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    export_mesh(str(output_path), vertices, faces, MESH_EXPORT_FORMAT_STL)
    return str(output_path)


def _default_output_path() -> Path:
    return app_data_dir() / SKETCH_OUTPUT_FOLDER_NAME / SKETCH_OUTPUT_FILE_NAME
