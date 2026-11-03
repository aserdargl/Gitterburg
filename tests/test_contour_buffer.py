"""VTK buffers preserve padding, scalar ordering, and NumPy ownership."""

import gc
from itertools import product
import weakref

import numpy as np
import pytest
from vtkmodules.util.numpy_support import vtk_to_numpy

from core.analysis import _contour_buffer, _partition_image


@pytest.mark.parametrize("flags", product((0, 1), repeat=6))
def test_all_partition_seals_match_original_padding(flags):
    field = np.arange(120, dtype=np.float64).reshape(4, 5, 6)[::-1, ::2, :]
    padding = tuple(zip(flags[::2], flags[1::2]))
    actual = _contour_buffer(field, padding)
    expected = np.pad(field.astype(np.float32), padding, constant_values=1.)
    np.testing.assert_array_equal(actual, expected)
    assert actual.flags.f_contiguous
    assert not np.shares_memory(actual, field)


def test_vtk_owns_scalars_independently_of_temporary_numpy_buffer():
    shape = (3, 4, 5)
    field = np.arange(np.prod(shape), dtype=np.float32).reshape(shape)
    axes = [np.arange(size, dtype=np.float32) for size in shape]
    coordinates = np.meshgrid(*axes, indexing="ij")
    padding = ((1, 1),) * 3
    buffer = _contour_buffer(field, padding)
    expected = buffer.ravel(order="F").copy()
    owner = weakref.ref(buffer)
    image = _partition_image(buffer, coordinates, padding, (1., 1., 1.))
    del buffer
    field.fill(-100)
    gc.collect()
    assert owner() is None
    np.testing.assert_array_equal(vtk_to_numpy(image.GetPointData().GetScalars()), expected)
