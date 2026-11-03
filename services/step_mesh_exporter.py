"""Shared, cancellable STEP export outside the application's Python process."""

import subprocess
import sys
from services.work_directory import temporary_work_directory, disk_write_guard, publish_work_file
import time
import json
from collections.abc import Callable
from pathlib import Path

import numpy as np

from services.step_export_progress import ignore_step_progress, read_step_status
from services.mesh_diagnostic_log import record_mesh_diagnostic, record_mesh_operation_outcome
from services.step_solid_export_constants import (
    STEP_STAGE_PREPARING, STEP_WORKER_FLAG, STEP_WORKER_MODULE,
    STEP_WORKER_TEMP_PREFIX, STEP_WORKER_POLL_SECONDS, STEP_WORKER_VERTICES,
    STEP_WORKER_FACES, STEP_WORKER_OUTPUT, STEP_WORKER_LOG, STEP_WORKER_FAILURE, STEP_WORKER_LOG_TAIL_BYTES,
)
from services.task_cancellation import raise_if_task_cancelled
from services.step_geometry_constants import STEP_OPTIONS_FILE, STEP_REPORT_FILE, STEP_ALLOW_OPEN_KEY, STEP_REQUIRE_NATIVE_KEY


WORKER_LOG_RELEASE_ATTEMPTS = 20


def export_step_solid(path: Path, vertices: np.ndarray, faces: np.ndarray,
                      cancel_check: Callable | None = None,
                      progress: Callable = ignore_step_progress, *, allow_open=False, native_source=None,
                      require_native=False) -> dict:
    """Export atomically; preserve the destination on cancellation or failure."""
    raise_if_task_cancelled(cancel_check)
    progress(STEP_STAGE_PREPARING)
    path = Path(path).resolve()
    options = _export_options(allow_open, native_source, vertices, faces, require_native)
    with temporary_work_directory(prefix=STEP_WORKER_TEMP_PREFIX) as temporary:
        directory = Path(temporary)
        record_mesh_diagnostic("step_input", vertices, faces,
                               {"destination": str(path), "operation_id": directory.name})
        _stage_input(directory, vertices, faces, options)
        _run_worker(directory, cancel_check, progress)
        raise_if_task_cancelled(cancel_check)
        return _commit_export(directory, path)


def _commit_export(directory: Path, path: Path) -> dict:
    report = json.loads((directory / STEP_REPORT_FILE).read_text(encoding="utf-8"))
    publish_work_file(directory / STEP_WORKER_OUTPUT, path)
    record_mesh_operation_outcome("step_complete", {"destination": str(path), "report": report,
                                                    "operation_id": directory.name})
    return report


def _stage_input(directory, vertices, faces, options):
    with disk_write_guard(directory, vertices.nbytes + faces.nbytes + 1024):
        np.save(directory / STEP_WORKER_VERTICES, vertices, allow_pickle=False)
        np.save(directory / STEP_WORKER_FACES, faces, allow_pickle=False)
    (directory / STEP_OPTIONS_FILE).write_text(json.dumps(options), encoding="utf-8")


def export_step_geometry(path: Path, vertices: np.ndarray, faces: np.ndarray,
                         cancel_check: Callable | None = None,
                         progress: Callable = ignore_step_progress, native_source=None, *, require_native=False) -> dict:
    """Export closed solids and open surfaces with explicit topology reporting."""
    return export_step_solid(path, vertices, faces, cancel_check, progress,
                             allow_open=True, native_source=native_source, require_native=require_native)


def _export_options(allow_open, source, vertices, faces, require_native=False):
    options = {STEP_ALLOW_OPEN_KEY: allow_open}
    if require_native:
        metadata = getattr(source, "export_metadata", None) or {}
        if source is None or metadata.get("representation", "native") != "native" or not source.matches(vertices, faces):
            raise ValueError("Direct STEP requires unchanged native CAD geometry. Generate again with STEP selected.")
        options[STEP_REQUIRE_NATIVE_KEY] = True
    if source is not None and source.matches(vertices, faces):
        options.update(native_kind=source.kind, native_payload=source.payload)
        if source.export_metadata:
            options["native_metadata"] = source.export_metadata
    return options


def _worker_command(directory: Path) -> list[str]:
    arguments = [str(directory), str(directory / STEP_WORKER_OUTPUT)]
    if getattr(sys, "frozen", False):
        return [sys.executable, STEP_WORKER_FLAG, *arguments]
    return [sys.executable, "-m", STEP_WORKER_MODULE, *arguments]


def _run_worker(directory: Path, cancel_check: Callable | None, progress: Callable) -> None:
    try:
        _run_worker_process(directory, cancel_check, progress)
    finally:
        _release_worker_log(directory / STEP_WORKER_LOG)


def _release_worker_log(path: Path) -> None:
    """Allow Windows to finish releasing redirected handles after termination."""
    for attempt in range(WORKER_LOG_RELEASE_ATTEMPTS):
        try:
            path.unlink(missing_ok=True)
            return
        except PermissionError as error:
            if error.winerror not in (32, 33) or attempt == WORKER_LOG_RELEASE_ATTEMPTS - 1:
                raise
            time.sleep(STEP_WORKER_POLL_SECONDS)


def _run_worker_process(directory: Path, cancel_check: Callable | None, progress: Callable) -> None:
    raise_if_task_cancelled(cancel_check)
    with (directory / STEP_WORKER_LOG).open("wb") as log:
        process = subprocess.Popen(
            _worker_command(directory), cwd=Path(__file__).resolve().parents[1],
            stdout=log, stderr=log, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        try:
            _wait_for_worker(process, directory, cancel_check, progress)
        finally:
            if process.poll() is None:
                process.kill()
            process.wait()


def _wait_for_worker(process, directory: Path, cancel_check: Callable | None, progress: Callable) -> None:
    previous = ""
    while process.poll() is None:
        raise_if_task_cancelled(cancel_check)
        message = read_step_status(directory).get("message", "")
        if message and message != previous:
            progress(message)
            previous = message
        time.sleep(STEP_WORKER_POLL_SECONDS)
    status = read_step_status(directory)
    if process.returncode or not (directory / STEP_WORKER_OUTPUT).is_file():
        detail = status.get("error") or _failure_log(directory)
        record_mesh_operation_outcome("step_failure", {"exit_code": process.returncode, "error": detail,
                                                       "operation_id": directory.name})
        raise ValueError(STEP_WORKER_FAILURE.format(code=process.returncode, detail=detail))


def _failure_log(directory: Path) -> str:
    with (directory / STEP_WORKER_LOG).open("rb") as log:
        log.seek(0, 2)
        log.seek(max(0, log.tell() - STEP_WORKER_LOG_TAIL_BYTES))
        return log.read().decode("utf-8", errors="replace")
