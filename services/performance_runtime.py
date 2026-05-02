from __future__ import annotations

import ctypes
import logging
import os
from dataclasses import dataclass

_log = logging.getLogger(__name__)


@dataclass(frozen=True)
class PerformanceSettings:
    profile: str
    vtk_threads: int
    cache_limit: int
    status_note: str
    priority_class: int | None = None
    nested_parallelism: bool = False


_WINDOWS_PRIORITY = {
    "normal": 0x00000020,
    "performance": 0x00008000,
    "max": 0x00000080,
}


def settings_for_profile(profile: str) -> PerformanceSettings:
    cpu_count = max(1, os.cpu_count() or 1)
    profile_key = (profile or "normal").strip().lower()

    if profile_key == "max":
        return PerformanceSettings(
            profile="Max",
            vtk_threads=cpu_count,
            cache_limit=64,
            status_note="Max performance uses most available CPU and memory resources.",
            priority_class=_WINDOWS_PRIORITY["max"],
            nested_parallelism=True,
        )

    if profile_key == "performance":
        return PerformanceSettings(
            profile="Performance",
            vtk_threads=cpu_count,
            cache_limit=36,
            status_note="Performance mode prioritizes speed and parallel execution.",
            priority_class=_WINDOWS_PRIORITY["performance"],
            nested_parallelism=True,
        )

    return PerformanceSettings(
        profile="Normal",
        vtk_threads=max(1, cpu_count // 2),
        cache_limit=18,
        status_note="Normal mode balances responsiveness and resource usage.",
        priority_class=_WINDOWS_PRIORITY["normal"],
        nested_parallelism=False,
    )


def configure_runtime(profile: str) -> PerformanceSettings:
    settings = settings_for_profile(profile)

    try:
        import vtk

        vtk.vtkMultiThreader.SetGlobalDefaultNumberOfThreads(int(settings.vtk_threads))
        try:
            vtk.vtkSMPTools.Initialize(int(settings.vtk_threads))
        except Exception:
            _log.debug("vtkSMPTools could not be initialized.", exc_info=True)

        try:
            vtk.vtkSMPTools.SetNestedParallelism(bool(settings.nested_parallelism))
        except Exception:
            _log.debug("vtkSMPTools nested parallelism could not be set.", exc_info=True)
    except Exception:
        _log.debug("vtkMultiThreader thread count could not be set.", exc_info=True)

    if os.name == "nt" and settings.priority_class is not None:
        try:
            handle = ctypes.windll.kernel32.GetCurrentProcess()
            ctypes.windll.kernel32.SetPriorityClass(handle, int(settings.priority_class))
        except Exception:
            _log.debug("Process priority class could not be set.", exc_info=True)

    return settings
