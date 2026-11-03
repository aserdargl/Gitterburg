"""Regression coverage for advanced brick STL apply diagnostics."""

from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_worker_and_ui_record_apply_lifecycle() -> None:
    """Logs must distinguish worker execution from UI commit failures."""
    worker = (ROOT / "services" / "background_task_worker.py").read_text(encoding="utf-8")
    ui = (ROOT / "ui_components" / "main_window_geometry_project_mixin.py").read_text(encoding="utf-8")
    assert 'self._task_id == "advanced-brick-apply"' in worker
    assert '"UI STL apply requested' in ui
    assert '"UI commit complete' in ui
    assert '"UI failure reported' in ui


def test_apply_log_path_honors_override_and_checkout_default(monkeypatch, tmp_path) -> None:
    """Diagnostic paths stay anchored unless explicitly redirected."""
    from services.app_data_paths import diagnostic_log_dir

    monkeypatch.setenv("GITTERBURG_LOG_DIR", str(tmp_path))
    assert diagnostic_log_dir() == tmp_path
    monkeypatch.delenv("GITTERBURG_LOG_DIR")
    assert diagnostic_log_dir() == ROOT / "logs"
