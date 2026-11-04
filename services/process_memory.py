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
        try:
            import psutil
            info = psutil.Process().memory_info()
            return ProcessMemorySnapshot(info.rss, getattr(info, "peak_wset", info.rss))
        except (ImportError, OSError):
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


def process_memory_bytes():
    """Return current and lifetime-peak RSS as a tuple when supported."""
    value = process_memory_snapshot()
    return (value.resident_bytes, value.peak_resident_bytes) if value else None


def format_generation_measurements(current, peak, elapsed, blocks=None, cpu=None):
    """Format at most two compact lines (they share the command bar's button height).

    cpu is (busy cores, logical CPU count) from services.process_cpu, or None.
    """
    lines = []
    if current is not None:
        lines.append(f"RAM {current / _BYTES_PER_MIB:.0f} MiB | Peak {peak / _BYTES_PER_MIB:.0f} MiB")
    parts = []
    if cpu is not None:
        parts.append(f"CPU {cpu[0]:.1f}/{cpu[1]}")
    if blocks is not None:
        parts.append(f"Blocks {blocks[0]}/{blocks[1]}")
    parts.append(f"{elapsed:.1f} s" if cpu is not None else f"Elapsed {elapsed:.1f} s")
    lines.append(" | ".join(parts))
    return "\n".join(lines)


def format_generation_measurements_compact(current, elapsed, cpu=None):
    """Format the short form used when the command bar is narrow (peak and blocks go to the tooltip)."""
    lines = []
    if current is not None:
        lines.append(f"RAM {current / _BYTES_PER_MIB:.0f} MiB")
    progress = f"{elapsed:.1f} s"
    if cpu is not None:
        progress = f"CPU {cpu[0]:.0f}/{cpu[1]} | {progress}"
    lines.append(progress)
    return "\n".join(lines)


def format_generation_measurements_tiny(current, elapsed, cpu=None):
    """Format the narrowest form: current RAM in GiB over busy cores (or elapsed seconds)."""
    lines = []
    if current is not None:
        lines.append(f"{current / (_BYTES_PER_MIB * 1024):.1f} GiB")
    lines.append(f"CPU {cpu[0]:.0f}" if cpu is not None else f"{elapsed:.1f} s")
    return "\n".join(lines)
