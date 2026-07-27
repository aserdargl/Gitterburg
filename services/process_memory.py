from __future__ import annotations

import ctypes
import os
from dataclasses import dataclass

_BYTES_PER_MIB = 1024 * 1024


@dataclass(frozen=True)
class ProcessMemorySnapshot:
    """Current and lifetime-peak resident memory in bytes."""

    resident_bytes: int
    peak_resident_bytes: int


class _ProcessMemoryCounters(ctypes.Structure):
    _fields_ = [
        ("cb", ctypes.c_ulong),
        ("page_fault_count", ctypes.c_ulong),
        ("peak_working_set_size", ctypes.c_size_t),
        ("working_set_size", ctypes.c_size_t),
        ("quota_peak_paged_pool_usage", ctypes.c_size_t),
        ("quota_paged_pool_usage", ctypes.c_size_t),
        ("quota_peak_non_paged_pool_usage", ctypes.c_size_t),
        ("quota_non_paged_pool_usage", ctypes.c_size_t),
        ("pagefile_usage", ctypes.c_size_t),
        ("peak_pagefile_usage", ctypes.c_size_t),
    ]


def process_memory_snapshot() -> ProcessMemorySnapshot | None:
    """Return Windows process RSS counters, or None when unavailable."""
    if os.name != "nt":
        return None
    counters = _ProcessMemoryCounters()
    counters.cb = ctypes.sizeof(counters)
    process = _current_process_handle()
    success = _read_process_memory(process, counters)
    if not success:
        return None
    return ProcessMemorySnapshot(int(counters.working_set_size), int(counters.peak_working_set_size))


def _current_process_handle() -> int:
    kernel = ctypes.windll.kernel32
    kernel.GetCurrentProcess.restype = ctypes.c_void_p
    return kernel.GetCurrentProcess()


def _read_process_memory(process: int, counters: _ProcessMemoryCounters) -> bool:
    psapi = ctypes.windll.psapi
    psapi.GetProcessMemoryInfo.argtypes = [
        ctypes.c_void_p,
        ctypes.POINTER(_ProcessMemoryCounters),
        ctypes.c_ulong,
    ]
    return bool(psapi.GetProcessMemoryInfo(process, ctypes.byref(counters), counters.cb))


def memory_mib(value: int) -> float:
    """Convert a byte count to mebibytes."""
    return float(value) / _BYTES_PER_MIB
