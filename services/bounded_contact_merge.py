"""CAD contact fields, ownership ordering and validation in bounded world-space blocks."""

from math import prod
from time import perf_counter

import numpy as np

from core.analysis import MeshStats
from core.tiled_generation_context import use_tiled_generation
from services.contact_field_reductions import closest_region_indices
from services.disk_mesh_chunks import DiskMeshChunks, transient_staging_bytes
from services.mesh_chunk import MeshChunk
from services.model_entities import GeneratedModel
from services.model_mesh_parts import model_mesh_bounds,iter_model_mesh_parts
from services.model_service_fields import set_generation_stage
from services.performance_runtime import current_generation_target_voxels
from services.streamed_generation_settings import streamed_generation_enabled
from services.tiled_model_generation import TiledModelState,FIELD_BLOCK_POINTS,_OffsetAxis,_NeedVolume,_NeedScalar,_finish_model
from services.uniform_grid_axis import UniformGridAxis
from services.volume_sampling import sample_volume
from services.work_directory import temporary_work_directory


def maybe_merge_bounded_contacts(project,models,interphases):
    if not streamed_generation_enabled():
        return None

    from services.region_contact_field_merge import (_ContactGrid,_source_fields,_merge_transition_fields,
         CONTACT_MERGE_MIN_AXIS_POINTS,_description,CONTACT_MERGE_MODE,CONTACT_MERGE_PROFILE_KEY)
    from services.mesh_spacing import normalized_mesh_spacing

    bounds=[model_mesh_bounds(model) for model in models.values()]
    lower=np.min([pair[0] for pair in bounds],axis=0)
    upper=np.max([pair[1] for pair in bounds],axis=0)
    spacing=min(normalized_mesh_spacing(recipe.mesh) for recipe in project.regions)
    shape=tuple(max(int(np.ceil((hi-lo)/spacing))+1,CONTACT_MERGE_MIN_AXIS_POINTS) for lo,hi in zip(lower,upper))
    target=max(64,min(FIELD_BLOCK_POINTS//max(1,len(models)),current_generation_target_voxels()))
    started=perf_counter()
    with temporary_work_directory(prefix="gitterburg-contact-fields-") as directory:
        state=TiledModelState(target,directory,None)
        state.shape=shape;state.lengths=upper-lower;state.cell=state.lengths
        state.axes=tuple(_OffsetAxis(UniformGridAxis(hi-lo,n),lo) for lo,hi,n in zip(lower,upper,shape))
        state.prepare()
        stores=[DiskMeshChunks() for _ in project.regions]
        raw=DiskMeshChunks(staging_bytes=transient_staging_bytes())
        accepted=set(); first=None
        try:
            while True:
                missing=False
                for partition in state.partitions:
                    if partition.index in accepted:
                        continue
                    state.begin(partition)
                    set_generation_stage(f"CAD contact field brick {partition.index+1}/{partition.total}")
                    axes=tuple(axis[part] for axis,part in zip(state.axes,state.slices))
                    coordinates=tuple(np.meshgrid(*axes,indexing="ij",sparse=True))
                    grid=_ContactGrid(axes,coordinates,lower,upper,spacing)
                    try:
                        with use_tiled_generation(state):
                            sources=_source_fields(project,models,grid)
                            merged=_merge_transition_fields(project,models,grid,sources)
                    except (_NeedVolume,_NeedScalar) as request:
                        state.collect(request);missing=True
                        continue
                    xyz=np.broadcast_arrays(*coordinates)
                    state.mask=np.ones(merged.signed.shape,bool)
                    state.peak_points=max(state.peak_points,merged.signed.size)
                    vertices,faces=state.extract(merged.signed,*xyz)
                    if len(faces):
                        centers=vertices[faces].mean(axis=1)
                        query = tuple(
                            (centers[:, axis] - vector[0]) / max(float(vector[1] - vector[0]), 1e-9)
                            for axis, vector in enumerate(axes)
                        )
                        owners = closest_region_indices([
                            sample_volume(sources[recipe.name], query) for recipe in project.regions
                        ])
                        for index,store in enumerate(stores):
                            selected=faces[owners==index]
                            if len(selected):
                                used,inverse=np.unique(selected,return_inverse=True)
                                store.append(MeshChunk(vertices[used],inverse.reshape(-1,3).astype(np.int32)))
                    owner_grid = closest_region_indices([sources[recipe.name] for recipe in project.regions])
                    density=np.asarray([recipe.density for recipe in project.regions],np.float32)[owner_grid]
                    model=GeneratedModel(vertices,faces,MeshStats(0,1,0,0),0.,density,"Region Density","Region Designer",
                                         _description(project,merged),{CONTACT_MERGE_PROFILE_KEY:1.,"contact_count":len(project.transitions)},
                                         tuple(lower),tuple(upper),merged.signed.shape,solid_signed_field=merged.signed,
                                         field_view_field=owner_grid.astype(np.float32)+1,field_view_label="Region Index")
                    first=first or model
                    state.retain_views(model)
                    accepted.add(partition.index)
                if not missing:
                    break
                state.resolve()
            counts=[]
            for store in stores:
                counts.append(len(store))
                for part in store:
                    raw.append(part)
                store.close()
            for item in interphases:
                count=0
                for part in iter_model_mesh_parts(item["model"]):
                    raw.append(part);count+=1
                counts.append(count)
            result=_finish_model(first,raw,state,"CAD Contacts",{},None,None,started)
            ranges=[]; chunk_index=face_offset=0
            for recipe,count in zip(project.regions,counts):
                start=face_offset
                for _ in range(count):
                    face_offset+=len(result.mesh_chunks[chunk_index].faces);chunk_index+=1
                ranges.append(dict(name=recipe.name,color=recipe.color,transparent=recipe.transparent,
                                   hidden=recipe.hidden,invisibility=recipe.invisibility,start=start,end=face_offset))
            for item,count in zip(interphases,counts[len(project.regions):]):
                start=face_offset
                for _ in range(count):
                    face_offset+=len(result.mesh_chunks[chunk_index].faces);chunk_index+=1
                ranges.append(dict(name=item["name"],color=item["color"],transparent=False,hidden=False,
                                   invisibility=0,start=start,end=face_offset,interphase=True))
            volume=result.profile["mesh_volume"]
            fraction=min(1.,max(0.,volume/max(prod(upper-lower),1e-12)))
            result.stats=MeshStats(fraction,1-fraction,volume,result.stats.surface_area)
            result.overlay_info={"mode":CONTACT_MERGE_MODE,"regions":ranges,
                                 "warnings":[dict(item["warning"],name=item["name"]) for item in interphases
                                             if isinstance(item.get("warning"),dict)]}
            return result
        except BaseException:
            raw.close()
            raise
        finally:
            for store in stores:
                store.close()
            state.close()
