"""Global separable FFT and Euclidean-distance transforms with bounded line batches."""

from itertools import product
from math import prod

import numpy as np
from scipy.fft import fft, ifft

from services.disk_volume import DiskVolume
from services.model_service_fields import _raise_if_cancelled


def line_batches(shape, axis, target):
    sizes = list(shape)
    while prod(sizes)>target:
        candidates = [i for i in range(3) if i!=axis and sizes[i]>1]
        if not candidates:
            raise ValueError("The transform axis exceeds the working-memory budget.")
        i=max(candidates,key=lambda i:sizes[i])
        sizes[i]=max(1,(sizes[i]+1)//2)
    ranges=[(0,) if i==axis else range(0,n,size) for i,(n,size) in enumerate(zip(shape,sizes))]
    for starts in product(*ranges):
        yield tuple(slice(start,min(n,start+size)) for start,n,size in zip(starts,shape,sizes))


def disk_fft(source, path, target, cancel_check=None, inverse=False):
    current=source
    for axis in range(3):
        output=DiskVolume(str(path)+f"-axis{axis}.npy",source.shape,np.complex128)
        for core in line_batches(source.shape,axis,target):
            _raise_if_cancelled(cancel_check)
            values=current.read(core)
            output.write(core,(ifft if inverse else fft)(values,axis=axis,workers=1))
        if current is not source:
            current.close()
        current=output
    return current


def _distance_lines(cost,spacing=1.):
    """Lower envelopes of squared-distance parabolas, column by column."""
    length,columns=cost.shape
    vertices=np.zeros((length,columns),np.int64)
    intersections=np.full((length+1,columns),np.inf)
    intersections[0]=-np.inf
    levels=np.full(columns,-1,np.int64)
    weight=float(spacing)**2
    for q in range(length):
        active=np.flatnonzero(np.isfinite(cost[q]))
        fresh=active[levels[active]<0]
        vertices[0,fresh]=q
        levels[fresh]=0
        active=active[~np.isin(active,fresh,assume_unique=True)]
        if not len(active):
            continue
        while True:
            previous=vertices[levels[active],active]
            crossing=((cost[q,active]+weight*q*q)-(cost[previous,active]+weight*previous*previous))/(2*weight*(q-previous))
            back=crossing<=intersections[levels[active],active]
            if not np.any(back):
                break
            levels[active[back]]-=1
        levels[active]+=1
        vertices[levels[active],active]=q
        intersections[levels[active],active]=crossing
        intersections[levels[active]+1,active]=np.inf
    valid=levels>=0
    ids=np.arange(columns)
    levels.fill(0)
    distance=np.full(cost.shape,np.inf)
    nearest=np.zeros(cost.shape,np.int64)
    for q in range(length):
        while True:
            ahead=valid & (intersections[levels+1,ids]<q)
            if not np.any(ahead):
                break
            levels[ahead]+=1
        source=vertices[levels,ids]
        distance[q,valid]=weight*(q-source[valid])**2+cost[source[valid],ids[valid]]
        nearest[q]=source
    return distance,nearest


def disk_distance_transform(binary, path, target, cancel_check=None, *, return_nearest=False,sampling=(1.,1.,1.)):
    cost=DiskVolume(str(path)+"-cost.npy",binary.shape,np.float64)
    nearest=DiskVolume(str(path)+"-nearest.npy",binary.shape,np.int64) if return_nearest else None
    any_background=False
    for start in range(0,binary.size,target):
        _raise_if_cancelled(cancel_check)
        stop=min(start+target,binary.size)
        values=binary.flat_read(start,stop)
        any_background |= bool(np.any(~values.astype(bool)))
        cost.flat_write(start,np.where(values,np.inf,0.))
        if nearest is not None:
            nearest.flat_write(start,np.arange(start,stop,dtype=np.int64))
    if not any_background:
        # scipy's EDT uses a virtual background voxel at (-1,0,0) when the
        # entire volume is foreground. Preserve this global boundary case.
        for start in range(0,binary.size,target):
            _raise_if_cancelled(cancel_check)
            stop=min(start+target,binary.size)
            coordinates=np.unravel_index(np.arange(start,stop),binary.shape)
            values=sum(((coordinate+(axis==0))*sampling[axis])**2
                       for axis,coordinate in enumerate(coordinates))
            cost.flat_write(start,np.sqrt(values))
            if nearest is not None:
                nearest.flat_write(start,np.full(stop-start,-1,np.int64))
        return cost,nearest
    for axis in range(3):
        output=DiskVolume(str(path)+f"-distance{axis}.npy",binary.shape,np.float64)
        next_nearest=DiskVolume(str(path)+f"-nearest{axis}.npy",binary.shape,np.int64) if nearest else None
        for core in line_batches(binary.shape,axis,target):
            _raise_if_cancelled(cancel_check)
            values=np.moveaxis(cost.read(core),axis,0)
            distance,indices=_distance_lines(values.reshape(values.shape[0],-1),sampling[axis])
            output.write(core,np.moveaxis(distance.reshape(values.shape),0,axis))
            if nearest is not None:
                sources=np.moveaxis(nearest.read(core),axis,0).reshape(values.shape[0],-1)
                chosen=np.take_along_axis(sources,indices,axis=0).reshape(values.shape)
                next_nearest.write(core,np.moveaxis(chosen,0,axis))
        cost.close()
        cost=output
        if nearest is not None:
            nearest.close()
            nearest=next_nearest
    for start in range(0,binary.size,target):
        _raise_if_cancelled(cancel_check)
        values=cost.flat_read(start,min(start+target,binary.size))
        cost.flat_write(start,np.sqrt(values))
    return cost,nearest
