"""Project-file commands for the main application window."""

from __future__ import annotations

import json
from pathlib import Path

from services.file_dialog_history import get_open_file_name, get_save_file_name
from services.responsiveness_constants import (
    PROJECT_OPEN_STATUS,
    PROJECT_OPEN_TASK_ID,
    PROJECT_SAVE_STATUS,
    PROJECT_SAVE_TASK_ID,
)


class MainWindowProjectFileMixin:
    """Own project-file selection, serialization, and user feedback."""

    def save_project(self) -> None:
        """Save the current project state to the selected project file."""
        filename = get_save_file_name(
            self, self.tr("project_save_title"), self._save_start_dir(), self.tr("project_filter"),
            launcher=self.btn_save_project,
        )
        if filename:
            self._write_project_file(filename)

    def open_project(self) -> None:
        """Load a project state from a selected project file."""
        filename = get_open_file_name(
            self, self.tr("project_open_title"), self._open_start_dir(), self.tr("project_filter"),
            launcher=self.btn_open_project,
        )
        if filename:
            self._read_project_file(filename)

    def _save_start_dir(self) -> str:
        if self.current_project_path:
            return str(Path(self.current_project_path).parent)
        return f"{self.brand.display_name}_project.ald.json"

    def _open_start_dir(self) -> str:
        return str(Path(self.current_project_path).parent) if self.current_project_path else ""

    def _write_project_file(self, filename: str) -> None:
        project_path = Path(_project_filename(filename))
        from ui_components.gui_slices import GuiSlices

        GuiSlices(
            self, self.collect_project_state_steps(),
            lambda state: self._write_project_snapshot(project_path, state),
            lambda reason: self._report_project_file_error("save", reason),
        )

    def _write_project_snapshot(self, project_path, state):
        self._start_background_task(
            PROJECT_SAVE_TASK_ID,
            PROJECT_SAVE_STATUS,
            lambda: _write_project_state(project_path, state),
            self._handle_project_saved,
            lambda reason: self._report_project_file_error("save", reason),
        )

    def _read_project_file(self, filename: str) -> None:
        project_path = Path(filename)
        self._start_background_task(
            PROJECT_OPEN_TASK_ID,
            PROJECT_OPEN_STATUS,
            lambda: _read_project_state(project_path),
            self._handle_project_opened,
            lambda reason: self._report_project_file_error("open", reason),
        )

    def _handle_project_saved(self, project_path: Path) -> None:
        """Publish a completed project save from the UI thread."""
        self.current_project_path = str(project_path)
        self.status.setText(self.tr("project_saved").format(path=str(project_path)))

    def _handle_project_opened(self, result: tuple[Path, dict]) -> None:
        """Apply worker-read project state from the UI thread."""
        project_path, state = result
        self.submit_background(
            "project-objects-prepare", lambda: _prepare_project_objects(state, self.workspace_objects),
            lambda prepared: self._restore_project_in_slices(project_path, state, prepared),
            lambda reason: self._report_project_file_error("open", reason),
        )

    def _restore_project_in_slices(self, project_path, state, prepared):
        from ui_components.gui_slices import GuiSlices

        def finished(warnings):
            self.current_project_path = str(project_path)
            self.status.setText(_project_loaded_status(self.tr("project_loaded"), project_path, warnings))

        GuiSlices(
            self, self.apply_project_state_steps(state, prepared), finished,
            lambda reason: self._report_project_file_error("open", reason),
        )

    def _report_project_file_error(self, action: str, error: Exception) -> None:
        message, title, detail = _PROJECT_FILE_ERROR_MESSAGES[action][self.current_language]
        self._report_error(message, title, detail, error)


def _project_filename(filename: str) -> str:
    return filename if filename.lower().endswith(".ald.json") else f"{filename}.ald.json"


def _write_project_state(project_path: Path, state: dict) -> Path:
    """Serialize and write project state outside the UI thread."""
    payload = json.dumps(state, indent=2, ensure_ascii=False)
    project_path.write_text(payload, encoding="utf-8")
    return project_path


def _read_project_state(project_path: Path) -> tuple[Path, dict]:
    """Read and parse project state outside the UI thread."""
    state = json.loads(project_path.read_text(encoding="utf-8"))
    return project_path, state


def _project_loaded_status(template: str, path: Path, warnings: list[str]) -> str:
    status = template.format(path=str(path))
    return f"{status} | {' | '.join(warnings)}" if warnings else status


_PROJECT_FILE_ERROR_MESSAGES = {
    "save": {
        "TR": ("Proje kaydedilemedi: {reason}", "Kaydetme Hatasi", "Proje dosyasi kaydedilemedi."),
        "EN": ("Project save failed: {reason}", "Save Error", "Project file could not be saved."),
    },
    "open": {
        "TR": ("Proje yuklenemedi: {reason}", "Acma Hatasi", "Proje dosyasi acilamadi."),
        "EN": ("Project load failed: {reason}", "Open Error", "Project file could not be opened."),
    },
}


def _prepare_project_objects(state, library):
    """Prepare project resources and import any legacy objects off the UI thread."""
    from services.workspace_objects import OBJECTS_STATE_KEY

    if any(key.startswith("Texture Studio_") for key in state.get("inputs", {})):
        from services.mode_page_data import prepare_texture_thumbnails
        prepare_texture_thumbnails()
    return library.merge_legacy(state.get(OBJECTS_STATE_KEY, []))
