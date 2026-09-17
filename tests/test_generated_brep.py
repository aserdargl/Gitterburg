"""Universal mesh-derived B-Rep fallback regressions."""

from types import SimpleNamespace

import numpy as np
import pytest
import trimesh

from core.analysis import MeshStats
from services.generated_brep import attach_generated_brep
from services.mesh_chunk import MeshChunk
from services.model_entities import GeneratedModel
from services.model_generation_result import generate_model_result
from services.step_native_kernel import native_step_shape
from services.step_roundtrip_validation import shape_metrics
from services.step_face_compound import build_independent_face_product, independent_face_metadata


def test_cad_request_uses_mesh_without_changing_mesh_backend(monkeypatch):
    """CAD fallback must attach B-Rep while the ordinary Mesh result stays untouched."""
    mesh_model, cad_model = _box_model(), _box_model()
    monkeypatch.setattr("services.model_generation_result.generate_model", lambda *args, **kwargs: cad_model)
    cad = generate_model_result("Normal", {"production_model": "cad"}, None, None, None, False)
    monkeypatch.setattr("services.model_generation_result.generate_model", lambda *args, **kwargs: mesh_model)
    mesh = generate_model_result("Normal", {"production_model": "mesh"}, None, None, None, False)
    assert cad.is_success and cad.value.step_native_source is not None
    assert mesh.is_success and mesh.value.step_native_source is None


def test_mesh_derived_brep_preserves_a_closed_generated_surface(tmp_path):
    """A closed generated mesh must become a checked solid B-Rep and STEP product."""
    from services.step_mesh_exporter import export_step_geometry

    model = _box_model()
    result = attach_generated_brep(model, "native test rejection")
    assert result.is_success, result.error
    source = model.step_native_source
    report = export_step_geometry(tmp_path / "box.step", model.vertices, model.faces, native_source=source)
    assert report["solids"] == 1
    assert report["representation"] in {"spline", "faceted"}


def test_nonmanifold_surface_becomes_independent_faceted_brep():
    """Non-manifold input must retain every triangle without pretending to be a solid."""
    vertices = np.array(((0., 0., 0.), (1., 0., 0.), (0., 1., 0.),
                         (0., -1., 0.), (0., 0., 1.)))
    faces = np.array(((0, 1, 2), (1, 0, 3), (0, 1, 4)))
    model = SimpleNamespace(vertices=vertices, faces=faces, profile={}, description="test")
    result = attach_generated_brep(model, "non-manifold native input")
    assert result.is_success, result.error
    shape = native_step_shape(model.step_native_source.kind, model.step_native_source.payload)
    assert shape_metrics(shape)["faces"] == len(faces)
    assert model.step_native_source.export_metadata["representation"] == "faceted"


def test_chunked_generated_object_is_materialized_before_brep():
    """Streamed mesh parts must use the same universal B-Rep attachment path."""
    model = _box_model()
    chunk = MeshChunk(model.vertices.copy(), model.faces.copy())
    model.vertices = np.empty((0, 3), dtype=np.float64)
    model.faces = np.empty((0, 3), dtype=np.int32)
    model.mesh_chunks = (chunk,)
    result = attach_generated_brep(model, "chunked model")
    assert result.is_success, result.error
    assert len(model.vertices) and len(model.faces)
    assert model.step_native_source.matches(model.vertices, model.faces)


def test_kernel_small_sliver_is_reported_and_its_vertices_are_retained():
    """An OCCT-resolution face must not disappear silently from a faceted B-Rep."""
    vertices = np.array(((0., 0., 0.), (1., 0., 0.), (0., 1., 0.),
                         (.25, .25, 0.), (.25 + 1e-9, .25, 0.), (.25, .25 + 1e-9, 0.)))
    faces = np.array(((0, 1, 2), (3, 4, 5)))
    shape, retained, omitted, omitted_area = build_independent_face_product(vertices, faces)
    metadata = independent_face_metadata(len(faces), retained, omitted_area)
    assert shape_metrics(shape)["bounds"] == (0., 0., 0., 1., 1., 0.)
    assert retained == 1 and omitted == 1 and omitted_area > 0.
    assert metadata["omitted_kernel_sliver_faces"] == 1


def test_non_sliver_kernel_failure_is_not_hidden(monkeypatch):
    """A substantive OCCT failure must remain an error instead of becoming metadata."""
    vertices = np.array(((0., 0., 0.), (1., 0., 0.), (0., 1., 0.)))
    faces = np.array(((0, 1, 2),))
    monkeypatch.setattr("services.step_face_compound._triangle_face", _raise_kernel_error)
    with pytest.raises(RuntimeError, match="kernel failure"):
        build_independent_face_product(vertices, faces)


def _raise_kernel_error(_points):
    raise RuntimeError("kernel failure")


def _box_model():
    mesh = trimesh.creation.box(extents=(1., 1., 1.))
    vertices = np.asarray(mesh.vertices, dtype=np.float64) + .5
    faces = np.asarray(mesh.faces, dtype=np.int32)
    return GeneratedModel(vertices, faces, MeshStats(1., 0., 1., 6.), 0., None, "", "box", "mesh",
                          {}, (0., 0., 0.), (1., 1., 1.), (2, 2, 2))
