import numpy as np
import pytest
from scipy.ndimage import map_coordinates

from services import mesh_scalar_sampling


@pytest.mark.parametrize("native", [False, True])
def test_sample_mesh_vertices_with_strides_and_collapsed_extent(native, monkeypatch):
    field = np.arange(24, dtype=np.float32).reshape(4, 6, 1)[::2, ::-1]
    points = np.array(
        [[-1, 1, 0], [3, 5, 8], [0.75, 2.5, 1], [1.5, 4, 1]],
        dtype=np.float32,
    )[::-1]
    lower = np.array([0, 1, 1], dtype=np.float32)
    upper = np.array([3, 5, 1], dtype=np.float32)

    backend = mesh_scalar_sampling._RUST_SAMPLER
    if native:
        extension = pytest.importorskip("gitterburg_accel")
        if not hasattr(extension, "sample_mesh_scalar_field"):
            pytest.skip("Rust extension predates mesh scalar sampling")
        # Exercise the native bridge regardless of the user's acceleration preference.
        monkeypatch.setattr(backend, "_field_function", lambda name: getattr(extension, name))
        assert backend.sample_mesh_scalar_field(field, points, lower, upper) is not None
    else:
        monkeypatch.setattr(backend, "sample_mesh_scalar_field", lambda *args: None)

    result = mesh_scalar_sampling.sample_volume_field(field, points, lower, upper)
    indices = ([0.5, 0.25, 1.0, 0.0], [3.75, 1.875, 5.0, 0.0], [0.0] * 4)
    expected = map_coordinates(field, indices, order=1, mode="nearest")
    np.testing.assert_array_equal(result, expected)
    assert result.dtype == np.float32
