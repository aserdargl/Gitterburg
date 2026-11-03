"""Lightweight feature metadata must not initialize calculation engines."""

import subprocess
import sys

import pytest


@pytest.mark.parametrize("module,dependency", [
    ("services.mesh_workspace", "services.adaptive_tetra_mesher"),
    ("services.model_volume_mesh", "services.adaptive_tetra_mesher"),
    ("core.porous", "trimesh"),
    ("services.model_generator_service", "services.model_generation_result"),
    ("services.weierstrass_surfaces", "scipy.spatial"),
    ("ui_components.texture_coating_controls", "services.texture.geometry_coating"),
])
def test_metadata_import_keeps_engine_deferred(module, dependency):
    """Check import isolation in a fresh interpreter, independent of test order."""
    code = f"import {module}; import sys; assert {dependency!r} not in sys.modules"
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stderr
