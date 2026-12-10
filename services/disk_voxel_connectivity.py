"""Global face-connected voxel components and printable bridges on disk."""

from pathlib import Path

import numpy as np

from core.rust_backend import RustGridBackend
from services.disk_mesh_validation import DiskMeshValidator,TOPOLOGY_BATCH_ROWS
from services.disk_volume import DiskVolume,volume_tiles
from services.disk_volume_transforms import disk_distance_transform
from services.model_service_fields import _raise_if_cancelled,set_generation_stage
from services.work_directory import disk_write_guard


_RUST_CONNECTIVITY = RustGridBackend()


def _flat_indices(core,shape):
    vectors=[np.arange(part.start,part.stop,dtype=np.int64) for part in core]
    x,y,z=np.meshgrid(*vectors,indexing="ij",sparse=True)
    return x*shape[1]*shape[2]+y*shape[2]+z


def _label_tile(solid, core, shape, first_id, axis, plate):
    origin = tuple(part.start for part in core)
    native = _RUST_CONNECTIVITY.label_voxel_tile(solid, origin, shape, first_id, axis, plate)
    if native is not None:
        return native

    from scipy.ndimage import generate_binary_structure, label

    local, count = label(solid, structure=generate_binary_structure(3, 1))
    counts = np.bincount(local.ravel(), minlength=count + 1)
    first = np.full(count + 1, np.iinfo(np.int64).max, np.int64)
    np.minimum.at(first, local.ravel(), _flat_indices(core, shape).ravel())
    anchored = np.zeros(count + 1, dtype=np.int64)
    if core[axis].start <= plate < core[axis].stop:
        on_plate = np.take(local, plate - core[axis].start, axis=axis)
        anchored[np.unique(on_plate)] = 1
    properties = np.column_stack((counts[1:], anchored[1:], first[1:]))
    labels = np.where(local, local + first_id - 1, 0).astype(np.int64)
    return labels, properties


def _seam_pairs(previous, current):
    native = _RUST_CONNECTIVITY.voxel_seam_pairs(previous, current)
    if native is not None:
        return native
    active = (previous > 0) & (current > 0)
    return np.unique(np.column_stack((previous[active], current[active])), axis=0)


def _bridge_candidates(components, values, destinations, core, shape, anchor):
    origin = tuple(part.start for part in core)
    native = _RUST_CONNECTIVITY.voxel_bridge_candidates(
        components, values, destinations, origin, shape, anchor,
    )
    if native is not None:
        return native

    components, values, destinations = components.ravel(), values.ravel(), destinations.ravel()
    positions = _flat_indices(core, shape).ravel()
    active = (components != 0) & (components != anchor)
    order = np.lexsort((positions[active], values[active], components[active]))
    ids = components[active][order]
    first = np.r_[True, ids[1:] != ids[:-1]] if len(ids) else np.empty(0, bool)
    order = order[first]
    return [
        (int(component), float(distance), int(start), int(end))
        for component, distance, start, end in zip(
            components[active][order], values[active][order],
            positions[active][order], destinations[active][order],
        )
    ]


def _apply_bridge_halo(solid, halo):
    native = _RUST_CONNECTIVITY.add_voxel_bridge_halo(solid, halo)
    if native is not None:
        return native

    from scipy.ndimage import binary_dilation, generate_binary_structure

    dilated = binary_dilation(halo, structure=generate_binary_structure(3, 1))[1:-1, 1:-1, 1:-1]
    return solid | dilated, int(np.count_nonzero(dilated & ~solid))


def enforce_disk_connectivity(binary, directory, method, direction, target, cancel_check=None):
    directory=Path(directory)
    labels=DiskVolume(directory/"components.npy",binary.shape,np.int64)
    axis={"X":0,"Y":1,"Z":2}.get(str(direction)[:1].upper(),2)
    plate=binary.shape[axis]-1 if str(direction).endswith("-") else 0
    with DiskMeshValidator(directory,(1,1,1),cancel_check) as forest:
        db=forest.connection
        db.execute("CREATE TABLE properties (id INTEGER PRIMARY KEY,plate INTEGER,first INTEGER)")
        db.execute("CREATE TABLE best (id INTEGER PRIMARY KEY,distance REAL,start INTEGER,end INTEGER)")
        next_id=1

        def union(a,b):
            a,size_a=forest._root(int(a)); b,size_b=forest._root(int(b))
            if a==b:
                return
            plate_a,first_a=db.execute("SELECT plate,first FROM properties WHERE id=?",(a,)).fetchone()
            plate_b,first_b=db.execute("SELECT plate,first FROM properties WHERE id=?",(b,)).fetchone()
            forest._union(a,b)
            root,_=forest._root(a)
            db.execute("UPDATE properties SET plate=?,first=? WHERE id=?",
                       (int(plate_a or plate_b),min(first_a,first_b),root))

        for core in volume_tiles(binary.shape,target):
            _raise_if_cancelled(cancel_check)
            set_generation_stage("bounded voxel component labeling")
            local, properties = _label_tile(binary.read(core), core, binary.shape, next_id, axis, plate)
            count = len(properties)
            with disk_write_guard(directory,(count+1)*160):
                for start in range(0, count, TOPOLOGY_BATCH_ROWS):
                    records = properties[start:start + TOPOLOGY_BATCH_ROWS].tolist()
                    first_id = next_id + start
                    db.executemany(
                        "INSERT INTO parents VALUES (?,?,?)",
                        ((i, i, size) for i, (size, _, _) in enumerate(records, first_id)),
                    )
                    db.executemany(
                        "INSERT INTO properties VALUES (?,?,?)",
                        ((i, on_plate, first) for i, (_, on_plate, first) in enumerate(records, first_id)),
                    )
            forest.components+=count
            next_id+=count
            for dimension in range(3):
                if core[dimension].start==0:
                    continue
                before=list(core)
                before[dimension]=slice(core[dimension].start-1,core[dimension].start)
                previous=np.squeeze(labels.read(tuple(before)),axis=dimension)
                current=np.take(local,0,axis=dimension)
                for a,b in _seam_pairs(previous, current):
                    _raise_if_cancelled(cancel_check)
                    union(a,b)
            labels.write(core,local)
            db.commit()
        count=forest.components
        if count<=1:
            labels.close()
            return dict(components=float(count),removed_voxels=0.,bridge_voxels=0.)
        anchor=db.execute("""SELECT p.id FROM parents p JOIN properties v ON p.id=v.id
                            WHERE p.id=p.parent ORDER BY v.plate DESC,p.size DESC,v.first ASC LIMIT 1""").fetchone()[0]

        def roots(local):
            unique,inverse=np.unique(local,return_inverse=True)
            mapped=np.array([0 if i==0 else forest._root(int(i))[0] for i in unique],np.int64)
            return mapped[inverse].reshape(local.shape)

        if method!="Bridge Islands":
            removed=0
            for core in volume_tiles(binary.shape,target):
                _raise_if_cancelled(cancel_check)
                original=binary.read(core)
                kept=roots(labels.read(core))==anchor
                removed+=int(np.count_nonzero(original & ~kept))
                binary.write(core,kept)
            labels.close()
            return dict(components=float(count),removed_voxels=float(removed),bridge_voxels=0.)
        outside=DiskVolume(directory/"outside-anchor.npy",binary.shape,bool)
        for core in volume_tiles(binary.shape,target):
            _raise_if_cancelled(cancel_check)
            outside.write(core,roots(labels.read(core))!=anchor)
        distances,nearest=disk_distance_transform(outside,directory/"bridge-distance",target,cancel_check,return_nearest=True)
        outside.close()
        for core in volume_tiles(binary.shape,target):
            _raise_if_cancelled(cancel_check)
            rows = _bridge_candidates(
                roots(labels.read(core)), distances.read(core), nearest.read(core),
                core, binary.shape, anchor,
            )
            for start in range(0,len(rows),TOPOLOGY_BATCH_ROWS):
                with disk_write_guard(directory,len(rows[start:start+TOPOLOGY_BATCH_ROWS])*128):
                    db.executemany("""INSERT INTO best VALUES (?,?,?,?) ON CONFLICT(id) DO UPDATE SET
                         distance=excluded.distance,start=excluded.start,end=excluded.end
                         WHERE excluded.distance<best.distance OR
                              (excluded.distance=best.distance AND excluded.start<best.start)""",
                                   rows[start:start+TOPOLOGY_BATCH_ROWS])
        bridges=DiskVolume(directory/"bridges.npy",binary.shape,bool)
        cursor=db.execute("SELECT start,end FROM best")
        for first,last in cursor:
            _raise_if_cancelled(cancel_check)
            start=np.asarray(np.unravel_index(first,binary.shape))
            end=np.asarray(np.unravel_index(last,binary.shape))
            steps=max(int(np.max(np.abs(end-start)))+1,2)
            for lo in range(0,steps,target):
                _raise_if_cancelled(cancel_check)
                t=np.arange(lo,min(lo+target,steps),dtype=np.float64)/(steps-1)
                points=np.rint(start+(end-start)*t[:,None]).astype(np.int64)
                bridges.write_points(points,True)
        added=0
        for core in volume_tiles(binary.shape,target,(1,1,1)):
            _raise_if_cancelled(cancel_check)
            local=bridges.halo(core,(1,1,1),"constant")
            original=binary.read(core)
            combined, count_added = _apply_bridge_halo(original, local)
            added += count_added
            binary.write(core, combined)
        for volume in (bridges,distances,nearest,labels):
            volume.close()
        return dict(components=float(count),removed_voxels=0.,bridge_voxels=float(added))
