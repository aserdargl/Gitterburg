"""Global face-connected voxel components and printable bridges on disk."""

from pathlib import Path
from math import prod

import numpy as np
from scipy.ndimage import label,binary_dilation,generate_binary_structure

from services.disk_mesh_validation import DiskMeshValidator,TOPOLOGY_BATCH_ROWS
from services.disk_volume import DiskVolume,volume_tiles
from services.disk_volume_transforms import disk_distance_transform
from services.model_service_fields import _raise_if_cancelled,set_generation_stage
from services.work_directory import disk_write_guard


def _flat_indices(core,shape):
    vectors=[np.arange(part.start,part.stop,dtype=np.int64) for part in core]
    x,y,z=np.meshgrid(*vectors,indexing="ij",sparse=True)
    return x*shape[1]*shape[2]+y*shape[2]+z


def enforce_disk_connectivity(binary, directory, method, direction, target, cancel_check=None):
    directory=Path(directory)
    labels=DiskVolume(directory/"components.npy",binary.shape,np.int64)
    axis={"X":0,"Y":1,"Z":2}.get(str(direction)[:1].upper(),2)
    plate=binary.shape[axis]-1 if str(direction).endswith("-") else 0
    structure=generate_binary_structure(3,1)
    with DiskMeshValidator(directory,(1,1,1),cancel_check) as forest:
        db=forest.connection
        db.execute("CREATE TABLE properties (id INTEGER PRIMARY KEY,plate INTEGER,first INTEGER)")
        db.execute("CREATE TABLE best (id INTEGER PRIMARY KEY,distance REAL,start INTEGER,end INTEGER)")
        next_id=1

        def union(a,b):
            a,size_a=forest._root(int(a))
            b,size_b=forest._root(int(b))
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
            local,count=label(binary.read(core),structure=structure)
            counts=np.bincount(local.ravel(),minlength=count+1)
            first=np.full(count+1,np.iinfo(np.int64).max,np.int64)
            np.minimum.at(first,local.ravel(),_flat_indices(core,binary.shape).ravel())
            anchored=set()
            if core[axis].start<=plate<core[axis].stop:
                anchored=set(np.unique(np.take(local,plate-core[axis].start,axis=axis)).tolist())
            with disk_write_guard(directory,(count+1)*160):
                for start in range(1,count+1,TOPOLOGY_BATCH_ROWS):
                    stop=min(count+1,start+TOPOLOGY_BATCH_ROWS)
                    db.executemany("INSERT INTO parents VALUES (?,?,?)",
                                   [(next_id+i-1,next_id+i-1,int(counts[i])) for i in range(start,stop)])
                    db.executemany("INSERT INTO properties VALUES (?,?,?)",
                                   [(next_id+i-1,int(i in anchored),int(first[i])) for i in range(start,stop)])
            forest.components+=count
            local=np.where(local,local+next_id-1,0).astype(np.int64)
            next_id+=count
            for dimension in range(3):
                if core[dimension].start==0:
                    continue
                before=list(core)
                before[dimension]=slice(core[dimension].start-1,core[dimension].start)
                previous=np.squeeze(labels.read(tuple(before)),axis=dimension)
                current=np.take(local,0,axis=dimension)
                active=(previous>0)&(current>0)
                pairs=np.unique(np.column_stack((previous[active],current[active])),axis=0)
                for a,b in pairs:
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
            components=roots(labels.read(core)).ravel()
            values=distances.read(core).ravel()
            destinations=nearest.read(core).ravel()
            positions=_flat_indices(core,binary.shape).ravel()
            active=(components!=0)&(components!=anchor)
            order=np.lexsort((positions[active],values[active],components[active]))
            ids=components[active][order]
            first=np.r_[True,ids[1:]!=ids[:-1]] if len(ids) else np.empty(0,bool)
            order=order[first]
            rows=[(int(component),float(distance),int(start),int(end)) for component,distance,start,end in
                  zip(components[active][order],values[active][order],positions[active][order],destinations[active][order])]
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
            dilated=binary_dilation(local,structure=structure)[1:-1,1:-1,1:-1]
            original=binary.read(core)
            added+=int(np.count_nonzero(dilated & ~original))
            binary.write(core,original | dilated)
        for volume in (bridges,distances,nearest,labels):
            volume.close()
        return dict(components=float(count),removed_voxels=0.,bridge_voxels=float(added))
