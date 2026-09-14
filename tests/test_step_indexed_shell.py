"""Shared CAD topology must preserve scale and reject destructive optimization."""

from unittest.mock import patch

import pytest
import trimesh

from services.step_indexed_shell import build_indexed_step_shell
from services.step_mesh_exporter import export_step_geometry
from services.step_roundtrip_validation import shape_metrics
from services.step_solid_kernel import _solid_shape


def test_optimization_cannot_change_the_solid_volume():
    """A valid but geometrically changed optimized shell must be discarded."""
    original = trimesh.creation.box()
    other = trimesh.creation.box(extents=[2., 2., 2.])
    altered_shell = build_indexed_step_shell(other.vertices, other.faces, lambda _message: None)
    with patch("services.step_solid_kernel._merge_coplanar_faces", return_value=altered_shell):
        shape = _solid_shape(original.vertices, original.faces, lambda _message: None)
    assert shape_metrics(shape)["volume"] == pytest.approx(original.volume)


def test_offset_double_precision_geometry_survives_roundtrip(tmp_path):
    """Construction normalization must restore both placement and physical dimensions."""
    mesh = trimesh.creation.box()
    mesh.apply_translation([1e7, -1e7, 1e7])
    report = export_step_geometry(tmp_path / "offset.step", mesh.vertices, mesh.faces)
    assert report["volume"] == pytest.approx(1.)
    assert report["area"] == pytest.approx(6.)
    assert report["bounds"] == pytest.approx(mesh.bounds.ravel(), abs=1e-7, rel=0)

