"""Temporary storage selection, reserve, cleanup, and Settings contracts."""

import json
import os
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import numpy as np
import pytest

from services import work_directory as work
from services.disk_mesh_chunks import DiskMeshChunks
from services.mesh_chunk import MeshChunk
from services.streamed_field_cache import StreamedFieldCache


@pytest.fixture
def isolated_work(tmp_path, monkeypatch):
    monkeypatch.setenv(work.WORK_DIRECTORY_ENV, str(tmp_path / "work"))
    monkeypatch.setattr(work, "app_data_file", lambda _: tmp_path / "preferences.json")
    return tmp_path


def test_resolution_persistence_and_unusable_fallback(isolated_work, monkeypatch, caplog):
    root = isolated_work
    assert work.save_work_directory(str(root / "saved")).is_success
    assert work.saved_work_directory() == str(root / "saved")
    assert work.work_directory() == root / "work"
    monkeypatch.delenv(work.WORK_DIRECTORY_ENV)
    assert work.work_directory() == root / "saved"
    blocked = root / "file"
    blocked.write_text("occupied")
    monkeypatch.setenv(work.WORK_DIRECTORY_ENV, str(blocked))
    monkeypatch.setattr(work.tempfile, "gettempdir", lambda: str(root))
    assert work.work_directory() == root
    assert "unusable" in caplog.text
    assert work.save_work_directory("").is_success
    monkeypatch.delenv(work.WORK_DIRECTORY_ENV)
    assert work.work_directory() == root


def test_guard_checks_projected_free_space(isolated_work, monkeypatch):
    monkeypatch.setattr(work.shutil, "disk_usage", lambda _: SimpleNamespace(free=work.DISK_RESERVE_BYTES + 100))
    with work.disk_write_guard(isolated_work, 100):
        pass
    with pytest.raises(OSError, match="Not enough disk space.*Settings"):
        with work.disk_write_guard(isolated_work, 101):
            pytest.fail("write must not start")


def test_mesh_reserve_failure_and_partial_write_remove_every_file(isolated_work, monkeypatch):
    chunk = MeshChunk(np.eye(3, dtype=np.float32), np.array([[0, 1, 2]], np.int32))
    store = DiskMeshChunks()
    store.append(chunk)
    directory = Path(store._directory.name)
    borrowed = store[0]
    disk_usage = work.shutil.disk_usage
    monkeypatch.setattr(work.shutil, "disk_usage", lambda _: SimpleNamespace(free=work.DISK_RESERVE_BYTES))
    with pytest.raises(OSError, match="Not enough disk space"):
        store.append(chunk)
    assert not directory.exists()
    assert borrowed.vertices._mmap.closed
    monkeypatch.setattr(work.shutil, "disk_usage", disk_usage)
    store = DiskMeshChunks()
    directory = Path(store._directory.name)
    save = np.save
    def fail_faces(path, array, **kwargs):
        save(path, array, **kwargs)
        if "faces" in str(path):
            raise OSError("disk failure")
    with patch("services.disk_mesh_chunks.np.save", side_effect=fail_faces):
        with pytest.raises(OSError, match="disk failure"):
            store.append(chunk)
    assert not directory.exists()


def test_field_spill_reserve_falls_back_to_recomputation(isolated_work, monkeypatch):
    cache = StreamedFieldCache(0)
    monkeypatch.setattr(work.shutil, "disk_usage", lambda _: SimpleNamespace(free=work.DISK_RESERVE_BYTES))
    assert not cache.store(1, np.ones(8, np.float32))
    assert cache.take(1) is None
    assert not list(Path(cache._temporary.name).glob("*.npy"))
    directory = Path(cache._temporary.name)
    cache.close()
    assert not directory.exists()


def test_cleanup_only_old_orphans_and_never_live_owners(isolated_work):
    root = work.work_directory()
    names = ("gitterburg-orphan", "gitterburg-live", "gitterburg-recent", "other-data")
    for name in names:
        directory = root / name
        directory.mkdir()
        (directory / "data").write_text("preserve unless orphan")
        if name == "gitterburg-live":
            (directory / work.OWNER_FILE).write_text(json.dumps({"process_id": os.getpid()}))
        if name != "gitterburg-recent":
            old = work.time() - work.ORPHAN_MAX_AGE_SECONDS - 60
            os.utime(directory, (old, old))
    work.cleanup_orphaned_work_directories()
    assert not (root / names[0]).exists()
    assert all((root / name).exists() for name in names[1:])


def test_settings_field_and_picker_persist(qt_application, isolated_work):
    from PySide6.QtWidgets import QLineEdit, QPushButton
    from ui_components.work_directory_settings import build_work_directory_settings
    group = build_work_directory_settings(None)
    editor = group.findChild(QLineEdit)
    editor.setText(str(isolated_work / "manual"))
    editor.editingFinished.emit()
    assert work.saved_work_directory() == editor.text()
    with patch("ui_components.work_directory_settings.QFileDialog.getExistingDirectory", return_value=str(isolated_work / "picked")):
        group.findChild(QPushButton).click()
    assert work.saved_work_directory() == str(isolated_work / "picked")
    group.resize(400, 70)
    group.show()
    qt_application.processEvents()
    assert editor.geometry().right() < group.findChild(QPushButton).geometry().left()
    group.close()


def test_startup_cleans_work_folder_only_for_main_process():
    import application_bootstrap as bootstrap
    with patch.object(bootstrap, "configure_application_logging"), patch.object(bootstrap, "begin_startup_performance"), \
         patch.object(bootstrap, "record_startup_step"), patch.object(bootstrap, "freeze_support"), \
         patch.object(bootstrap, "run_worker_command", return_value=None), \
         patch.object(bootstrap, "build_application", return_value=Mock()), \
         patch.object(bootstrap, "run_main_window", return_value=0), \
         patch.object(work, "cleanup_orphaned_work_directories") as cleanup:
        assert bootstrap.run_application(["app"], Mock(), "1") == 0
        cleanup.assert_called_once()


def test_publish_across_volumes_preserves_destination_on_copy_failure(isolated_work):
    import errno
    source, destination = isolated_work / "source", isolated_work / "destination"
    source.write_bytes(b"new")
    destination.write_bytes(b"old")
    replace = Path.replace
    def cross_volume(path, target):
        if path == source:
            raise OSError(errno.EXDEV, "different volume")
        return replace(path, target)
    with patch.object(Path, "replace", cross_volume), \
         patch.object(work.shutil, "copyfile", side_effect=OSError("copy failed")):
        with pytest.raises(OSError, match="copy failed"):
            work.publish_work_file(source, destination)
    assert destination.read_bytes() == b"old"
    assert not list(isolated_work.glob("gitterburg-publish-*"))
    with patch.object(Path, "replace", cross_volume):
        work.publish_work_file(source, destination)
    assert destination.read_bytes() == b"new"
    assert not source.exists()


def test_field_peek_can_survive_until_cache_cleanup(isolated_work):
    cache = StreamedFieldCache(0)
    cache.store(1, np.ones(8, np.float32))
    borrowed = cache.peek(1)
    directory = Path(cache._temporary.name)
    cache.close()
    assert not directory.exists()
    np.testing.assert_array_equal(borrowed.values, np.ones(8, np.float32))


def test_worker_startup_does_not_clean_another_process_work():
    import application_bootstrap as bootstrap
    with patch.object(bootstrap, "configure_application_logging"), patch.object(bootstrap, "begin_startup_performance"), \
         patch.object(bootstrap, "record_startup_step"), patch.object(bootstrap, "freeze_support"), \
         patch.object(bootstrap, "run_worker_command", return_value=0), \
         patch.object(bootstrap, "finish_startup_performance"), \
         patch.object(work, "cleanup_orphaned_work_directories") as cleanup:
        assert bootstrap.run_application(["app", "--step-worker"], Mock(), "1") == 0
        cleanup.assert_not_called()
