from __future__ import annotations

import ctypes
import logging
import os
from dataclasses import dataclass

from services.performance_constants import (
    DEFAULT_PERFORMANCE_PROFILE,
    GENERATION_BYTES_PER_VOXEL_ESTIMATE,
    MAX_GENERATION_TARGET_VOXELS,
    MAX_MEMORY_RATIO,
    MAX_PROFILE,
    MEMORY_RESERVE_BYTES,
    MIN_CACHE_BYTES,
    MIN_GENERATION_TARGET_VOXELS,
    NATIVE_THREAD_ENVIRONMENT_KEYS,
    NORMAL_MEMORY_RATIO,
    NORMAL_PROFILE,
    PERFORMANCE_MEMORY_RATIO,
    PERFORMANCE_PROFILE,
    VTK_FALLBACK_BACKEND,
    VTK_PARALLEL_BACKEND,
)
from services.system_resources import SystemResources, current_system_resources

_log = logging.getLogger(__name__)
_ACTIVE_SETTINGS: PerformanceSettings | None = None
_THREADPOOL_LIMITER = None


@dataclass(frozen=True)
class PerformanceSettings:
    profile: str
    vtk_threads: int
    cache_limit: int
    cache_byte_limit: int
    status_note: str
    priority_class: int | None = None
    nested_parallelism: bool = False
    available_memory_bytes: int = 0
    generation_target_voxels: int = MIN_GENERATION_TARGET_VOXELS


_WINDOWS_PRIORITY = {
    "normal": 0x00000020,
    "performance": 0x00008000,
    "max": 0x00000080,
}


def settings_for_profile(
    profile: str,
    resources: SystemResources | None = None,
) -> PerformanceSettings:
    """Resolve a hardware-aware runtime profile."""
    hardware = resources or current_system_resources()
    key = (profile or DEFAULT_PERFORMANCE_PROFILE).strip().lower()
    cache_bytes = _cache_bytes(key, hardware.available_memory_bytes)
    return _settings(key, hardware, cache_bytes)


def configure_runtime(profile: str) -> PerformanceSettings:
    """Apply CPU, memory, VTK, and native thread-pool settings."""
    global _ACTIVE_SETTINGS
    settings = settings_for_profile(profile)
    _ACTIVE_SETTINGS = settings
    _configure_native_threads(settings.vtk_threads)
    _configure_vtk(settings)
    _configure_process_priority(settings)
    return settings


def current_generation_target_voxels() -> int:
    """Return the active hardware-aware streamed-generation chunk size."""
    return current_performance_settings().generation_target_voxels


def current_performance_settings() -> PerformanceSettings:
    """Return the active runtime settings without reconfiguring native libraries."""
    return _ACTIVE_SETTINGS or settings_for_profile(DEFAULT_PERFORMANCE_PROFILE)


def _configure_vtk(settings: PerformanceSettings) -> None:
    try:
        import vtk

        _select_vtk_backend(vtk)
        vtk.vtkMultiThreader.SetGlobalDefaultNumberOfThreads(int(settings.vtk_threads))
        vtk.vtkSMPTools.Initialize(int(settings.vtk_threads))
        vtk.vtkSMPTools.SetNestedParallelism(bool(settings.nested_parallelism))
    except Exception:
        _log.debug("VTK thread settings could not be applied.", exc_info=True)


def _select_vtk_backend(vtk: object) -> str:
    tools = vtk.vtkSMPTools
    if tools.SetBackend(VTK_PARALLEL_BACKEND):
        return str(tools.GetBackend())
    tools.SetBackend(VTK_FALLBACK_BACKEND)
    return str(tools.GetBackend())


def _configure_process_priority(settings: PerformanceSettings) -> None:
    if os.name == "nt" and settings.priority_class is not None:
        try:
            # A private WinDLL keeps these prototypes local: other modules set
            # GetCurrentProcess.restype to c_void_p on the shared windll, so the
            # pseudo-handle came back as a 64-bit unsigned int that the untyped
            # SetPriorityClass call could not convert, and the priority was never set.
            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            kernel32.GetCurrentProcess.restype = ctypes.c_void_p
            kernel32.SetPriorityClass.argtypes = (ctypes.c_void_p, ctypes.c_uint32)
            kernel32.SetPriorityClass.restype = ctypes.c_int
            if not kernel32.SetPriorityClass(kernel32.GetCurrentProcess(), int(settings.priority_class)):
                raise ctypes.WinError(ctypes.get_last_error())
        except Exception:
            _log.debug("Process priority class could not be set.", exc_info=True)


def _configure_native_threads(thread_count: int) -> None:
    for key in NATIVE_THREAD_ENVIRONMENT_KEYS:
        os.environ[key] = str(thread_count)
    _limit_loaded_threadpools(thread_count)


def _limit_loaded_threadpools(thread_count: int) -> None:
    global _THREADPOOL_LIMITER
    try:
        from threadpoolctl import threadpool_limits

        _THREADPOOL_LIMITER = threadpool_limits(limits=thread_count)
    except Exception:
        _log.debug("Native thread pools could not be configured.", exc_info=True)


def _settings(key: str, hardware: SystemResources, cache_bytes: int) -> PerformanceSettings:
    cpu_count = hardware.logical_cpu_count
    if key == NORMAL_PROFILE:
        return _normal_settings(hardware, cache_bytes)
    label = "Max" if key == MAX_PROFILE else "Performance"
    limit = 64 if key == MAX_PROFILE else 36
    return PerformanceSettings(
        label, cpu_count, limit, cache_bytes, _status_note(label, hardware),
        _WINDOWS_PRIORITY[key if key in _WINDOWS_PRIORITY else PERFORMANCE_PROFILE],
        True, hardware.available_memory_bytes, _voxel_target(cache_bytes),
    )


def _normal_settings(hardware: SystemResources, cache_bytes: int) -> PerformanceSettings:
    return PerformanceSettings(
        "Normal", max(1, hardware.logical_cpu_count // 2), 18, cache_bytes,
        _status_note("Normal", hardware), _WINDOWS_PRIORITY[NORMAL_PROFILE],
        False, hardware.available_memory_bytes, _voxel_target(cache_bytes),
    )


def _cache_bytes(profile: str, available_bytes: int) -> int:
    if available_bytes <= 0:
        return MIN_CACHE_BYTES
    ratio = _memory_ratio(profile)
    desired = max(int(available_bytes * ratio), MIN_CACHE_BYTES)
    usable = max(available_bytes - MEMORY_RESERVE_BYTES, MIN_CACHE_BYTES)
    return min(desired, usable)


def _memory_ratio(profile: str) -> float:
    if profile == MAX_PROFILE:
        return MAX_MEMORY_RATIO
    if profile == PERFORMANCE_PROFILE:
        return PERFORMANCE_MEMORY_RATIO
    return NORMAL_MEMORY_RATIO


def _voxel_target(cache_bytes: int) -> int:
    estimated = cache_bytes // GENERATION_BYTES_PER_VOXEL_ESTIMATE
    return min(max(estimated, MIN_GENERATION_TARGET_VOXELS), MAX_GENERATION_TARGET_VOXELS)


def _status_note(label: str, hardware: SystemResources) -> str:
    memory_gib = hardware.available_memory_bytes / (1024 ** 3)
    return (
        f"{label} uses {hardware.logical_cpu_count} logical CPUs and "
        f"{memory_gib:.1f} GiB currently available RAM."
    )
