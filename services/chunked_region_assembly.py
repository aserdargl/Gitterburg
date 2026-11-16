"""CAD region assembly and cloning without consolidated mesh arrays."""

import numpy as np

from services.disk_mesh_chunks import DiskMeshChunks
from services.disk_mesh_validation import DiskMeshValidator, mesh_block_bounds
from services.model_entities import GeneratedModel
from services.mesh_chunk import MeshChunk
from core.analysis import MeshStats
from services.model_mesh_parts import iter_model_mesh_parts,model_mesh_bounds
from services.work_directory import temporary_work_directory


def copied_mesh_chunks(model):
    if not getattr(model,"mesh_chunks",()):
        return ()
    output=DiskMeshChunks()
    try:
        for part in iter_model_mesh_parts(model):
            output.append(part)
        return output
    except BaseException:
        output.close()
        raise


def assemble_chunked_regions(project,models,interphases):
    from services.region_project_model_assembler import (_region_face_range,_interphase_face_range,
         _project_profile,_project_overlay,_AssemblyParts)
    from services.region_project_fields import _aggregate_model_stats

    sources=[(models[recipe.name],_region_face_range(recipe)) for recipe in project.regions]
    sources.extend((item["model"],_interphase_face_range(item)) for item in interphases)
    bounds=[model_mesh_bounds(model) for model,_ in sources]
    lower=np.min([pair[0] for pair in bounds],axis=0)
    upper=np.max([pair[1] for pair in bounds],axis=0)
    chunks=DiskMeshChunks()
    ranges=[]
    offset=0
    try:
        block_bounds=[]
        for model,_ in sources:
            block_bounds.extend(mesh_block_bounds(iter_model_mesh_parts(model)))
        with temporary_work_directory(prefix="gitterburg-region-topology-") as directory:
            with DiskMeshValidator(directory,upper,bounds_min=lower,block_bounds=block_bounds) as validator:
                for model,region in sources:
                    start=offset
                    for part in iter_model_mesh_parts(model):
                        canonical=validator.append(part)
                        chunks.append(canonical)
                        offset+=len(canonical.faces)
                    ranges.append(dict(region,start=start,end=offset))
                quality=validator.finish()
        profile=_project_profile(project,models)
        profile.update(mesh_disk_backed=True,topology_disk_backed=True,mesh_topology=quality,
                       triangle_count=chunks.face_count,generation_blocks=len(chunks),generation_stream_scope="field",
                       region_stats={name:vars(model.stats) for name,model in models.items()})
        overlay=_project_overlay(_AssemblyParts(face_ranges=ranges),interphases)
        return GeneratedModel(np.empty((0,3),np.float64),np.empty((0,3),np.int32),
                              _aggregate_model_stats([model.stats for model,_ in sources],np.vstack((lower,upper))),
                              0.,None,"Region Density","Region Designer",
                              " | ".join(f"{recipe.name}={recipe.family}:{recipe.structure}" for recipe in project.regions),
                              profile,tuple(lower),tuple(upper),(1,1,1),mesh_chunks=chunks,overlay_info=overlay,
                              field_view_label="Region Index")
    except BaseException:
        chunks.close()
        raise


def replace_chunked_region(current,project,index,replacement):
    from dataclasses import replace

    ranges=(current.overlay_info or {}).get("regions",[])
    if len(ranges)<len(project.regions):
        raise ValueError("The region overlay does not match this project.")
    models={}
    temporary=[]
    try:
        for position,recipe in enumerate(project.regions):
            if position==index:
                models[recipe.name]=replacement
                continue
            region=ranges[position]
            start,end=int(region["start"]),int(region["end"])
            store=DiskMeshChunks()
            temporary.append(store)
            offset=0
            for part in iter_model_mesh_parts(current):
                lo,hi=max(0,start-offset),min(len(part.faces),end-offset)
                if hi>lo:
                    local=part.faces[lo:hi]
                    used,inverse=np.unique(local,return_inverse=True)
                    store.append(MeshChunk(np.asarray(part.vertices[used]),inverse.reshape(-1,3).astype(np.int32)))
                offset+=len(part.faces)
                if offset>=end:
                    break
            stored=current.profile.get("region_stats",{}).get(recipe.name)
            stats=MeshStats(**stored) if stored else current.stats
            models[recipe.name]=replace(current,vertices=np.empty((0,3),np.float64),faces=np.empty((0,3),np.int32),
                                        mesh_chunks=store,stats=stats,overlay_info=None,visualization_field=None,
                                        field_view_field=None,solid_signed_field=None,solid_field_store=None)
        return assemble_chunked_regions(project,models,[])
    finally:
        for store in temporary:
            store.close()
