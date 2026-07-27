"""Cross-platform process liveness checks for temporary history sessions."""

from __future__ import annotations

import ctypes
import os

from .history_constants import (
    PROCESS_QUERY_LIMITED_INFORMATION,
    WINDOWS_ACCESS_DENIED_ERROR,
)


def is_process_running(process_id: int) -> bool:
    """Return whether a process identifier currently belongs to a live process."""
    if process_id <= 0:
        return False
    return _is_windows_process_running(process_id) if os.name == "nt" else _is_posix_process_running(process_id)


def _is_windows_process_running(process_id: int) -> bool:
    kernel = ctypes.windll.kernel32
    kernel.OpenProcess.restype = ctypes.c_void_p
    kernel.CloseHandle.argtypes = [ctypes.c_void_p]
    handle = kernel.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, process_id)
    if handle:
        kernel.CloseHandle(handle)
        return True
    return kernel.GetLastError() == WINDOWS_ACCESS_DENIED_ERROR


def _is_posix_process_running(process_id: int) -> bool:
    try:
        os.kill(process_id, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True
