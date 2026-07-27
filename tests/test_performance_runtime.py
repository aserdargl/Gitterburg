from __future__ import annotations

import os
import sys
import unittest
from unittest.mock import MagicMock, call, patch

from services.performance_constants import DEFAULT_PERFORMANCE_PROFILE
from services.performance_runtime import (
    _configure_vtk,
    configure_runtime,
    settings_for_profile,
)
from services.system_resources import SystemResources


class PerformanceRuntimeTest(unittest.TestCase):
    """Protect hardware-aware generation runtime settings."""

    def test_max_profile_uses_all_cpus_and_available_memory(self) -> None:
        """Max must scale CPU and cache capacity from current hardware."""
        resources = SystemResources(24, 32 * 1024 ** 3, 20 * 1024 ** 3)
        settings = settings_for_profile("Max", resources)
        self.assertEqual(24, settings.vtk_threads)
        self.assertEqual(12 * 1024 ** 3, settings.cache_byte_limit)
        self.assertGreater(settings.generation_target_voxels, 2_000_000)

    def test_default_profile_is_max(self) -> None:
        """New generation sessions must default to the hardware-aware Max profile."""
        self.assertEqual("Max", DEFAULT_PERFORMANCE_PROFILE)

    def test_runtime_configures_native_thread_counts(self) -> None:
        """Runtime configuration must update native CPU thread pools."""
        resources = SystemResources(12, 16 * 1024 ** 3, 10 * 1024 ** 3)
        with (
            patch("services.performance_runtime.current_system_resources", return_value=resources),
            patch("services.performance_runtime._configure_vtk"),
            patch("services.performance_runtime._configure_process_priority"),
            patch("services.performance_runtime._limit_loaded_threadpools"),
        ):
            configure_runtime("Max")
        self.assertEqual("12", os.environ["OMP_NUM_THREADS"])
        self.assertEqual("12", os.environ["RAYON_NUM_THREADS"])

    def test_vtk_uses_std_thread_backend_when_available(self) -> None:
        """Shared mesh extraction must activate VTK's parallel backend."""
        vtk = _vtk_module(True)
        with patch.dict(sys.modules, {"vtk": vtk}):
            _configure_vtk(settings_for_profile("Max", _resources()))
        vtk.vtkSMPTools.SetBackend.assert_called_once_with("STDThread")
        vtk.vtkSMPTools.Initialize.assert_called_once_with(12)

    def test_vtk_falls_back_to_sequential_backend(self) -> None:
        """Unsupported VTK builds must preserve a usable CPU fallback."""
        vtk = _vtk_module(False)
        with patch.dict(sys.modules, {"vtk": vtk}):
            _configure_vtk(settings_for_profile("Max", _resources()))
        self.assertEqual(
            [call("STDThread"), call("Sequential")],
            vtk.vtkSMPTools.SetBackend.call_args_list,
        )

def _resources() -> SystemResources:
    return SystemResources(12, 16 * 1024 ** 3, 10 * 1024 ** 3)


def _vtk_module(parallel_available: bool) -> MagicMock:
    vtk = MagicMock()
    vtk.vtkSMPTools.SetBackend.side_effect = [parallel_available, True]
    return vtk


if __name__ == "__main__":
    unittest.main()
