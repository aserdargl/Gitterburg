"""Bounded global porous solvers and per-block binary geometry assembly."""

from math import prod
from time import perf_counter

import numpy as np

from core.analysis import MeshStats
from core.surface_extraction_context import active_surface_extractor
from core.tiled_generation_context import use_tiled_generation
from services.disk_mesh_chunks import DiskMeshChunks, transient_staging_bytes
from services.disk_porous_fields import DiskPorousFields
from services.advanced_porous_model_builder import finish_vertices, generated_transform
from services.mesh_chunk import MeshChunk
from services.model_entities import GeneratedModel
from services.model_service_fields import _raise_if_cancelled,set_generation_stage
from services.performance_runtime import current_generation_target_voxels
from services.tiled_model_generation import TiledModelState,FIELD_BLOCK_POINTS,_NeedVolume,_finish_model
from services.uniform_grid_axis import UniformGridAxis
from services.work_directory import temporary_work_directory


def _shape(generator,values):
    from services.advanced_porous_generators import (_scaled_shape,GAUSSIAN_RANDOM_FIELD_RESOLUTION,
         _reaction_diffusion_default_resolution,_stochastic_reconstruction_default_resolution)

    lengths=tuple(float(values.get(key,10.)) for key in ("length","width","height"))
    preview=generator._preview_mode(values)
    if generator.key=="Wang Tile":
        from services.advanced_porous_wang_tile import _settings,_volume_shape
        return _volume_shape(_settings(values,preview)),lengths
    if generator.key=="Spinodal / Cahn-Hilliard":
        resolution=generator._spinodal_resolution(values,preview)
    else:
        default={"Gaussian Random Field":GAUSSIAN_RANDOM_FIELD_RESOLUTION,
                 "Reaction-Diffusion":_reaction_diffusion_default_resolution(preview),
                 "Stochastic Reconstruction":_stochastic_reconstruction_default_resolution(preview)}[generator.key]
        resolution=generator._base_resolution(values,default)
    return _scaled_shape(lengths,resolution),lengths


def maybe_generate_bounded_porous(generator,values,cancel_check=None,stage_reporter=None):
    outer=active_surface_extractor()
    if outer is None:
        from services.streamed_generation_settings import streamed_generation_requested

        if not streamed_generation_requested(values):
            return None
    target=max(64,min(FIELD_BLOCK_POINTS,int(getattr(outer,"target",None) or current_generation_target_voxels())))
    shape,lengths=_shape(generator,values)
    if prod(shape)<=target:
        return None
    started=perf_counter()
    with temporary_work_directory(prefix="gitterburg-porous-fields-") as directory:
        runner=DiskPorousFields(directory,shape,lengths,values,target,cancel_check)
        method={"Gaussian Random Field":"gaussian_random_field","Reaction-Diffusion":"reaction_diffusion",
                "Wang Tile":"wang_tile","Spinodal / Cahn-Hilliard":"spinodal",
                "Stochastic Reconstruction":"stochastic_reconstruction"}[generator.key]
        set_generation_stage(f"{generator.key} disk field generation")
        binary,visual=getattr(runner,method)()
        reporter=getattr(outer,"report_external",None)
        return _build_binary_model(binary,visual,runner,generator,values,target,cancel_check,reporter,started)


def _geometry(shape,lengths,values):
    from services.sandwich_axis import normalized_sandwich_axis,sandwich_axis_index
    from services.sandwich_dimensions import AXES,PANEL_DIMENSION_PREFIX,panel_grid_padding
    from services.advanced_porous_boundary import boundary_layer_pad_voxels

    source_shape=np.asarray(shape,int)
    lengths=np.asarray(lengths,float)
    original_lengths=lengths.copy()
    original_spacing=lengths/np.maximum(source_shape-1,1)
    expanded_shape=source_shape.copy()
    object_offset=np.zeros(3)
    placement=np.zeros(3,int)
    thickness=float(values.get("sandwich_thickness",0.)) if values.get("sandwich_enabled") else 0.
    axis=normalized_sandwich_axis(values)
    normal=sandwich_axis_index(axis)
    sized=thickness>0 and any(PANEL_DIMENSION_PREFIX+key in values for key in AXES)
    if thickness>0:
        if sized:
            object_offset=np.asarray(panel_grid_padding(lengths,values,axis,values.get("boundary","Cuboid"),values.get("radius",0.)),float)
            object_offset[normal]=thickness
            lengths=lengths+2*object_offset
            expanded_shape=np.maximum(np.ceil(lengths/original_spacing).astype(int)+1,2)
        else:
            placement[normal]=max(int(round(thickness/max(original_spacing[normal],1e-9))),1)
            expanded_shape[normal]+=2*placement[normal]
            lengths[normal]+=2*thickness
            object_offset[normal]=thickness
    padding=boundary_layer_pad_voxels(values,tuple(lengths),tuple(expanded_shape))
    pad=np.asarray(padding).reshape(3,2)
    spacing=lengths/np.maximum(expanded_shape-1,1)
    expanded_shape+=pad.sum(axis=1)
    lengths+=pad.sum(axis=1)*spacing
    object_offset+=pad[:,0]*spacing
    return dict(shape=tuple(expanded_shape),lengths=lengths,object_lengths=original_lengths,
                offset=object_offset,placement=placement+pad[:,0],boundary_left=pad[:,0],
                normal=normal,thickness=thickness,sized=sized,source_spacing=original_spacing)


def _build_binary_model(binary,visual,runner,generator,values,target,cancel_check,reporter,started):
    from services.advanced_porous_boundary import boundary_mask,boundary_layer_mask
    from services.sandwich_axis import normalized_sandwich_axis
    from services.sandwich_dimensions import panel_footprint
    from services.sandwich_rounding import rounded_sandwich_union
    from services.model_service_shape_fields import _outward_sandwich_signed_field
    from services.advanced_porous_resolution_profile import build_advanced_porous_resolution_profile

    geometry=_geometry(binary.shape,runner.lengths,values)
    state=TiledModelState(target,runner.directory,cancel_check)
    state.porous_tile_generator = runner.porous_tile_generator
    state.shape=geometry["shape"]
    state.lengths=geometry["lengths"]
    state.cell=state.lengths.copy()
    state.axes=tuple(UniformGridAxis(length,n) for length,n in zip(state.lengths,state.shape))
    state.prepare()
    raw=DiskMeshChunks(staging_bytes=transient_staging_bytes())
    first=None
    accepted=set()
    try:
        while True:
            missing=False
            for partition in state.partitions:
                if partition.index in accepted:
                    continue
                _raise_if_cancelled(cancel_check)
                set_generation_stage(f"porous binary mesh brick {partition.index+1}/{partition.total}")
                state.begin(partition)
                vectors=[axis[part] for axis,part in zip(state.axes,state.slices)]
                xyz=np.broadcast_arrays(*np.meshgrid(*vectors,indexing="ij",sparse=True))
                object_xyz=[coordinate-offset for coordinate,offset in zip(xyz,geometry["offset"])]
                indices=[]
                valid=[]
                for axis,(part,n) in enumerate(zip(state.slices,binary.shape)):
                    if geometry["sized"]:
                        real=np.arange(part.start,part.stop,dtype=np.float64)*state.lengths[axis]/(state.shape[axis]-1)-geometry["offset"][axis]
                        source=real/geometry["source_spacing"][axis]
                        valid.append((source>=0)&(source<=n-1))
                        index=np.floor(source+.5).astype(np.int64)
                    else:
                        index=np.arange(part.start,part.stop)-geometry["placement"][axis]
                        valid.append((index>=0)&(index<n))
                    indices.append(np.clip(index,0,n-1))
                vx,vy,vz=np.meshgrid(*valid,indexing="ij",sparse=True)
                core=binary.read(np.ix_(*indices)) & vx & vy & vz
                footprint=None
                panel=None
                if geometry["thickness"]>0:
                    axis=normalized_sandwich_axis(values)
                    if geometry["sized"]:
                        footprint=panel_footprint(object_xyz,geometry["object_lengths"],values.get("boundary","Cuboid"),
                                                   values.get("radius",0.),axis,values)
                    coordinates=list(object_xyz)
                    coordinates[geometry["normal"]]=coordinates[geometry["normal"]]+geometry["thickness"]
                    panel=_outward_sandwich_signed_field(*coordinates,list(geometry["object_lengths"]),
                              str(values.get("boundary","Cuboid")),float(values.get("radius",0.)),
                              geometry["thickness"],axis,values)
                    try:
                        with use_tiled_generation(state):
                            signed=rounded_sandwich_union(np.where(core,-min(geometry["source_spacing"])*.5,
                                                                  min(geometry["source_spacing"])*.5),panel,xyz,
                                                          float(values.get("sandwich_rounding_mm",0.)),footprint)
                        core=signed<=0
                        if not geometry["sized"]:
                            normal=geometry["normal"]
                            positions=np.arange(state.slices[normal].start,state.slices[normal].stop)-geometry["boundary_left"][normal]
                            low=geometry["placement"][normal]-geometry["boundary_left"][normal]
                            panels=((positions>=0)&(positions<binary.shape[normal]+2*low)
                                    &((positions<low)|(positions>=low+binary.shape[normal])))
                            shape=[1,1,1]; shape[normal]=len(panels)
                            core |= np.broadcast_to(panels.reshape(shape),core.shape)
                    except _NeedVolume as request:
                        state.collect(request); missing=True
                        continue
                mask=boundary_mask(*object_xyz,tuple(geometry["object_lengths"]),str(values.get("boundary","Cuboid")),float(values.get("radius",1.)))
                layer=boundary_layer_mask(*object_xyz,tuple(geometry["object_lengths"]),values)
                if panel is not None:
                    mask |= (panel<=0)|core
                if state.porous_tile_generator is not None:
                    def contour(signed):
                        return state.extract(signed, *xyz, raw_contour=True)

                    mask, (signed, vertices, faces) = state.porous_tile_generator(core, mask, layer, contour)
                else:
                    mask |= layer
                    core = (core & mask) | layer
                    signed = np.where(core, -1., 1.).astype(np.float32)
                    signed[~mask] = 1.
                    vertices, faces = state.extract(signed, *xyz)
                state.mask=mask
                state.peak_points=max(state.peak_points,signed.size)
                vertices=finish_vertices(vertices,values,state.lengths)
                raw.append(MeshChunk(vertices,faces))
                visible=visual.read(np.ix_(*indices))
                model=GeneratedModel(vertices,faces,MeshStats(0.,1.,0.,0.),0.,visible,runner.label,
                                     generator.display_name,runner.description,dict(runner.profile),
                                     tuple(float(axis[0]) for axis in state.axes),tuple(float(axis[-1]) for axis in state.axes),
                                     signed.shape,solid_signed_field=signed,field_view_field=visible)
                first=first or model
                state.retain_views(model)
                accepted.add(partition.index)
            if not missing:
                break
            state.resolve()
        result=_finish_model(first,raw,state,generator.key,values,reporter,cancel_check,started)
        result.solid_point_transform = generated_transform(values, state.lengths)
        density=state.solid/state.valid if state.valid else 0.
        spacing=state.lengths/np.maximum(np.asarray(state.shape)-1,1)
        result.stats=MeshStats(density,1-density,state.solid*float(prod(spacing)),result.stats.surface_area)
        result.profile.update(build_advanced_porous_resolution_profile(values,state.shape))
        return result
    except BaseException:
        raw.close()
        raise
    finally:
        state.close()
