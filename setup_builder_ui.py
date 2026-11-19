"""Compact classic SetupMaker window with an asynchronous build worker."""
from __future__ import annotations

import codecs
import json
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QProcess, QProcessEnvironment, QSignalBlocker, Qt, QUrl
from PySide6.QtGui import QCloseEvent, QDesktopServices
from PySide6.QtWidgets import (
    QCheckBox, QFileDialog, QGridLayout, QGroupBox, QHBoxLayout,
    QLabel, QLineEdit, QMainWindow, QPlainTextEdit, QProgressBar,
    QSizePolicy, QSpinBox, QVBoxLayout, QWidget,
)

from setup_builder_support import (
    CONTROL_HEIGHT, MINIMUM_SIZE, WINDOW_SIZE, button, configure_application,
    find_project_root, python_executable, start_build_process,  # noqa: F401
)
from setup_builder_support import REPO_PATTERN, read_version, validate_project, write_json
from setup_release_version import compose_version_name, split_version_name

MAX_MAJOR_VERSION = 9999
MINOR_VERSION_BASE = 10


class SetupBuilderWindow(QMainWindow):
    """Receive paths from the composition root; run builds outside the UI thread."""

    def __init__(self, project: Path | None = None, settings_path: Path | None = None):
        super().__init__()
        project = project or find_project_root()
        self.settings_path = settings_path or project / "setupmaker_settings.json"
        self.job = None
        self.current_version = ""
        self.log_path = None
        self.line_buffer = ""
        self.decoder = codecs.getincrementaldecoder("utf-8")("replace")
        self.process = QProcess(self)
        self.process.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self.process.readyReadStandardOutput.connect(self._read_output)
        self.process.finished.connect(self._finished)
        self.process.errorOccurred.connect(self._process_error)
        self.setObjectName("SetupBuilderWindow")
        self.setWindowTitle("Gitterburg SetUpMaker")
        self.setMinimumSize(*MINIMUM_SIZE)
        self.resize(*WINDOW_SIZE)
        self._create_ui(project)
        self._restore()
        self.refresh()

    def _create_ui(self, project: Path) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(6)
        self.inputs = QWidget()
        inputs = QVBoxLayout(self.inputs)
        inputs.setContentsMargins(0, 0, 0, 0)
        inputs.setSpacing(6)
        inputs.addWidget(self._project_group(project))
        inputs.addWidget(self._version_group())
        inputs.addWidget(self._github_group())
        layout.addWidget(self.inputs)
        self.status = QLabel("Hazir")
        self.status.setWordWrap(True)
        self.status.setFixedHeight(36)
        layout.addWidget(self.status)
        self.progress = QProgressBar()
        self.progress.setFixedHeight(20)
        layout.addWidget(self.progress)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(3000)
        self.log.setPlaceholderText("Islem gunlugu")
        layout.addWidget(self.log, 1)
        actions = QHBoxLayout()
        actions.addWidget(button("Klasoru ac", self._open_output, 90))
        self.refresh_button = button("Yenile", self.refresh, 70)
        actions.addWidget(self.refresh_button)
        actions.addStretch()
        self.build_button = button("Kurulum olustur", self._start_build, 120, primary=True)
        actions.addWidget(self.build_button)
        layout.addLayout(actions)

    def _project_group(self, project: Path) -> QGroupBox:
        group = QGroupBox("Proje")
        layout = QGridLayout(group)
        self.project = QLineEdit(str(project))
        self.project.setFixedHeight(CONTROL_HEIGHT)
        self.project.editingFinished.connect(self.refresh)
        layout.addWidget(QLabel("Kaynak klasoru"), 0, 0)
        layout.addWidget(self.project, 0, 1)
        layout.addWidget(button("Gozat...", self._browse), 0, 2)
        self.health = QLabel()
        self.health.setWordWrap(True)
        layout.addWidget(self.health, 1, 1, 1, 2)
        return group

    def _version_group(self) -> QGroupBox:
        group = QGroupBox("Surum")
        layout = QGridLayout(group)
        row = QHBoxLayout()
        self.prefix = self._name_input("On ek", "Surum adinin basina eklenecek metin")
        self.suffix = self._name_input("Son ek", "Surum adinin sonuna eklenecek metin")
        self.major_spin, self.minor_spin = QSpinBox(), QSpinBox()
        row.addWidget(self.prefix, 1)
        for title, spin, maximum in (("Major", self.major_spin, MAX_MAJOR_VERSION),
                                     ("Minor", self.minor_spin, MINOR_VERSION_BASE)):
            spin.setRange(0, maximum)
            spin.setFixedSize(75, CONTROL_HEIGHT)
            spin.setToolTip(title)
            spin.setAccessibleName(title)
            spin.setKeyboardTracking(False)
            spin.valueChanged.connect(self._select_numeric_version)
            row.addWidget(spin)
        row.addWidget(self.suffix, 1)
        layout.addLayout(row, 0, 0)
        self.target = QLabel()
        self.target.setTextFormat(Qt.TextFormat.PlainText)
        self.target.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.target.setMinimumWidth(100)
        layout.addWidget(self.target, 1, 0)
        return group

    def _name_input(self, placeholder: str, tooltip: str) -> QLineEdit:
        field = QLineEdit()
        field.setPlaceholderText(placeholder)
        field.setToolTip(tooltip)
        field.setAccessibleName(placeholder)
        field.setFixedHeight(CONTROL_HEIGHT)
        field.textChanged.connect(self._preview)
        return field

    def _select_numeric_version(self) -> None:
        with QSignalBlocker(self.major_spin), QSignalBlocker(self.minor_spin):
            maximum = MINOR_VERSION_BASE - 1 if self.major_spin.value() == MAX_MAJOR_VERSION else MINOR_VERSION_BASE
            self.minor_spin.setMaximum(maximum)
            if self.minor_spin.value() == MINOR_VERSION_BASE:
                self.major_spin.setValue(self.major_spin.value() + 1)
                self.minor_spin.setValue(0)
        self._preview()

    def _github_group(self) -> QGroupBox:
        group = QGroupBox("GitHub Release")
        layout = QGridLayout(group)
        self.publish = QCheckBox("Kurulumdan sonra GitHub'a yukle")
        self.publish.setChecked(True)
        layout.addWidget(self.publish, 0, 0, 1, 2)
        self.repo = QLineEdit()
        self.repo.setPlaceholderText("kullanici/depo")
        self.repo.setFixedHeight(CONTROL_HEIGHT)
        layout.addWidget(QLabel("Hedef depo"), 1, 0)
        layout.addWidget(self.repo, 1, 1)
        self.notes = QPlainTextEdit()
        self.notes.setPlaceholderText("Bu surumde neler degisti?")
        self.notes.setFixedHeight(55)
        layout.addWidget(QLabel("Yayin notlari"), 2, 0)
        layout.addWidget(self.notes, 2, 1)
        return group

    def root(self) -> Path:
        return Path(self.project.text().strip()).expanduser().resolve()

    def _restore(self) -> None:
        try:
            values = json.loads(self.settings_path.read_text(encoding="utf-8"))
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
            self.health.setText(" | ".join(errors) if errors else "Proje hazir")
            self.current_version = read_version(self.root())
            prefix, major, minor, suffix = split_version_name(self.current_version)
            with QSignalBlocker(self.prefix), QSignalBlocker(self.suffix), QSignalBlocker(self.major_spin), QSignalBlocker(self.minor_spin):
                self.prefix.setText(prefix)
                self.suffix.setText(suffix)
                self.major_spin.setValue(major)
                self.minor_spin.setMaximum(MINOR_VERSION_BASE - 1 if major >= MAX_MAJOR_VERSION else MINOR_VERSION_BASE)
                self.minor_spin.setValue(minor)
            config = self.root() / "update_publish_config.json"
            if config.is_file() and not self.repo.text():
                values = json.loads(config.read_text(encoding="utf-8"))
                repo = values.get("github_repo", "Gitterburg-Releases")
                self.repo.setText(repo if "/" in repo else f"{values.get('github_owner', 'aserdargl')}/{repo}")
        except (OSError, ValueError, TypeError) as error:
            self.current_version = ""
            self.health.setText(str(error))
        self._preview()

    def _preview(self) -> None:
        if not hasattr(self, "target"):
            return
        try:
            self.target.setText(compose_version_name(self.prefix.text(), self.major_spin.value(),
                                                     self.minor_spin.value(), self.suffix.text()))
        except ValueError:
            self.target.setText("-")
        self.target.setToolTip(self.target.text())
        if hasattr(self, "build_button"):
            self.build_button.setEnabled(not self.job and self.target.text() != "-"
                                         and not validate_project(self.root()))

    def _browse(self) -> None:
        selected = QFileDialog.getExistingDirectory(self, "Kaynak klasoru", self.project.text())
        if selected:
            self.project.setText(selected)
            self.repo.clear()
            self.refresh()

    def _open_output(self) -> None:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.root() / "dist_installer")))

    def _start_build(self) -> None:
        if self.target.text() == "-":
            self.status.setText("Gecerli bir surum girin.")
            return
        repo = self.repo.text().strip()
        if (repo or self.publish.isChecked()) and not REPO_PATTERN.fullmatch(repo):
            self.status.setText("Hedef depoyu kullanici/depo biciminde yazin.")
            return
        self.start_job({"action": "build", "version": self.target.text(), "expected_version": self.current_version,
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
            stem = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
            runs = self.root() / "artifacts/setupmaker/logs"
            job_path = runs / f"{stem}.json"
            self.log_path = runs / f"{stem}.log"
            write_json(job_path, {**job, "root": str(self.root())})
            notes_path = runs / f"{stem}.notes.txt"
            notes_path.write_text(job["notes"], encoding="utf-8")
            command = self.build_command(job, notes_path)
        except OSError as error:
            self.status.setText(str(error))
            return
        self.job = job
        self.inputs.setEnabled(False)
        self.build_button.setEnabled(False)
        self.refresh_button.setEnabled(False)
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

    def build_command(self, job: dict, notes_path: Path) -> list[str]:
        """Pass the reviewed version and publication options as literal arguments."""
        command = ["-u", "build_setup.py", "--version", job["version"]]
        if job["publish"]:
            command.extend(["--publish-github", "--github-repo", job["repo"],
                            "--release-notes-file", str(notes_path)])
        return command

    def _read_output(self) -> None:
        chunk = self.decoder.decode(bytes(self.process.readAllStandardOutput()))
        if self.log_path and chunk:
            try:
                with self.log_path.open("a", encoding="utf-8") as stream:
                    stream.write(chunk)
            except OSError:
                pass
        self.line_buffer += chunk
        while "\n" in self.line_buffer:
            line, self.line_buffer = self.line_buffer.split("\n", 1)
            self._line(line.rstrip("\r"))

    def _line(self, line: str) -> None:
        self.log.appendPlainText(line)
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
        completed = "Tamamlandi. Dosyalar hazir."
        self.status.setText(completed if success else "Islem tamamlanamadi. Gunlugu inceleyin.")
        if success:
            self.progress.setValue(100)
        self._unlock()

    def _unlock(self) -> None:
        self.job = None
        self.inputs.setEnabled(True)
        self.refresh_button.setEnabled(True)
        self.refresh()

    def _process_error(self, _error) -> None:
        self.status.setText(f"Islem hatasi: {self.process.errorString()}")
        if self.process.state() == QProcess.ProcessState.NotRunning:
            self._unlock()

    def closeEvent(self, event: QCloseEvent) -> None:
        if self.job:
            self.status.setText("Islem devam ediyor. Tamamlaninca pencereyi kapatabilirsiniz.")
            event.ignore()
        else:
            event.accept()


BUILDER_NAME = "SetUpMaker"


def main() -> None:
    """Launch the standalone Gitterburg SetUpMaker."""
    from PySide6.QtWidgets import QApplication
    from ui_components.window_caption_service import install_window_captions
    import sys

    app = QApplication(sys.argv)
    configure_application(app)
    install_window_captions(app)
    window = SetupBuilderWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
