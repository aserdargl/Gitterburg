"""Lifetime-owned full-resolution scalar fields with bounded trilinear sampling."""

from pathlib import Path
from weakref import finalize

import numpy as np

from core.acceleration_settings import current_acceleration_settings
from core.rust_backend import RustGridBackend
from services.disk_volume import DiskVolume
from services.work_directory import temporary_work_directory

_RUST_SAMPLER = RustGridBackend()


def sample_disk_volume(volume, coordinates, *, mode="constant", cval=0.):
    if (
        isinstance(volume, DiskVolume)
        and volume.dtype == np.float32
        and mode in {"nearest", "constant"}
        and current_acceleration_settings().rust_enabled
    ):
        with volume.read_mapping() as mapping:
            native = _RUST_SAMPLER.sample_scalar_volume(mapping, tuple(coordinates), mode, cval, disk=True)
        if native is not None:
            return native

    shape=np.broadcast_shapes(*(axis.shape for axis in coordinates))
    points=np.column_stack([np.broadcast_to(axis,shape).ravel() for axis in coordinates]).astype(np.float64)
    inside=np.all((points>=0)&(points<=np.asarray(volume.shape)-1),axis=1)
    points=np.clip(points,0,np.asarray(volume.shape)-1)
    lower=np.floor(points).astype(np.int64)
    fraction=points-lower
    output=np.zeros(len(points),np.float64)
    for x in range(2):
        for y in range(2):
            for z in range(2):
                direction=np.asarray((x,y,z))
                indices=np.minimum(lower+direction,np.asarray(volume.shape)-1)
                weight=np.prod(np.where(direction,fraction,1-fraction),axis=1)
                output+=weight*volume.read_points(indices)
    if mode=="constant":
        output[~inside]=cval
    return output.reshape(shape).astype(np.float32)


class DiskScalarField:
    def __init__(self,shape):
        self._directory=temporary_work_directory(prefix="gitterburg-scalar-field-")
        self._cleanup=finalize(self,self._directory.cleanup)
        try:
            self.volume=DiskVolume(Path(self._directory.name)/"field.npy",shape,np.float32)
        except BaseException:
            self.close()
            raise
        self.shape=self.volume.shape

    def __setitem__(self,selection,values):
        self.volume.write(selection,values)

    def sample(self,coordinates,*,mode="constant",cval=0.):
        return sample_disk_volume(self.volume,coordinates,mode=mode,cval=cval)

    def close(self):
        self._cleanup()


class ConstantScalarField:
    def __init__(self,value,shape):
        self.value,self.shape=float(value),tuple(shape)

    def read(self,selection):
        shape=tuple(len(range(*part.indices(n))) for part,n in zip(selection,self.shape) if isinstance(part,slice))
        return np.full(shape,self.value,np.float32)

    def sample(self,coordinates,*,mode="nearest",cval=0.):
        return np.full(np.broadcast_shapes(*(axis.shape for axis in coordinates)),self.value,np.float32)
