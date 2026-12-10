"""CAD assembly, contact fields and worker persistence keep production blocks on disk."""

import numpy as np
import pytest
import trimesh

from services.disk_mesh_chunks import DiskMeshChunks
from services.disk_scalar_field import DiskScalarField
from services.mesh_chunk import MeshChunk
from services.generated_model_npz import save_generated_model_npz,load_generated_model_npz
from services.region_contact_field_merge import merge_contact_region_models
from test_region_contact_field_merge import _model,_project


def close(model):
    for name in ("mesh_chunks","solid_field_store","raw_field_store","threshold_field_store"):
        store=getattr(model,name,None)
        if hasattr(store,"close"):
            store.close()


@pytest.mark.parametrize("method",["Voxel Boolean Union","Voxel Boolean Difference","Polynomial Smooth Boolean / IQ Smooth Min"])
def test_tiled_contact_fields_match_unpartitioned_model(monkeypatch,method):
    sources={"Left":_model(0.,1.),"Right":_model(1.,2.)}
    # Bounded contact tiling follows the shared Chunked Mode switch only.
    monkeypatch.setattr("services.streamed_generation_settings._enabled",False)
    full=merge_contact_region_models(_project(method),sources,[])
    assert not isinstance(getattr(full,"mesh_chunks",None),DiskMeshChunks)
    monkeypatch.setattr("services.streamed_generation_settings._enabled",True)
    monkeypatch.setattr("services.bounded_contact_merge.current_generation_target_voxels",lambda:400)
    model=merge_contact_region_models(_project(method),sources,[])
    try:
        assert isinstance(model.mesh_chunks,DiskMeshChunks)
        assert not model.vertices.size and not model.faces.size
        assert model.profile["generation_peak_field_points"]<=400
        np.testing.assert_allclose(model.solid_signed_field,full.solid_signed_field,atol=2e-6)
        assert model.stats.solid_volume==pytest.approx(full.stats.solid_volume,rel=1e-5,abs=1e-6)
        assert model.stats.surface_area==pytest.approx(full.stats.surface_area,rel=1e-5)
        assert [region["name"] for region in model.overlay_info["regions"]]==["Left","Right"]
    finally:
        close(model)


def test_chunked_npz_roundtrip_does_not_materialize(monkeypatch,tmp_path):
    model=_model(0.,1.)
    chunks=DiskMeshChunks()
    for face in model.faces:
        chunks.append(MeshChunk(model.vertices[face],np.array([[0,1,2]],np.int32)))
    field=DiskScalarField(model.solid_signed_field.shape)
    field[(slice(None),)*3]=model.solid_signed_field
    model.vertices=np.empty((0,3),np.float64);model.faces=np.empty((0,3),np.int32)
    model.mesh_chunks=chunks;model.solid_field_store=field
    for name in ("raw_field_store","threshold_field_store"):
        store=DiskScalarField(field.shape)
        store[(slice(None),)*3]=model.solid_signed_field+2
        setattr(model,name,store)

    def reject(*args,**kwargs):
        raise AssertionError("Worker transfers must not materialize production meshes")

    monkeypatch.setattr("services.generated_model_npz.materialize_model_mesh",reject)
    loaded=None
    try:
        path=tmp_path/"model.npz"
        save_generated_model_npz(model,path)
        loaded=load_generated_model_npz(path)
        assert loaded.mesh_chunks.face_count==chunks.face_count
        assert not loaded.vertices.size and not loaded.faces.size
        np.testing.assert_array_equal(loaded.solid_field_store.volume.read((slice(None),)*3),model.solid_signed_field)
        for name in ("raw_field_store","threshold_field_store"):
            np.testing.assert_array_equal(getattr(loaded,name).volume.read((slice(None),)*3),model.solid_signed_field+2)
    finally:
        close(model)
        if loaded is not None:
            close(loaded)


@pytest.mark.parametrize("kind",["STL","OBJ","PLY","VTP","3MF"])
def test_chunked_mesh_formats_share_vertices_without_materializing(tmp_path,kind,monkeypatch):
    from services.mesh_exporter import export_model_mesh,export_mesh_path

    model=_model(0.,1.)
    chunks=DiskMeshChunks()
    for face in model.faces:
        chunks.append(MeshChunk(model.vertices[face],np.asarray([[0,1,2]],np.int32)))
    model.mesh_chunks=chunks
    model.vertices=np.empty((0,3));model.faces=np.empty((0,3),np.int32)
    monkeypatch.setattr("services.model_mesh_parts.materialize_model_mesh",
                        lambda *a:pytest.fail("Export materialized the complete mesh"))
    try:
        path=export_mesh_path(str(tmp_path/"cube"),kind)
        export_model_mesh(path,model,kind)
        if kind=="VTP":
            import pyvista as pv

            loaded=pv.read(path)
            assert loaded.n_points==8 and loaded.n_cells==12
        elif kind=="3MF":
            from zipfile import ZipFile
            from xml.etree import ElementTree as ET

            with ZipFile(path) as package:
                root=ET.fromstring(package.read("3D/3dmodel.model"))
            vertices=root.findall(".//{*}vertex")
            triangles=root.findall(".//{*}triangle")
            assert len(vertices)==8 and len(triangles)==12
            loaded=trimesh.Trimesh([[float(v.get(a)) for a in ("x","y","z")] for v in vertices],
                                  [[int(t.get(a)) for a in ("v1","v2","v3")] for t in triangles],process=False)
            assert loaded.is_watertight
        else:
            loaded=trimesh.load(path,force="mesh")
            assert len(loaded.faces)==12
            assert loaded.is_watertight
    finally:
        close(model)


def test_structured_distance_queries_do_not_require_a_complete_mesh():
    from services.chunked_surface_sampling import sample_chunked_surface

    model=_model(0.,1.)
    mesh=trimesh.Trimesh(model.vertices,model.faces,process=False)
    if mesh.volume<0:
        mesh.invert()
    chunks=DiskMeshChunks()
    for face in mesh.faces:
        chunks.append(MeshChunk(mesh.vertices[face],np.array([[0,1,2]],np.int32)))
    model.mesh_chunks=chunks
    model.vertices=np.empty((0,3),np.float64);model.faces=np.empty((0,3),np.int32)
    try:
        axes=(np.linspace(-.2,1.2,8),)*3
        signed=sample_chunked_surface(model,axes,100)
        xyz=np.meshgrid(*axes,indexing="ij")
        inside=np.all(np.stack([(axis>0)&(axis<1) for axis in xyz]),axis=0)
        np.testing.assert_array_equal(signed<0,inside)
    finally:
        close(model)


def test_region_assembly_and_replacement_keep_disk_blocks():
    from services.region_project_model_assembler import assemble_region_project_model,replace_region_in_project_model

    project=_project("Voxel Boolean Union")
    left,right=_model(0.,1.),_model(2.,3.)
    store=DiskMeshChunks()
    for face in left.faces:
        store.append(MeshChunk(left.vertices[face],np.asarray([[0,1,2]],np.int32)))
    left.mesh_chunks=store
    left.vertices=np.empty((0,3));left.faces=np.empty((0,3),np.int32)
    combined=replaced=None
    try:
        combined=assemble_region_project_model(project,{"Left":left,"Right":right},[])
        assert combined.mesh_chunks.face_count==24
        replaced=replace_region_in_project_model(combined,project,0,left)
        assert replaced.mesh_chunks.face_count==24
        assert replaced.profile["topology_disk_backed"]
    finally:
        for model in (left,right,combined,replaced):
            if model is not None:
                close(model)
