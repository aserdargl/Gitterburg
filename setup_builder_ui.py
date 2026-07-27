from __future__ import annotations

import json
import re
import subprocess
import sys
import threading
from pathlib import Path
from tkinter import BooleanVar, IntVar, StringVar, Tk, messagebox, ttk


APP_NAME = "Gitterburg"
BUILDER_NAME = "SetUpMaker"
BUILD_OUTPUT_ENCODING = "utf-8"
BUILD_OUTPUT_ERRORS = "replace"
SETUP_NAME_PREFIX = "SetUp_Gitterburg"
SETUP_PAYLOAD_DIR = "GitterburgSetUpFiles"
VERSION_PATTERN = re.compile(r"V?(\d+)(?:\.(\d+))?", re.IGNORECASE)


def app_base_path() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def find_project_root() -> Path:
    for candidate in (Path.cwd(), app_base_path(), app_base_path().parent):
        root = candidate.resolve()
        if (root / "build_setup.py").exists() and (root / "Gitterburg.spec").exists():
            return root
    raise RuntimeError("Gitterburg project folder could not be found.")


def python_executable(root: Path) -> str:
    candidate = root / ".venv" / "Scripts" / "python.exe"
    return str(candidate) if candidate.exists() else sys.executable


def read_version(root: Path) -> str:
    version_file = root / "version.txt"
    return version_file.read_text(encoding="utf-8").strip() if version_file.exists() else "-"


def load_publish_config(root: Path) -> dict:
    config_path = root / "update_publish_config.json"
    if not config_path.exists():
        return {}
    return json.loads(config_path.read_text(encoding="utf-8"))


def setup_name_for_version(version: str) -> str:
    return f"V{version} {SETUP_NAME_PREFIX}.exe"


def start_build_process(command: list[str], root: Path) -> subprocess.Popen:
    """Start the setup build with deterministic UTF-8 output decoding."""
    return subprocess.Popen(
        command, cwd=root, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, encoding=BUILD_OUTPUT_ENCODING, errors=BUILD_OUTPUT_ERRORS,
        bufsize=1,
    )


def version_parts(version: str) -> tuple[int, int]:
    match = VERSION_PATTERN.search(version or "")
    if not match:
        return (1, 0)
    return (int(match.group(1)), int(match.group(2) or 0))


class SetupBuilderWindow:
    def __init__(self):
        self.root_dir = find_project_root()
        major, minor = version_parts(read_version(self.root_dir))
        self.config = load_publish_config(self.root_dir)
        self.window = Tk()
        self.window.title(BUILDER_NAME)
        self.window.geometry("620x500")
        self.window.resizable(False, False)
        self.status = StringVar(value="Hazir. Setup'u kurmak icin butona basin.")
        self.detail = StringVar(value="Islem ayrintilari burada gorunecek.")
        self.percent = StringVar(value="0%")
        self.version = StringVar(value=f"Mevcut versiyon: V{read_version(self.root_dir)}")
        self.output = StringVar(value=f"Proje: {self.root_dir}")
        self.bump_minor = BooleanVar(value=False)
        self.bump_major = BooleanVar(value=False)
        self.manual_version = BooleanVar(value=False)
        self.major_value = IntVar(value=major)
        self.minor_value = IntVar(value=minor)
        self.publish_github = BooleanVar(value=False)
        self.delete_old_releases = BooleanVar(value=False)
        self.build_layout()

    def build_layout(self) -> None:
        container = ttk.Frame(self.window, padding=18)
        container.pack(fill="both", expand=True)
        ttk.Label(container, text="Gitterburg SetUpMaker", font=("Segoe UI", 16, "bold")).pack(anchor="w")
        ttk.Label(container, textvariable=self.version, font=("Segoe UI", 10)).pack(anchor="w", pady=(8, 0))
        ttk.Label(container, textvariable=self.output, font=("Segoe UI", 9), wraplength=575).pack(anchor="w", pady=(8, 16))
        self.build_version_options(container)
        ttk.Checkbutton(container, text="GitHub'a aktar (buyuk dosya, uzun surebilir)", variable=self.publish_github).pack(anchor="w", pady=(0, 4))
        ttk.Checkbutton(container, text="GitHub'daki gecmis surumleri sil", variable=self.delete_old_releases).pack(anchor="w", pady=(0, 10))
        ttk.Label(container, textvariable=self.status, font=("Segoe UI", 10)).pack(anchor="w", pady=(0, 6))
        ttk.Label(container, textvariable=self.detail, font=("Segoe UI", 9), wraplength=575).pack(anchor="w", pady=(0, 6))
        ttk.Label(container, textvariable=self.percent, font=("Segoe UI", 10, "bold")).pack(anchor="w", pady=(0, 6))
        self.progress = ttk.Progressbar(container, mode="determinate", maximum=100)
        self.progress.pack(fill="x", pady=(0, 18))
        self.build_buttons(container)

    def build_version_options(self, parent) -> None:
        group = ttk.LabelFrame(parent, text="Versiyon")
        group.pack(fill="x", pady=(0, 10))
        ttk.Checkbutton(group, text="Minor versiyonu arttir", variable=self.bump_minor, command=self.select_minor_bump).pack(anchor="w", padx=8, pady=(6, 2))
        ttk.Checkbutton(group, text="Major versiyonu arttir", variable=self.bump_major, command=self.select_major_bump).pack(anchor="w", padx=8, pady=2)
        ttk.Checkbutton(group, text="Manuel versiyon gir", variable=self.manual_version, command=self.sync_version_controls).pack(anchor="w", padx=8, pady=2)
        self.build_version_steppers(group)
        self.sync_version_controls()

    def build_version_steppers(self, parent) -> None:
        row = ttk.Frame(parent)
        row.pack(anchor="w", padx=8, pady=(4, 8))
        self.major_spin = self.version_spinbox(row, "Major", self.major_value)
        self.minor_spin = self.version_spinbox(row, "Minor", self.minor_value)

    def version_spinbox(self, parent, label: str, variable: IntVar):
        frame = ttk.Frame(parent)
        frame.pack(side="left", padx=(0, 10))
        ttk.Label(frame, text=label).pack(anchor="w")
        spinbox = ttk.Spinbox(frame, from_=0, to=99, width=6, textvariable=variable)
        spinbox.pack(anchor="w")
        return spinbox

    def sync_version_controls(self) -> None:
        manual_state = "normal" if self.manual_version.get() else "disabled"
        self.major_spin.configure(state=manual_state)
        self.minor_spin.configure(state=manual_state)

    def select_minor_bump(self) -> None:
        """Keep minor and major version increments mutually exclusive."""
        if self.bump_minor.get():
            self.bump_major.set(False)

    def select_major_bump(self) -> None:
        """Keep major and minor version increments mutually exclusive."""
        if self.bump_major.get():
            self.bump_minor.set(False)

    def selected_manual_version(self) -> str:
        major = max(0, int(self.major_value.get()))
        minor = max(0, int(self.minor_value.get()))
        return f"V{major}.{minor}"

    def build_buttons(self, parent) -> None:
        row = ttk.Frame(parent)
        row.pack(fill="x")
        self.start_button = ttk.Button(row, text="Setup'u Kur", command=self.start_build)
        self.start_button.pack(side="left")
        self.close_button = ttk.Button(row, text="Kapat", command=self.window.destroy)
        self.close_button.pack(side="right")

    def start_build(self) -> None:
        if getattr(self, "is_building", False):
            return
        self.is_building = True
        self.start_button.config(state="disabled")
        self.close_button.config(state="disabled")
        self.set_progress(0, "Setup yeniden olusturuluyor...")
        threading.Thread(target=self.run_build, daemon=True).start()

    def set_progress(self, percent: int, message: str) -> None:
        value = max(0, min(100, int(percent)))
        self.progress["value"] = value
        self.percent.set(f"{value}%")
        self.status.set(message)

    def handle_build_output(self, line: str) -> None:
        if line.startswith("DETAIL|"):
            message = line.strip().split("|", 1)[1]
            self.window.after(0, lambda: self.detail.set(message))
            return
        if not line.startswith("PROGRESS|"):
            return
        parts = line.strip().split("|", 2)
        if len(parts) == 3 and parts[1].isdigit():
            self.window.after(0, lambda: self.set_progress(int(parts[1]), parts[2]))

    def build_command(self) -> list[str]:
        command = [python_executable(self.root_dir), "build_setup.py"]
        if self.manual_version.get():
            command.extend(["--version", self.selected_manual_version()])
        elif self.bump_major.get():
            command.append("--bump-major")
        elif self.bump_minor.get():
            command.append("--bump-minor")
        if self.publish_github.get():
            command.append("--publish-github")
        if self.publish_github.get() and self.delete_old_releases.get():
            command.append("--delete-old-releases")
        return command

    def run_build(self) -> None:
        try:
            process = start_build_process(self.build_command(), self.root_dir)
            tail: list[str] = []
            assert process.stdout is not None
            for line in process.stdout:
                tail = (tail + [line])[-80:]
                self.handle_build_output(line)
            if process.wait() != 0:
                raise RuntimeError("".join(tail)[-3000:] or "Build failed.")
            self.window.after(0, self.finish_success)
        except Exception as exc:
            error_message = str(exc)
            self.window.after(0, lambda: self.finish_error(error_message))

    def finish_success(self) -> None:
        self.is_building = False
        self.start_button.config(state="normal")
        self.close_button.config(state="normal")
        version = read_version(self.root_dir)
        setup_path = self.root_dir / "dist_installer" / setup_name_for_version(version)
        payload_path = self.root_dir / "dist_installer" / SETUP_PAYLOAD_DIR
        self.version.set(f"Mevcut versiyon: V{version}")
        self.set_progress(100, "Setup guncellendi.")
        self.output.set(f"Hazir setup: {setup_path}\nDosyalar: {payload_path}")
        messagebox.showinfo(BUILDER_NAME, f"Setup guncellendi.\n\n{setup_path}\n{payload_path}")

    def finish_error(self, message: str) -> None:
        self.is_building = False
        self.start_button.config(state="normal")
        self.close_button.config(state="normal")
        self.status.set("Setup guncellenemedi.")
        messagebox.showerror(BUILDER_NAME, f"Setup guncellenemedi:\n{message}")

    def run(self) -> None:
        self.window.mainloop()


if __name__ == "__main__":
    SetupBuilderWindow().run()
