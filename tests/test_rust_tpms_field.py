from __future__ import annotations

import importlib
import unittest
from unittest.mock import patch

import numpy as np

import core.libraries as libraries
from core.acceleration_settings import set_rust_acceleration_enabled
from core.rust_backend import RustGridBackend


def _native_module():
    try:
        return importlib.import_module("gitterburg_accel")
    except ImportError:
        return None


class _RustFieldBackendStub:
    def __init__(self, result: np.ndarray | None) -> None:
        self.result = result
        self.calls: list[tuple[str, tuple[int, ...]]] = []

    def evaluate_tpms_field(self, name, x_grid, _y_grid, _z_grid):
        self.calls.append((name, x_grid.shape))
        return self.result


class RustTpmsFieldTests(unittest.TestCase):
    """Protect the shared desktop/browser TPMS acceleration path."""

    def tearDown(self) -> None:
        set_rust_acceleration_enabled(False)

    def test_shared_library_prefers_rust_field(self) -> None:
        """A native result must prevent the retired Python calculation path."""
        expected = np.full((2, 2, 2), 7.0, dtype=np.float32)
        backend = _RustFieldBackendStub(expected)
        grids = _phase_grids()
        with patch.object(libraries, "_RUST_FIELD_BACKEND", backend):
            with patch.object(libraries, "_ne_eval", side_effect=AssertionError("old path restored")):
                actual = libraries.tpms_library("Gyroid", *grids)
        np.testing.assert_array_equal(expected, actual)

    def test_unavailable_rust_field_uses_existing_fallback(self) -> None:
        """An unavailable native module must preserve the proven field values."""
        backend = _RustFieldBackendStub(None)
        grids = _phase_grids()
        expected = libraries.TPMS_FUNCTIONS["Gyroid"](*grids)
        with patch.object(libraries, "_RUST_FIELD_BACKEND", backend):
            with patch.object(libraries, "_ne_eval", return_value=None):
                actual = libraries.tpms_library("Gyroid", *grids)
        np.testing.assert_allclose(expected, actual)

    def test_legacy_name_reaches_rust_as_canonical_name(self) -> None:
        """Legacy UI labels must not create a second native formula path."""
        backend = _RustFieldBackendStub(np.zeros((2, 2, 2), dtype=np.float32))
        with patch.object(libraries, "_RUST_FIELD_BACKEND", backend):
            libraries.tpms_library("Schwarz P", *_phase_grids())
        self.assertEqual("S. Primitive", backend.calls[0][0])

    def test_wrapper_passes_contiguous_float32_grids(self) -> None:
        """The PyO3 boundary must receive one stable array representation."""
        module = _NativeModuleStub()
        with patch("core.acceleration_settings.importlib.util.find_spec", return_value=object()):
            set_rust_acceleration_enabled(True)
        result = RustGridBackend(module).evaluate_tpms_field("Gyroid", *_phase_grids())
        self.assertEqual(np.float32, module.dtypes[0])
        self.assertTrue(all(module.contiguous))
        self.assertEqual((2, 2, 2), result.shape)

    @unittest.skipUnless(
        hasattr(_native_module(), "evaluate_tpms_field"),
        "Rust TPMS kernel is not built",
    )
    def test_native_fields_match_numpy_catalog(self) -> None:
        """Every native TPMS formula must match the existing reference catalog."""
        module = _native_module()
        grids = _phase_grids()
        for name, reference in libraries.TPMS_FUNCTIONS.items():
            with self.subTest(name=name):
                actual = module.evaluate_tpms_field(name, *grids)
                np.testing.assert_allclose(reference(*grids), actual, rtol=3e-5, atol=3e-5)


class _NativeModuleStub:
    def evaluate_tpms_field(self, _name, *grids):
        self.dtypes = [grid.dtype for grid in grids]
        self.contiguous = [grid.flags.c_contiguous for grid in grids]
        return np.zeros(grids[0].shape, dtype=np.float32)


def _phase_grids() -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    axis = np.linspace(0.0, np.pi, 2, dtype=np.float32)
    return tuple(np.meshgrid(axis, axis, axis, indexing="ij"))
