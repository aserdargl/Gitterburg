"""Read the CPU and currently available physical-memory capacity."""

from __future__ import annotations

import ctypes
import os
from dataclasses import dataclass


@dataclass(frozen=True)
class SystemResources:
    """Available hardware resources used by generation policies."""

    logical_cpu_count: int
    total_memory_bytes: int
    available_memory_bytes: int


class _MemoryStatus(ctypes.Structure):
    _fields_ = [
        ("length", ctypes.c_ulong),
        ("memory_load", ctypes.c_ulong),
        ("total_physical", ctypes.c_ulonglong),
        ("available_physical", ctypes.c_ulonglong),
        ("total_page_file", ctypes.c_ulonglong),
        ("available_page_file", ctypes.c_ulonglong),
        ("total_virtual", ctypes.c_ulonglong),
        ("available_virtual", ctypes.c_ulonglong),
        ("available_extended_virtual", ctypes.c_ulonglong),
    ]


def current_system_resources() -> SystemResources:
    """Return logical CPUs and physical-memory capacity."""
    cpu_count = max(1, os.cpu_count() or 1)
    total, available = _physical_memory()
    return SystemResources(cpu_count, total, available)


def _physical_memory() -> tuple[int, int]:
    if os.name == "nt":
        return _windows_physical_memory()
    return _posix_physical_memory()


def _windows_physical_memory() -> tuple[int, int]:
    status = _MemoryStatus()
    status.length = ctypes.sizeof(status)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
        return 0, 0
    return int(status.total_physical), int(status.available_physical)


def _posix_physical_memory() -> tuple[int, int]:
    if not hasattr(os, "sysconf"):
        return 0, 0
    page_size = int(os.sysconf("SC_PAGE_SIZE"))
    total = page_size * int(os.sysconf("SC_PHYS_PAGES"))
    available = page_size * int(os.sysconf("SC_AVPHYS_PAGES"))
    return total, available

