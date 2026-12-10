"""Compact SetupMaker window with an asynchronous build worker."""
from __future__ import annotations

import codecs
import json
import os
from tempfile import TemporaryDirectory
from pathlib import Path

from PySide6.QtCore import QProcess, QProcessEnvironment, QSignalBlocker, QUrl
from PySide6.QtGui import QCloseEvent, QDesktopServices, QIcon
from PySide6.QtWidgets import (
    QCheckBox, QFileDialog, QGridLayout, QHBoxLayout,
    QLineEdit, QMainWindow, QPlainTextEdit, QProgressBar,
    QSizePolicy, QSpinBox, QVBoxLayout, QWidget,
)

from services.window_size_state import bind_window_size_state
from setup_builder_support import (
    AFFIX_WIDTH, CONTROL_HEIGHT, MINIMUM_SIZE, STEPPER_WIDTH, STYLE, TARGET_WIDTH, WINDOW_SIZE,
    button, configure_application, field, label, section,
    find_project_root, python_executable, start_build_process,  # noqa: F401
)
from setup_builder_support import REPO_PATTERN, read_version, validate_project, write_json
from setup_release_version import compose_version_name, selected_version_label, split_version_name
from ui_components.native_workbench import build_main_layout

MAX_MAJOR_VERSION = 9999
MINOR_VERSION_BASE = 10


class SetupBuilderWindow(QMainWindow):
    """Receive paths from the composition root; run builds outside the UI thread."""

    def __init__(self, project: Path | None = None, settings_path: Path | None = None):
        super().__init__()
        project = project or find_project_root()
        self.settings_path = settings_path or Path(os.environ["LOCALAPPDATA"]) / "Gitterburg/SetupMaker/settings.json"
        self.legacy_settings_path = None if settings_path else project / "setupmaker_settings.json"
        self.job = None
        self.current_version = ""
        self.job_workspace = None
        self.stop_requested = False
        self.line_buffer = ""
        self.decoder = codecs.getincrementaldecoder("utf-8")("replace")
        self.process = QProcess(self)
        self.process.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self.process.readyReadStandardOutput.connect(self._read_output)
        self.process.finished.connect(self._finished)
        self.process.errorOccurred.connect(self._process_error)
        self.setObjectName("SetupBuilderWindow")
        self.setWindowTitle("Gitterburg Setup Maker")
        self.setProperty("setupMaker", True)
        self.setStyleSheet(STYLE)
        self.setMinimumSize(*MINIMUM_SIZE)
        self.resize(*WINDOW_SIZE)
        self._create_ui(project)
        self._restore()
        self.settings_path.parent.mkdir(parents=True, exist_ok=True)
        bind_window_size_state(self, state_file=self.settings_path.with_name("window_geometry.json"))
        self.refresh()

    def _create_ui(self, project: Path) -> None:
        layout = build_main_layout(self, 8, 7)
        self.centralWidget().setObjectName("setupSurface")
        self.inputs = QWidget()
        self.inputs.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        inputs = QVBoxLayout(self.inputs)
        inputs.setContentsMargins(0, 0, 0, 0)
        inputs.setSpacing(7)
        layout.addWidget(self.inputs)
        self._project_group(inputs, project)
        self._version_group(inputs)
        self._github_group(inputs)
        self.status = label("Hazır")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.progress = QProgressBar()
        self.progress.setObjectName("setupProgress")
        self.progress.setAccessibleName("Derleme ilerlemesi")
        self.progress.setValue(0)
        self.progress.setFixedHeight(20)
        layout.addWidget(self.progress)
        self.log = QPlainTextEdit()
        self.log.setObjectName("setupLog")
        self.log.setAccessibleName("İşlem günlüğü")
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(3000)
        self.log.setPlaceholderText("İşlem günlüğü")
        layout.addWidget(self.log, 1)
        actions = QHBoxLayout()
        actions.addWidget(button("Klasörü aç", self._open_output))
        self.refresh_button = button("Yenile", self.refresh)
        actions.addWidget(self.refresh_button)
        actions.addStretch()
        self.stop_button = button("Durdur", self._stop_build)
        self.stop_button.setEnabled(False)
        actions.addWidget(self.stop_button)
        self.build_button = button("Kurulum oluştur", self._start_build, 125, primary=True)
        actions.addWidget(self.build_button)
        layout.addLayout(actions)

    def _project_group(self, inputs: QVBoxLayout, project: Path) -> None:
        panel = section(inputs, "Proje")
        layout = QGridLayout()
        layout.setVerticalSpacing(3)
        panel.addLayout(layout)
        self.project = field("Kaynak klasörü", str(project))
        self.project.editingFinished.connect(self.refresh)
        layout.addWidget(label("Kaynak klasörü", self.project), 0, 0)
        layout.addWidget(self.project, 0, 1)
        layout.addWidget(button("Gözat…", self._browse, 75), 0, 2)
        self.health = label("")
        self.health.setWordWrap(True)
        layout.addWidget(self.health, 1, 1, 1, 2)

    def _version_group(self, inputs: QVBoxLayout) -> None:
        panel = section(inputs, "Sürüm")
        parts = QHBoxLayout()
        parts.setSpacing(4)
        self.prefix = self._version_affix("Ön ek")
        self.suffix = self._version_affix("Son ek")
        self.major_spin, self.minor_spin = QSpinBox(), QSpinBox()
        parts.addWidget(self.prefix)
        for name, control, maximum in (("Ana sürüm", self.major_spin, MAX_MAJOR_VERSION),
                                       ("Alt sürüm", self.minor_spin, MINOR_VERSION_BASE)):
            control.setRange(0, maximum)
            control.setProperty("setupNumber", True)
            control.setFixedSize(STEPPER_WIDTH, CONTROL_HEIGHT)
            control.setAccessibleName(name)
            control.setToolTip(name)
            control.setKeyboardTracking(False)
            control.valueChanged.connect(self._select_numeric_version)
            parts.addWidget(control)
        parts.addWidget(self.suffix)
        parts.addStretch()
        panel.addLayout(parts)

        preview = QHBoxLayout()
        preview.setSpacing(6)
        self.target = field("Hedef sürüm")
        self.target.setFixedWidth(TARGET_WIDTH)
        self.target.textEdited.connect(self._sync_version_parts)
        self.target.textChanged.connect(self._preview)
        preview.addWidget(label("Hedef sürüm", self.target))
        preview.addWidget(self.target)
        preview.addStretch()
        panel.addLayout(preview)

    def _version_affix(self, name: str) -> QLineEdit:
        control = field(name)
        control.setPlaceholderText(name)
        control.setFixedWidth(AFFIX_WIDTH)
        control.textChanged.connect(self._compose_version)
        return control

    def _select_numeric_version(self) -> None:
        with QSignalBlocker(self.major_spin), QSignalBlocker(self.minor_spin):
            maximum = MINOR_VERSION_BASE - 1 if self.major_spin.value() == MAX_MAJOR_VERSION else MINOR_VERSION_BASE
            self.minor_spin.setMaximum(maximum)
            if self.minor_spin.value() == MINOR_VERSION_BASE:
                self.major_spin.setValue(self.major_spin.value() + 1)
                self.minor_spin.setValue(0)
        self._compose_version()

    def _sync_version_parts(self, text: str) -> None:
        try:
            prefix, major, minor, suffix = split_version_name(text)
        except ValueError:
            return
        with (QSignalBlocker(self.prefix), QSignalBlocker(self.suffix),
              QSignalBlocker(self.major_spin), QSignalBlocker(self.minor_spin)):
            self.prefix.setText(prefix)
            self.major_spin.setValue(min(major, MAX_MAJOR_VERSION))
            self.minor_spin.setMaximum(MINOR_VERSION_BASE - int(self.major_spin.value() == MAX_MAJOR_VERSION))
            self.minor_spin.setValue(minor)
            self.suffix.setText(suffix)

    def _compose_version(self) -> None:
        self.target.setText(compose_version_name(self.prefix.text(), self.major_spin.value(),
                                                 self.minor_spin.value(), self.suffix.text()))

    def _github_group(self, inputs: QVBoxLayout) -> None:
        panel = section(inputs, "GitHub Release")
        self.publish = QCheckBox("Kurulumdan sonra GitHub'a yükle")
        self.publish.setChecked(True)
        panel.addWidget(self.publish)
        layout = QGridLayout()
        layout.setVerticalSpacing(3)
        panel.addLayout(layout)
        self.repo = field("Hedef depo")
        self.repo.setPlaceholderText("kullanıcı/depo")
        layout.addWidget(label("Hedef depo", self.repo), 0, 0)
        layout.addWidget(self.repo, 0, 1)
        self.notes = QPlainTextEdit()
        self.notes.setAccessibleName("Yayın notları")
        self.notes.setObjectName("setupNotes")
        self.notes.setPlaceholderText("Bu sürümde neler değişti?")
        self.notes.setFixedHeight(50)
        layout.addWidget(label("Yayın notları", self.notes), 1, 0)
        layout.addWidget(self.notes, 1, 1)

    def root(self) -> Path:
        return Path(self.project.text().strip()).expanduser().resolve()

    def _restore(self) -> None:
        try:
            settings = self.settings_path
            if not settings.exists() and self.legacy_settings_path is not None:
                settings = self.legacy_settings_path
            values = json.loads(settings.read_text(encoding="utf-8"))
            self.project.setText(values.get("root", self.project.text()))
            self.repo.setText(values.get("repo", ""))
            self.notes.setPlainText(values.get("notes", ""))
        except (OSError, ValueError, TypeError, AttributeError):
            pass

    def refresh(self) -> None:
        if self.job:
            return
        try:
            errors = validate_project(self.root())
            self.health.setText(" | ".join(errors) if errors else "Proje hazır")
            self.current_version = read_version(self.root())
            self._sync_version_parts(self.current_version)
            self.target.setText(self.current_version)
            config = self.root() / "update_publish_config.json"
            if config.is_file() and not self.repo.text():
                values = json.loads(config.read_text(encoding="utf-8"))
                repo = values.get("github_repo", "Gitterburg-Releases")
                self.repo.setText(repo if "/" in repo else f"{values.get('github_owner', 'aserdargl')}/{repo}")
        except (OSError, ValueError, TypeError) as error:
            self.current_version = ""
            self.target.clear()
            self.health.setText(str(error))
        self._preview()

    def _preview(self) -> None:
        self.target.setToolTip(self.target.text())
        try:
            selected_version_label(self.target.text())
        except ValueError:
            valid = False
        else:
            valid = True
        self.build_button.setEnabled(not self.job and valid and not validate_project(self.root()))

    def _browse(self) -> None:
        selected = QFileDialog.getExistingDirectory(self, "Kaynak klasörü", self.project.text())
        if selected:
            self.project.setText(selected)
            self.repo.clear()
            self.refresh()

    def _open_output(self) -> None:
        try:
            config_path = self.root() / "update_publish_config.json"
            config = json.loads(config_path.read_text(encoding="utf-8-sig"))
            directory = Path(config["publish_dir"])
            if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(directory))):
                self.status.setText(f"Hedef klasor acilamadi: {directory}")
        except (OSError, ValueError, KeyError, TypeError) as error:
            self.status.setText(str(error))

    def _start_build(self) -> None:
        try:
            version = selected_version_label(self.target.text())
        except ValueError as error:
            self.status.setText(str(error))
            return
        repo = self.repo.text().strip()
        if self.publish.isChecked() and not REPO_PATTERN.fullmatch(repo):
            self.status.setText("Hedef depoyu kullanici/depo biciminde yazin.")
            return
        self.start_job({"action": "build", "version": version, "expected_version": self.current_version,
                        "publish": self.publish.isChecked(), "repo": repo, "notes": self.notes.toPlainText().strip()})

    def start_job(self, job: dict, save_settings: bool = True) -> None:
        """Validate and save the job before starting the project interpreter."""
        if self.job:
            return
        try:
            errors = validate_project(self.root())
            if errors:
                self.status.setText(" | ".join(errors))
                return
            if save_settings:
                write_json(self.settings_path, {"root": str(self.root()), "repo": self.repo.text().strip(),
                                                "notes": self.notes.toPlainText()})
            command = self.build_command(job)
        except OSError as error:
            self._unlock()
            self.status.setText(str(error))
            return
        self.job = job
        self.inputs.setEnabled(False)
        self.build_button.setEnabled(False)
        self.refresh_button.setEnabled(False)
        self.stop_button.setEnabled(True)
        self.progress.setValue(0)
        self.status.setText("Islem baslatiliyor...")
        self.log.clear()
        self.line_buffer = ""
        self.decoder.reset()
        environment = QProcessEnvironment.systemEnvironment()
        environment.insert("PYTHONIOENCODING", "utf-8")
        environment.insert("PYTHONUNBUFFERED", "1")
        self.process.setProcessEnvironment(environment)
        self.process.setWorkingDirectory(str(self.root()))
        self.process.start(python_executable(self.root()),
                           command)

    def build_command(self, job: dict) -> list[str]:
        """Pass the reviewed version and publication options as literal arguments."""
        self.job_workspace = TemporaryDirectory(prefix="setupmaker-job-")
        directory = Path(self.job_workspace.name)
        command = ["-u", "build_setup.py", "--version", job["version"],
                   "--setupmaker-decision", str(directory / "decision")]
        if job["publish"]:
            notes_path = directory / "notes.txt"
            notes_path.write_text(job["notes"], encoding="utf-8")
            command.extend(["--publish-github", "--github-repo", job["repo"],
                            "--release-notes-file", str(notes_path)])
        return command

    def _stop_build(self) -> None:
        if not self.stop_button.isEnabled():
            return
        try:
            (Path(self.job_workspace.name) / "decision").touch(exist_ok=False)
        except FileExistsError:
            self.stop_button.setEnabled(False)
            return
        except OSError as error:
            self.status.setText(f"Durdurma isteği gönderilemedi: {error}")
            return
        self.stop_requested = True
        self.stop_button.setEnabled(False)
        self.status.setText("Derleme durduruluyor...")

    def _read_output(self) -> None:
        chunk = self.decoder.decode(bytes(self.process.readAllStandardOutput()))
        self.line_buffer += chunk
        while "\n" in self.line_buffer:
            line, self.line_buffer = self.line_buffer.split("\n", 1)
            self._line(line.rstrip("\r"))

    def _line(self, line: str) -> None:
        self.log.appendPlainText(line)
        if self.stop_requested:
            return
        if line.startswith("DELIVERY|"):
            self.stop_button.setEnabled(False)
            self.status.setText(line.split("|", 1)[1])
        if line.startswith("DETAIL|"):
            self.status.setText(line.split("|", 1)[1])
        if line.startswith("PROGRESS|"):
            parts = line.split("|", 2)
            try:
                self.progress.setValue(max(0, min(100, int(parts[1]))))
                self.status.setText(parts[2])
            except (ValueError, IndexError):
                pass

    def _finished(self, code: int, exit_status) -> None:
        self._read_output()
        if self.line_buffer:
            self._line(self.line_buffer)
            self.line_buffer = ""
        success = code == 0 and exit_status == QProcess.ExitStatus.NormalExit
        completed = "Tamamlandi. Kurulum dosyasi Drive klasorunde."
        if self.stop_requested and code == 2 and exit_status == QProcess.ExitStatus.NormalExit:
            self.status.setText("Derleme durduruldu.")
        else:
            self.status.setText(completed if success else "Islem tamamlanamadi. Gunlugu inceleyin.")
        if success:
            self.progress.setValue(100)
        self._unlock()

    def _unlock(self) -> None:
        if self.job_workspace is not None:
            self.job_workspace.cleanup()
            self.job_workspace = None
        self.job = None
        self.stop_requested = False
        self.stop_button.setEnabled(False)
        self.inputs.setEnabled(True)
        self.refresh_button.setEnabled(True)
        self.refresh()

    def _process_error(self, error) -> None:
        self.status.setText(f"Islem hatasi: {self.process.errorString()}")
        if error == QProcess.ProcessError.FailedToStart:
            self._unlock()

    def closeEvent(self, event: QCloseEvent) -> None:
        if self.job:
            self.status.setText("Islem devam ediyor. Tamamlaninca pencereyi kapatabilirsiniz.")
            event.ignore()
        else:
            event.accept()


BUILDER_NAME = "SetUpMaker"


def main() -> None:
    """Launch the standalone Gitterburg Setup Maker."""
    from PySide6.QtWidgets import QApplication
    from ui_components.window_caption_service import install_window_captions
    from ui_components.window_icon import square_window_icon
    import sys

    app = QApplication(sys.argv)
    configure_application(app)
    install_window_captions(app)
    project = find_project_root()
    app.setWindowIcon(square_window_icon(QIcon(str(project / "installer_assets/gitterburg_icon.ico"))))
    window = SetupBuilderWindow(project)
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
