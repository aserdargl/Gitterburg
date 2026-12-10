"""Bounded reads and writes of scalar volumes with short-lived file mappings."""

from contextlib import contextmanager
from itertools import product
from math import prod
from numbers import Integral, Real
from pathlib import Path

import numpy as np

from core.rust_backend import RustGridBackend
from services.model_service_fields import _raise_if_cancelled
from services.work_directory import disk_write_guard

_RUST_DISK = RustGridBackend()


def _gaussian_half_kernel(sigma, radius):
    offsets = np.arange(-radius, radius + 1, dtype=np.int64)
    density = np.exp((-0.5 / (sigma * sigma)) * np.square(offsets))
    normalized = density / density.sum()
    return np.ascontiguousarray(normalized[:radius + 1], dtype=np.float64)


def volume_tiles(shape, target, halo=(0,0,0)):
    sizes = list(shape)
    while prod(min(n,s)+2*h for n,s,h in zip(shape,sizes,halo)) > target:
        axis = max(range(3), key=lambda i: sizes[i] if sizes[i]>1 else 0)
        if sizes[axis] <= 1:
            raise ValueError("The filter halo exceeds the bounded working set; reduce its radius.")
        sizes[axis] = max(1,(sizes[axis]+1)//2)
    for starts in product(*(range(0,n,size) for n,size in zip(shape,sizes))):
        yield tuple(slice(start,min(n,start+size)) for start,n,size in zip(starts,shape,sizes))


class DiskVolume:
    def __init__(self, path, shape, dtype=np.float32):
        self.path, self.shape, self.dtype = Path(path), tuple(int(n) for n in shape), np.dtype(dtype)
        self.size = prod(self.shape)
        with disk_write_guard(self.path.parent,self.size*self.dtype.itemsize+512):
            mapping = np.lib.format.open_memmap(self.path,mode="w+",dtype=self.dtype,shape=self.shape)
            mapping._mmap.close()

    @contextmanager
    def read_mapping(self):
        """Borrow a read-only view for a synchronous calculation."""
        mapping = np.load(self.path, mmap_mode="r", allow_pickle=False)
        try:
            yield np.asarray(mapping)
        finally:
            mapping._mmap.close()

    def read(self, selection):
        with self.read_mapping() as mapping:
            return np.array(mapping[selection])

    def write(self, selection, values):
        # The file was allocated at full size (and checked against the disk
        # reserve) on creation; writes never grow it. Writers own disjoint
        # selections, so block workers write concurrently without the global
        # write lock.
        mapping = np.load(self.path,mmap_mode="r+",allow_pickle=False)
        try:
            mapping[selection] = values
        finally:
            mapping._mmap.close()

    def flat_read(self, start, stop):
        mapping = np.load(self.path,mmap_mode="r",allow_pickle=False)
        try:
            return np.array(mapping.reshape(-1)[start:stop])
        finally:
            mapping._mmap.close()

    def flat_write(self, start, values):
        with disk_write_guard(self.path.parent,0):
            mapping = np.load(self.path,mmap_mode="r+",allow_pickle=False)
            try:
                mapping.reshape(-1)[start:start+values.size] = values.reshape(-1)
            finally:
                mapping._mmap.close()

    def copy_from(self, source, target, cancel_check=None):
        for start in range(0,self.size,target):
            _raise_if_cancelled(cancel_check)
            self.flat_write(start,source.flat_read(start,min(start+target,self.size)))

    def read_points(self, coordinates):
        return self.read(tuple(np.asarray(coordinates).T))

    def write_points(self, coordinates, values):
        self.write(tuple(np.asarray(coordinates).T),values)

    def halo(self, core, widths, mode="wrap"):
        indices = []
        valid=[]
        for part,n,width in zip(core,self.shape,widths):
            axis = np.arange(part.start-width,part.stop+width)
            valid.append((axis>=0)&(axis<n))
            if mode == "wrap":
                axis %= n
            elif mode == "reflect":
                axis %= 2*n
                axis = np.where(axis>=n,2*n-1-axis,axis)
            elif mode in {"nearest","constant"}:
                axis = np.clip(axis,0,n-1)
            else:
                raise ValueError(f"Unsupported disk filter boundary: {mode}")
            indices.append(axis)
        values=self.read(np.ix_(*indices))
        if mode=="constant":
            x,y,z=np.meshgrid(*valid,indexing="ij",sparse=True)
            values=np.where(x&y&z,values,0).astype(self.dtype)
        return values

    def random_normal(self, rng, target, cancel_check=None):
        for start in range(0,self.size,target):
            _raise_if_cancelled(cancel_check)
            values = rng.standard_normal(min(target,self.size-start), dtype=self.dtype)
            self.flat_write(start,values)

    def normalize(self, target, cancel_check=None):
        total = 0.
        for start in range(0,self.size,target):
            _raise_if_cancelled(cancel_check)
            total += float(np.sum(self.flat_read(start,min(start+target,self.size)),dtype=np.float64))
        mean = total/self.size
        square = 0.
        for start in range(0,self.size,target):
            _raise_if_cancelled(cancel_check)
            values = self.flat_read(start,min(start+target,self.size))
            values -= mean
            self.flat_write(start,values)
            square += float(np.sum(values.astype(np.float64)**2))
        deviation = (square/self.size)**.5
        if deviation > 1e-8:
            for start in range(0,self.size,target):
                _raise_if_cancelled(cancel_check)
                values = self.flat_read(start,min(start+target,self.size))/deviation
                self.flat_write(start,values)

    def gaussian(self, sigma, mode, target, cancel_check=None):
        radius = int(4 * float(sigma) + 0.5)
        native = None
        if (
            len(self.shape) == 3
            and self.dtype in (np.float32, np.float64)
            and isinstance(sigma, Real)
            and 0.0 < sigma
            and mode in ("wrap", "reflect", "nearest", "constant")
        ):
            native = _RUST_DISK.disk_gaussian_filter()
        weights = None
        if native is None:
            from scipy.ndimage import gaussian_filter1d

        for axis in range(3):
            temporary = DiskVolume(
                self.path.with_name(self.path.stem + f"-filter-{axis}.npy"), self.shape, self.dtype,
            )
            widths = tuple(radius if i == axis else 0 for i in range(3))
            try:
                for core in volume_tiles(self.shape, target, widths):
                    _raise_if_cancelled(cancel_check)
                    shape = tuple(part.stop - part.start for part in core)
                    if native is not None:
                        if weights is None:
                            weights = _gaussian_half_kernel(sigma, radius)
                        origin = tuple(part.start for part in core)
                        with self.read_mapping() as source:
                            filtered = native(source, origin, shape, axis, weights, mode)
                    else:
                        local = self.halo(core, widths, mode)
                        filtered = gaussian_filter1d(local, sigma, axis=axis, mode=mode)
                        selection = tuple(slice(width, width + size) for width, size in zip(widths, shape))
                        filtered = filtered[selection]
                    temporary.write(core, filtered)
                temporary.path.replace(self.path)
            finally:
                temporary.close()

    def quantile(self, fraction, target, mask=None, cancel_check=None, *,method="linear"):
        """Select exact masked order statistics by bounded IEEE radix scans."""
        native = self._native_quantile(fraction, target, mask, cancel_check, method)
        if native is not None:
            return native

        count=0
        for start in range(0,self.size,target):
            _raise_if_cancelled(cancel_check)
            stop=min(start+target,self.size)
            values=self.flat_read(start,stop)
            if mask is not None:
                values=values[mask.flat_read(start,stop)]
            if np.isnan(values).any():
                return float("nan")
            count+=len(values)
        if not count:
            raise ValueError("Boundary mask contains no valid voxels.")
        position=(max(0,min(count-1,int(np.ceil(float(fraction)*count))-1)) if method=="inverted_cdf"
                  else float(fraction)*(count-1))

        def select(rank):
            unsigned=np.uint32 if self.dtype.itemsize==4 else np.uint64
            floating=np.float32 if self.dtype.itemsize==4 else np.float64
            bits=self.dtype.itemsize*8
            sign=unsigned(1 << (bits-1))
            prefix=0
            for shift in range(bits-8,-1,-8):
                histogram=np.zeros(256,np.int64)
                for start in range(0,self.size,target):
                    _raise_if_cancelled(cancel_check)
                    stop=min(start+target,self.size)
                    values=self.flat_read(start,stop).astype(floating,copy=False)
                    if mask is not None:
                        values=values[mask.flat_read(start,stop)]
                    raw=values.view(unsigned)
                    ordered=np.where(raw & sign,~raw,raw ^ sign)
                    if shift<bits-8:
                        ordered=ordered[(ordered >> unsigned(shift+8))==unsigned(prefix)]
                    digit=((ordered >> unsigned(shift)) & unsigned(255)).astype(np.int64)
                    histogram+=np.bincount(digit,minlength=256)
                cumulative=np.cumsum(histogram)
                chosen=int(np.searchsorted(cumulative,rank,side="right"))
                rank-=int(cumulative[chosen-1]) if chosen else 0
                prefix=(prefix<<8)|chosen
            ordered=unsigned(prefix)
            raw=(ordered ^ sign) if ordered & sign else ~ordered
            return float(np.asarray([raw],unsigned).view(floating)[0])

        low=int(np.floor(position))
        high=int(np.ceil(position))
        a=select(low)
        return a if low==high else a+(select(high)-a)*(position-low)

    def _native_quantile(self, fraction, target, mask, cancel_check, method):
        if self.dtype not in (np.float32, np.float64) or method not in ("linear", "inverted_cdf"):
            return None
        if mask is not None and (not isinstance(mask, DiskVolume) or mask.dtype != np.bool_ or mask.size != self.size):
            return None
        if not isinstance(fraction, Real) or not 0.0 <= fraction <= 1.0:
            return None
        if not isinstance(target, Integral) or target <= 0:
            return None

        def read_batch(start, stop):
            _raise_if_cancelled(cancel_check)
            values = self.flat_read(start, stop)
            active = mask.flat_read(start, stop) if mask is not None else None
            return values, active

        return _RUST_DISK.disk_volume_quantile(
            self.dtype.itemsize, self.size, int(target), float(fraction), method, read_batch,
        )

    def close(self):
        self.path.unlink(missing_ok=True)
