"""Build signed depth, muscle and bone grids in the pinned atlas coordinate system."""
import sys
from pathlib import Path

import numpy as np
import pyvista as pv
from scipy import ndimage as ndi
from vtkmodules.vtkImagingStencil import vtkPolyDataToImageStencil, vtkImageStencilToImage
from vtkmodules.util.numpy_support import vtk_to_numpy

ROOT = Path(__file__).resolve().parents[1] / "assets/anatomy"
STEP = 2.0


def voxelize(points, faces, shape):
    """Vote on parity from three directions to limit leaks through open atlas seams."""
    vote = np.zeros(shape, dtype=np.uint8)
    for order in ((0, 1, 2), (1, 2, 0), (2, 0, 1)):
        sizes = tuple(shape[i] for i in order)
        source = vtkPolyDataToImageStencil()
        source.SetInputData(pv.PolyData.from_regular_faces(points[:, order], faces))
        source.SetOutputWholeExtent(0, sizes[0]-1, 0, sizes[1]-1, 0, sizes[2]-1)
        image = vtkImageStencilToImage()
        image.SetInputConnection(source.GetOutputPort())
        image.SetInsideValue(1)
        image.SetOutsideValue(0)
        image.SetOutputScalarTypeToUnsignedChar()
        image.Update()
        values = vtk_to_numpy(image.GetOutput().GetPointData().GetScalars()).reshape(sizes, order="F")
        vote += values.transpose(np.argsort(order))
    return vote >= 2


def add(dest, points, faces):
    start = np.maximum(0, np.floor(points.min(0)).astype(int)-1)
    end = np.minimum(dest.shape, np.ceil(points.max(0)).astype(int)+2)
    if np.any(end <= start):
        return
    slices = tuple(map(slice, start, end))
    dest[slices] |= voxelize(points-start, faces, end-start)


def build(path):
    arrays = {"step": STEP}
    with np.load(path) as muscles, np.load(ROOT/"skin.npz") as skin, np.load(ROOT/"atlas.npz") as atlas:
        for key in sorted(skin.files):
            if not key.startswith("p"):
                continue
            region = key[1:]
            points = skin[key]
            origin = np.floor(points.min(0)/STEP)*STEP - 4*STEP
            shape = np.ceil((points.max(0)-origin)/STEP).astype(int)+5
            outer = voxelize((points-origin)/STEP, skin["f"+region], shape)
            outer = ndi.binary_fill_holes(ndi.binary_closing(outer, iterations=2))
            labels, _ = ndi.label(outer)
            outer = labels == (np.bincount(labels.ravel())[1:].argmax()+1)
            del labels
            inside = ndi.distance_transform_edt(outer).astype("f4")
            inside -= ndi.distance_transform_edt(~outer).astype("f4")
            inside -= np.sign(inside)*.5
            depth = ndi.gaussian_filter(inside * STEP, .85)
            depth = np.clip(np.rint(depth*8), -127, 127).astype("i1")
            muscle = np.zeros(shape, bool)
            bone = np.zeros(shape, bool)
            for name in muscles.files:
                # A muscle can cross a region boundary (e.g. neck to trunk).
                if name.startswith("p"):
                    add(muscle, (muscles[name]-origin)/STEP, muscles["f"+name[1:]])
            for name in atlas.files:
                if name.startswith("p") and int(name[1:]) < 277:
                    add(bone, (atlas[name]-origin)/STEP, atlas["f"+name[1:]])
            muscle &= outer & ~bone
            arrays["origin"+region] = origin
            arrays["depth"+region] = depth
            arrays["muscle"+region] = np.packbits(muscle)
            arrays["bone"+region] = np.packbits(bone)
            print(region, shape, np.count_nonzero(outer), np.count_nonzero(muscle), flush=True)
    np.savez_compressed(ROOT/"volumes.npz", **arrays)


if __name__ == "__main__":
    build(sys.argv[1])
