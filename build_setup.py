from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import msvcrt
import zipfile
import tomllib
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory, gettempdir

from setup_build_status import pyinstaller_stage
from setup_build_process import BuildStopped, join_build_job, run_build_tree
from services.qt_widgets_bundle import qt_widgets_build_environment
from setup_orca_runtime import cache_orca_runtime, stage_orca_runtime
from setup_sla_runtime import cache_sla_runtimes, stage_sla_runtimes
from setup_release_version import (
    NUMERIC_VERSION, RELEASE_SETUP_ASSET_NAME, installer_basename,
    normalize_release_version, release_tag, selected_version_label,
)


ROOT = Path(__file__).resolve().parent
APP_NAME = "Gitterburg"
SETUP_PAYLOAD_DIR = "GitterburgSetUpFiles"
SETUP_ZIP_NAME = "Gitterburg_Setup.zip"
WIZARD_FILE_NAME = "gitterburg_setup_wizard.py"
PUBLISH_CONFIG_FILE = ROOT / "update_publish_config.json"
VERSION_FILE = ROOT / "version.txt"
APP_VERSION_FILE = ROOT / "app_version.py"
BUILD_SEQUENCE_FILE = ROOT / "build_sequence.txt"
VERSION_PATTERN = re.compile(r"V?(\d+)(?:\.(\d+))?", re.IGNORECASE)
UPDATE_SEQUENCE_PATTERN = re.compile(r"APP_UPDATE_SEQUENCE\s*=\s*(\d+)")
MYDRIVE_DEFAULT_DIR = Path(r"C:\Users\Ahmet Serdar\MyDrive\X-MySoftware\Gitterburg")
RUST_ACCELERATION_MANIFEST = ROOT / "rust" / "gitterburg_accel" / "Cargo.toml"
RUST_BUILD_SCRIPT = ROOT / "build_rust_acceleration.ps1"
GITHUB_CLI_CANDIDATES = (
    Path(r"C:\Program Files\GitHub CLI\gh.exe"),
    Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "GitHub CLI" / "gh.exe",
)
GITHUB_AUTH_CHECK_ARGS = ("auth", "status")
GITHUB_RELEASE_LIST_LIMIT = "100"
GITHUB_RELEASE_NOT_FOUND_TEXT = "release not found"
DEFAULT_BUILD_SEQUENCE = 0
APP_PACKAGE_PROGRESS_START = 18
APP_PACKAGE_PROGRESS_END = 68
SETUP_PACKAGE_PROGRESS_START = 78
SETUP_PACKAGE_PROGRESS_END = 84


SETUP_WIZARD_SOURCE = r'''from __future__ import annotations

import contextlib
import ctypes
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import tkinter as tk
import winreg
import zipfile
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory, gettempdir
from tkinter import BooleanVar, StringVar, Tk, filedialog, messagebox, ttk
from services.update_installation import (
    UPDATE_SCRIPT_NAME, register_update_task, replace_application, require_application_stopped,
)


APP_NAME = "Gitterburg"
APP_VERSION = "__APP_VERSION__"
APP_UPDATE_SEQUENCE = __APP_UPDATE_SEQUENCE__
SETUP_ZIP_NAME = "Gitterburg_Setup.zip"
SETUP_MUSIC_FILE = "kadim_bir_nizam.mp3"
SETUP_MUSIC_ALIAS = "gitterburg_setup_music"
SETUP_MUSIC_ON_LABEL = "Music: On"
SETUP_MUSIC_OFF_LABEL = "Music: Off"
SETUP_SLIDE_FILES = (
    "setup_slide_01.bmp",
    "setup_slide_02.bmp",
    "setup_slide_03.bmp",
    "setup_slide_04.bmp",
)
UNINSTALL_REGISTRY_KEY = rf"Software\Microsoft\Windows\CurrentVersion\Uninstall\{APP_NAME}"
APP_SETTINGS_REGISTRY_KEY = rf"HKCU\Software\{APP_NAME}"
DEFAULT_INSTALL_DIR = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / APP_NAME
UNINSTALL_REGISTRY_ROOTS = (
    (winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Uninstall"),
    (winreg.HKEY_LOCAL_MACHINE, r"Software\Microsoft\Windows\CurrentVersion\Uninstall"),
    (winreg.HKEY_LOCAL_MACHINE, r"Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
)
LEGACY_INSTALL_DIRS = (
    Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / APP_NAME,
    Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / APP_NAME,
)


def bundled_path(name: str) -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base / name


def external_path(*parts: str) -> Path:
    base = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent
    return base.joinpath(*parts)


def mci_send(command: str) -> int:
    with contextlib.suppress(Exception):
        return int(ctypes.windll.winmm.mciSendStringW(command, None, 0, None))
    return 1


def start_setup_music() -> bool:
    music_path = bundled_path(SETUP_MUSIC_FILE)
    if not music_path.exists():
        return False
    mci_send(f"close {SETUP_MUSIC_ALIAS}")
    opened = mci_send(f'open "{music_path}" type mpegvideo alias {SETUP_MUSIC_ALIAS}') == 0
    return opened and mci_send(f"play {SETUP_MUSIC_ALIAS} repeat") == 0


def stop_setup_music() -> None:
    mci_send(f"stop {SETUP_MUSIC_ALIAS}")
    mci_send(f"close {SETUP_MUSIC_ALIAS}")


def create_shortcut(shortcut_path: Path, target_exe: Path) -> None:
    shortcut_path.parent.mkdir(parents=True, exist_ok=True)
    ps_command = f"$s=New-Object -ComObject WScript.Shell;$l=$s.CreateShortcut('{shortcut_path}');$l.TargetPath='{target_exe}';$l.WorkingDirectory='{target_exe.parent}';$l.IconLocation='{target_exe}';$l.Save()"
    subprocess.run(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps_command], check=True)


def create_desktop_shortcut(target_exe: Path) -> None:
    desktop = Path(os.environ.get("USERPROFILE", str(Path.home()))) / "Desktop"
    create_shortcut(desktop / f"{APP_NAME}.lnk", target_exe)


def create_start_menu_shortcut(target_exe: Path) -> None:
    programs = Path(os.environ.get("APPDATA", str(Path.home()))) / "Microsoft" / "Windows" / "Start Menu" / "Programs"
    create_shortcut(programs / APP_NAME / f"{APP_NAME}.lnk", target_exe)


def install_size_kb(path: Path) -> int:
    with contextlib.suppress(Exception):
        return max(1, sum(item.stat().st_size for item in path.rglob("*") if item.is_file()) // 1024)
    return 1


def is_running_as_admin() -> bool:
    with contextlib.suppress(Exception):
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    return False


def quoted_windows_args(args: list[str]) -> str:
    return " ".join(f'"{arg}"' if " " in arg else arg for arg in args)


def run_elevated_and_wait(exe: Path, args: list[str]) -> int:
    command = ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command"]
    script = f"$p=Start-Process -FilePath '{exe}' -ArgumentList '{quoted_windows_args(args)}' -Verb RunAs -Wait -PassThru; exit $p.ExitCode"
    return subprocess.run([*command, script], check=False).returncode


def read_uninstall_entries() -> list[dict[str, str]]:
    entries: list[dict[str, str]] = []
    for root, subkey in UNINSTALL_REGISTRY_ROOTS:
        entries.extend(read_uninstall_entries_from_root(root, subkey))
    return entries


def read_uninstall_entries_from_root(root, subkey: str) -> list[dict[str, str]]:
    with contextlib.suppress(OSError), winreg.OpenKey(root, subkey) as key:
        return [read_uninstall_entry(key, index) for index in range(winreg.QueryInfoKey(key)[0])]
    return []


def read_uninstall_entry(parent_key, index: int) -> dict[str, str]:
    name = winreg.EnumKey(parent_key, index)
    with contextlib.suppress(OSError), winreg.OpenKey(parent_key, name) as key:
        return {
            "display_name": str(read_registry_value(key, "DisplayName")),
            "uninstall_string": str(read_registry_value(key, "UninstallString")),
            "install_location": str(read_registry_value(key, "InstallLocation")),
        }
    return {}


def read_registry_value(key, name: str) -> str:
    with contextlib.suppress(OSError):
        return winreg.QueryValueEx(key, name)[0] or ""
    return ""


def parse_uninstall_exe(command: str) -> Path | None:
    cleaned = command.strip()
    if not cleaned:
        return None
    if cleaned.startswith('"'):
        return Path(cleaned.split('"', 2)[1])
    return Path(cleaned.split(" ", 1)[0])


def is_legacy_gitterburg_entry(entry: dict[str, str], target_dir: Path) -> bool:
    name = entry.get("display_name", "")
    install_location = Path(entry.get("install_location", "") or ".")
    uninstall_exe = parse_uninstall_exe(entry.get("uninstall_string", ""))
    uses_inno_uninstaller = bool(uninstall_exe and uninstall_exe.name.lower().startswith("unins"))
    return name.startswith(APP_NAME) and (uses_inno_uninstaller or install_location.resolve() != target_dir.resolve())


def uninstall_legacy_entry(entry: dict[str, str]) -> None:
    uninstall_exe = parse_uninstall_exe(entry.get("uninstall_string", ""))
    if not uninstall_exe or not uninstall_exe.exists():
        return
    if uninstall_exe.name.lower().startswith("unins"):
        code = run_elevated_and_wait(uninstall_exe, ["/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"])
    else:
        code = subprocess.run([str(uninstall_exe)], check=False).returncode
    if code not in (0, 3010):
        raise RuntimeError(f"Old {APP_NAME} could not be removed: {uninstall_exe}")


def remove_legacy_install_dirs(target_dir: Path) -> None:
    for path in LEGACY_INSTALL_DIRS:
        if path.exists() and path.resolve() != target_dir.resolve():
            shutil.rmtree(path)


def remove_existing_gitterburg_installations(target_dir: Path) -> None:
    for entry in read_uninstall_entries():
        if is_legacy_gitterburg_entry(entry, target_dir):
            uninstall_legacy_entry(entry)
    remove_legacy_install_dirs(target_dir)


def write_uninstaller(target_dir: Path) -> Path:
    path = target_dir / f"Uninstall_{APP_NAME}.cmd"
    desktop = Path(os.environ.get("USERPROFILE", str(Path.home()))) / "Desktop" / f"{APP_NAME}.lnk"
    start_menu = Path(os.environ.get("APPDATA", str(Path.home()))) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / APP_NAME
    cleanup = f"""@echo off
setlocal
set "INSTALL_DIR={target_dir}"
set "DESKTOP_SHORTCUT={desktop}"
set "START_MENU_DIR={start_menu}"
set "CLEANUP=%TEMP%\\Gitterburg_Uninstall_%RANDOM%%RANDOM%.cmd"
> "%CLEANUP%" echo @echo off
>> "%CLEANUP%" echo timeout /t 2 /nobreak ^>nul
>> "%CLEANUP%" echo taskkill /IM Gitterburg.exe /F ^>nul 2^>nul
>> "%CLEANUP%" echo schtasks /Delete /TN "Gitterburg Automatic Update" /F ^>nul 2^>nul
>> "%CLEANUP%" echo del /f /q "%DESKTOP_SHORTCUT%" ^>nul 2^>nul
>> "%CLEANUP%" echo rmdir /s /q "%START_MENU_DIR%" ^>nul 2^>nul
>> "%CLEANUP%" echo reg delete "HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\{APP_NAME}" /f ^>nul 2^>nul
>> "%CLEANUP%" echo reg delete "HKLM\\Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\{APP_NAME}" /f ^>nul 2^>nul
>> "%CLEANUP%" echo reg delete "{APP_SETTINGS_REGISTRY_KEY}" /f ^>nul 2^>nul
>> "%CLEANUP%" echo rmdir /s /q "%INSTALL_DIR%" ^>nul 2^>nul
start "" /min cmd.exe /c "%CLEANUP%"
endlocal
exit /b 0
"""
    path.write_text(cleanup, encoding="utf-8")
    return path


def register_uninstaller(target_dir: Path, target_exe: Path, uninstaller_path: Path) -> None:
    uninstall_command = f'cmd.exe /c ""{uninstaller_path}""'
    registry_root = winreg.HKEY_LOCAL_MACHINE if is_running_as_admin() else winreg.HKEY_CURRENT_USER
    with winreg.CreateKey(registry_root, UNINSTALL_REGISTRY_KEY) as key:
        winreg.SetValueEx(key, "DisplayName", 0, winreg.REG_SZ, APP_NAME)
        winreg.SetValueEx(key, "DisplayVersion", 0, winreg.REG_SZ, APP_VERSION)
        winreg.SetValueEx(key, "Publisher", 0, winreg.REG_SZ, "Ahmet Serdar")
        winreg.SetValueEx(key, "InstallLocation", 0, winreg.REG_SZ, str(target_dir))
        winreg.SetValueEx(key, "DisplayIcon", 0, winreg.REG_SZ, str(target_exe))
        winreg.SetValueEx(key, "UninstallString", 0, winreg.REG_SZ, uninstall_command)
        winreg.SetValueEx(key, "QuietUninstallString", 0, winreg.REG_SZ, uninstall_command)
        winreg.SetValueEx(key, "EstimatedSize", 0, winreg.REG_DWORD, install_size_kb(target_dir))
        winreg.SetValueEx(key, "NoModify", 0, winreg.REG_DWORD, 1)
        winreg.SetValueEx(key, "NoRepair", 0, winreg.REG_DWORD, 1)


class SetupWizard:
    def __init__(self):
        self.root = Tk()
        self.root.title(f"{APP_NAME} Setup")
        self.root.geometry("680x420")
        self.root.resizable(False, False)
        self.root.configure(bg="#C0C0C0")
        self.root.protocol("WM_DELETE_WINDOW", self.cancel)
        self.install_dir = StringVar(value=str(DEFAULT_INSTALL_DIR))
        self.desktop_shortcut = BooleanVar(value=True)
        self.license_accepted = BooleanVar(value=False)
        self.page_index = 0
        self.installing = False
        self.music_playing = False
        self.slide_index = 0
        self.slide_images = []
        self.configure_style()
        self.build_shell()
        self.load_slides()
        self.rotate_slide()
        self.show_page(0)

    def configure_style(self) -> None:
        self.classic_bg = "#C0C0C0"
        self.classic_blue = "#000080"
        self.classic_text = "#000000"
        self.root.option_add("*Font", "{MS Sans Serif} 9")
        style = ttk.Style(self.root)
        with contextlib.suppress(Exception):
            style.theme_use("clam")
        style.configure("Win95.Horizontal.TProgressbar", troughcolor="#FFFFFF", background="#000080")

    def build_shell(self) -> None:
        outer = tk.Frame(self.root, bg=self.classic_bg, bd=2, relief="raised")
        outer.pack(fill="both", expand=True, padx=8, pady=8)
        body = tk.Frame(outer, bg=self.classic_bg)
        body.pack(fill="both", expand=True, padx=10, pady=(10, 6))
        self.build_visual_panel(body)
        self.build_page_container(body)
        self.build_footer(outer)

    def build_visual_panel(self, parent) -> None:
        panel = tk.Frame(parent, bg=self.classic_blue, bd=2, relief="sunken", width=250)
        panel.pack(side="left", fill="y", padx=(0, 12))
        panel.pack_propagate(False)
        self.slide_label = tk.Label(panel, bg=self.classic_blue, bd=0)
        self.slide_label.pack(anchor="n", padx=8, pady=(8, 6))
        tk.Label(panel, text="Gitterburg Setup", bg=self.classic_blue, fg="#FFFFFF", font=("MS Sans Serif", 12, "bold")).pack(anchor="w", padx=10)
        tk.Label(panel, text="Classic installer experience", bg=self.classic_blue, fg="#DDEBFF", font=("MS Sans Serif", 8)).pack(anchor="w", padx=10)

    def build_page_container(self, parent) -> None:
        right = tk.Frame(parent, bg=self.classic_bg)
        right.pack(side="left", fill="both", expand=True)
        self.container = tk.Frame(right, bg=self.classic_bg, bd=2, relief="sunken")
        self.container.pack(fill="both", expand=True)

    def build_footer(self, parent) -> None:
        footer = tk.Frame(parent, bg=self.classic_bg)
        footer.pack(fill="x", padx=10, pady=(0, 10))
        self.music_btn = self.classic_button(footer, SETUP_MUSIC_OFF_LABEL, self.toggle_music)
        self.music_btn.pack(side="left")
        self.cancel_btn = self.classic_button(footer, "Cancel", self.cancel)
        self.next_btn = self.classic_button(footer, "Next >", self.next)
        self.back_btn = self.classic_button(footer, "< Back", self.back)
        self.cancel_btn.pack(side="right")
        self.next_btn.pack(side="right", padx=(0, 6))
        self.back_btn.pack(side="right", padx=(0, 6))

    def toggle_music(self) -> None:
        if self.music_playing:
            stop_setup_music()
            self.music_playing = False
        else:
            self.music_playing = start_setup_music()
        self.music_btn.config(text=SETUP_MUSIC_ON_LABEL if self.music_playing else SETUP_MUSIC_OFF_LABEL)

    def classic_button(self, parent, text: str, command):
        return tk.Button(parent, text=text, command=command, width=10, bg=self.classic_bg, fg=self.classic_text, relief="raised", bd=2, font=("MS Sans Serif", 9))

    def load_slides(self) -> None:
        for name in SETUP_SLIDE_FILES:
            with contextlib.suppress(Exception):
                self.slide_images.append(tk.PhotoImage(file=str(bundled_path(name))))

    def rotate_slide(self) -> None:
        if self.slide_images:
            self.slide_label.config(image=self.slide_images[self.slide_index % len(self.slide_images)])
            self.slide_index += 1
        self.root.after(2400, self.rotate_slide)

    def clear_container(self) -> None:
        for child in self.container.winfo_children():
            child.destroy()

    def show_page(self, index: int) -> None:
        self.page_index = index
        self.clear_container()
        self.back_btn.config(state="normal" if index > 0 and not self.installing else "disabled")
        self.cancel_btn.config(state="normal" if not self.installing else "disabled")
        [self.render_welcome, self.render_license, self.render_location, self.render_install][min(index, 3)]()
        self.sync_next_button()

    def sync_next_button(self) -> None:
        if self.page_index == 1:
            state = "normal" if self.license_accepted.get() else "disabled"
            self.next_btn.config(text="Next >", command=self.next, state=state)
        elif self.page_index == 2:
            self.next_btn.config(text="Install", command=self.start_install, state="normal")
        else:
            self.next_btn.config(text="Next >", command=self.next, state="normal")

    def title(self, text: str) -> None:
        tk.Label(self.container, text=text, bg=self.classic_bg, fg=self.classic_text, font=("MS Sans Serif", 14, "bold")).pack(anchor="w", padx=14, pady=(14, 12))

    def render_welcome(self) -> None:
        self.title(f"Welcome to the {APP_NAME} Setup Wizard")
        tk.Label(self.container, text=f"This wizard will install {APP_NAME} on your computer.\n\nClick Next to choose the installation folder.", bg=self.classic_bg, fg=self.classic_text, justify="left").pack(anchor="w", padx=14)

    def license_text(self) -> str:
        path = bundled_path("LICENSE.md")
        with contextlib.suppress(Exception):
            return path.read_text(encoding="utf-8")
        return "License text could not be loaded. Do not install Gitterburg unless you accept the license terms."

    def render_license(self) -> None:
        self.title("License Agreement")
        box = tk.Text(self.container, wrap="word", height=10, bg="#FFFFFF", fg=self.classic_text, bd=2, relief="sunken", font=("MS Sans Serif", 8))
        box.pack(fill="both", expand=True, padx=14, pady=(0, 8))
        box.insert("1.0", self.license_text())
        box.config(state="disabled")
        tk.Checkbutton(self.container, text="I accept the license agreement", variable=self.license_accepted, command=self.sync_next_button, bg=self.classic_bg).pack(anchor="w", padx=14)

    def render_location(self) -> None:
        self.title("Choose Install Location")
        tk.Label(self.container, text=f"Select the folder where {APP_NAME} will be installed.", bg=self.classic_bg).pack(anchor="w", padx=14, pady=(0, 10))
        row = tk.Frame(self.container, bg=self.classic_bg)
        row.pack(fill="x", padx=14, pady=(0, 12))
        tk.Entry(row, textvariable=self.install_dir, bd=2, relief="sunken").pack(side="left", fill="x", expand=True)
        self.classic_button(row, "Browse...", self.browse).pack(side="left", padx=(8, 0))
        tk.Checkbutton(self.container, text="Create a desktop shortcut", variable=self.desktop_shortcut, bg=self.classic_bg).pack(anchor="w", padx=14)

    def render_install(self) -> None:
        self.title("Installing")
        self.status = StringVar(value="Ready to install.")
        tk.Label(self.container, textvariable=self.status, bg=self.classic_bg).pack(anchor="w", padx=14, pady=(0, 14))
        self.progress = ttk.Progressbar(self.container, mode="indeterminate", style="Win95.Horizontal.TProgressbar")
        self.progress.pack(fill="x", padx=14)

    def render_finished(self, target_exe: Path) -> None:
        self.installing = False
        self.clear_container()
        self.title("Setup Complete")
        tk.Label(self.container, text=f"{APP_NAME} has been installed successfully.\n\nInstalled app:\n{target_exe}", bg=self.classic_bg, justify="left").pack(anchor="w", padx=14)
        self.back_btn.config(state="disabled")
        self.cancel_btn.config(state="disabled")
        self.next_btn.config(text="Finish", command=self.finish_close, state="normal")

    def browse(self) -> None:
        selected = filedialog.askdirectory(initialdir=self.install_dir.get() or str(Path.home()))
        if selected:
            self.install_dir.set(selected)

    def next(self) -> None:
        self.show_page(self.page_index + 1)

    def back(self) -> None:
        self.show_page(max(0, self.page_index - 1))

    def cancel(self) -> None:
        if not self.installing:
            stop_setup_music()
            self.root.destroy()

    def finish_close(self) -> None:
        stop_setup_music()
        self.root.destroy()

    def start_install(self) -> None:
        target = Path(self.install_dir.get()).expanduser()
        if not str(target).strip():
            messagebox.showerror(f"{APP_NAME} Setup", "Please choose an installation folder.")
            return
        self.show_page(3)
        self.installing = True
        self.back_btn.config(state="disabled")
        self.next_btn.config(state="disabled")
        self.cancel_btn.config(state="disabled")
        self.progress.start(12)
        self.status.set("Preparing install...")
        threading.Thread(target=self.install, args=(target,), daemon=True).start()

    def update_install_status(self, message: str) -> None:
        self.root.after(0, lambda: self.status.set(message))

    def source_dir(self, temp_dir: Path) -> Path:
        embedded_zip = bundled_path(SETUP_ZIP_NAME)
        if embedded_zip.exists():
            with zipfile.ZipFile(embedded_zip) as archive:
                archive.extractall(temp_dir)
            return temp_dir / APP_NAME
        return external_path("__SETUP_PAYLOAD_DIR__", APP_NAME)

    def install(self, target_dir: Path) -> None:
        try:
            require_application_stopped(target_dir)
            self.update_install_status("Preparing setup files...")
            with tempfile.TemporaryDirectory(prefix="GitterburgSetupPayload_") as directory:
                source_dir = self.source_dir(Path(directory))
                if not source_dir.is_dir():
                    raise FileNotFoundError(f"Setup payload was not found: {source_dir}")
                self.update_install_status("Removing previous Gitterburg installs...")
                remove_existing_gitterburg_installations(target_dir)
                self.update_install_status("Installing application files...")
                replace_application(source_dir, target_dir, allow_repair=True)
            target_exe = target_dir / f"{APP_NAME}.exe"
            uninstaller_path = write_uninstaller(target_dir)
            self.update_install_status("Registering uninstaller...")
            register_uninstaller(target_dir, target_exe, uninstaller_path)
            write_update_state(target_dir)
            register_update_task(target_dir, bundled_path(UPDATE_SCRIPT_NAME))
            self.update_install_status("Creating Start Menu shortcut...")
            create_start_menu_shortcut(target_exe)
            if self.desktop_shortcut.get():
                self.update_install_status("Creating desktop shortcut...")
                create_desktop_shortcut(target_exe)
            self.root.after(0, lambda: self.finish_success(target_exe))
        except Exception as exc:
            message = str(exc)
            if isinstance(exc, PermissionError):
                message = ("Windows denied access to an installation file. Close all Gitterburg "
                           "windows and check Task Manager for background Gitterburg.exe processes. "
                           "If the error persists, run Setup as administrator."
                           f"\n\n{message}")
            self.root.after(0, lambda message=message: self.finish_error(message))

    def finish_success(self, target_exe: Path) -> None:
        self.progress.stop()
        self.render_finished(target_exe)

    def finish_error(self, message: str) -> None:
        self.installing = False
        self.progress.stop()
        messagebox.showerror(f"{APP_NAME} Setup", f"Installation failed:\n{message}")
        self.show_page(2)

    def run(self) -> None:
        self.root.mainloop()


def write_update_state(target: Path) -> None:
    state = {"version": APP_VERSION, "sequence": APP_UPDATE_SEQUENCE}
    pending = target / "update_state.json.part"
    pending.write_text(json.dumps(state), encoding="utf-8")
    pending.replace(target / "update_state.json")


def run_silent_update(target: Path) -> int:
    """Apply the bundled update without creating a window or deleting user files."""
    try:
        # Setup normally requests elevation. The SYSTEM task already has it.
        if not is_running_as_admin():
            return 1
        state_path = target / "update_state.json"
        if state_path.exists():
            current = json.loads(state_path.read_text(encoding="utf-8"))
            if int(current.get("sequence", 0)) >= APP_UPDATE_SEQUENCE:
                return 0
        require_application_stopped(target)
        with tempfile.TemporaryDirectory(prefix="GitterburgSetupPayload_") as directory:
            with zipfile.ZipFile(bundled_path(SETUP_ZIP_NAME)) as archive:
                archive.extractall(directory)
            source = Path(directory) / APP_NAME
            if (target / UPDATE_SCRIPT_NAME).is_file():
                shutil.copy2(bundled_path(UPDATE_SCRIPT_NAME), source / UPDATE_SCRIPT_NAME)
            replace_application(source, target)
        uninstaller = target / f"Uninstall_{APP_NAME}.cmd"
        register_uninstaller(target, target / f"{APP_NAME}.exe", uninstaller)
        write_update_state(target)
        return 0
    except Exception as error:
        (target / "update_error.log").write_text(str(error), encoding="utf-8")
        return 1


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--silent-update":
        sys.exit(run_silent_update(Path(sys.argv[2]).resolve()))
    SetupWizard().run()
'''


def progress(percent: int, message: str) -> None:
    print(f"PROGRESS|{int(percent)}|{message}", flush=True)


def detail(message: str) -> None:
    """Emit a detailed build activity message for SetUpMaker."""
    print(f"DETAIL|{message}", flush=True)


def acquire_build_lock():
    project_id = hashlib.sha256(os.path.normcase(str(ROOT)).encode()).hexdigest()
    path = Path(gettempdir()) / f"gitterburg-setup-{project_id}.lock"
    try:
        fd = os.open(path, os.O_BINARY | os.O_RDWR | os.O_CREAT | os.O_TEMPORARY)
        handle = os.fdopen(fd, "r+b")
        try:
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            handle.close()
            raise
    except OSError as exc:
        raise RuntimeError("Another setup build is already running.") from exc
    return handle


def release_build_lock(handle) -> None:
    handle.seek(0)
    msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
    handle.close()


def run(command: list[str]) -> None:
    subprocess.run(command, cwd=ROOT, check=True)


def run_pyinstaller(
    command: list[str], progress_start: int, progress_end: int, *, environment: dict[str, str] | None = None,
) -> None:
    """Run PyInstaller while forwarding meaningful build details."""
    process = subprocess.Popen(
        command, cwd=ROOT, stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT, text=True, env=environment,
    )
    assert process.stdout is not None
    current_progress = progress_start
    for line in process.stdout:
        current_progress = forward_pyinstaller_line(
            line, current_progress, progress_start, progress_end,
        )
    if process.wait() != 0:
        raise subprocess.CalledProcessError(process.returncode, command)


def forward_pyinstaller_line(line: str, current: int, start: int, end: int) -> int:
    """Forward output and return monotonic setup progress."""
    print(line, end="", flush=True)
    stage = pyinstaller_stage(line)
    if not stage:
        return current
    current = max(current, scaled_progress(stage[0], start, end))
    progress(current, stage[1])
    return current


def scaled_progress(fraction: float, start: int, end: int) -> int:
    """Scale normalized phase progress into a bounded setup progress range."""
    return int(start + ((end - start) * fraction))


def retry_remove_readonly(function, path: str, _exc_info) -> None:
    os.chmod(path, stat.S_IWRITE | stat.S_IREAD | stat.S_IEXEC)
    function(path)


def remove_path(path: Path) -> None:
    if path.is_dir():
        shutil.rmtree(path, onexc=retry_remove_readonly)
    elif path.exists():
        path.chmod(stat.S_IWRITE | stat.S_IREAD)
        path.unlink()


def load_publish_config() -> dict:
    if not PUBLISH_CONFIG_FILE.exists():
        return {}
    return json.loads(PUBLISH_CONFIG_FILE.read_text(encoding="utf-8"))


def normalize_version(version: str, default: str | None = None) -> str:
    label = str(version or "").strip()
    if not label:
        label = VERSION_FILE.read_text(encoding="utf-8") if default is None else default
    return normalize_release_version(label)


def version_file_value(version: str) -> str:
    label = normalize_version(version)
    return label.removeprefix("V") if NUMERIC_VERSION.fullmatch(label) else label


def read_version() -> str:
    return normalize_version(VERSION_FILE.read_text(encoding="utf-8"))


def read_build_sequence() -> int:
    """Read the local monotonically increasing setup sequence."""
    if not BUILD_SEQUENCE_FILE.exists():
        return DEFAULT_BUILD_SEQUENCE
    match = re.search(r"\d+", BUILD_SEQUENCE_FILE.read_text(encoding="utf-8"))
    return int(match.group(0)) if match else DEFAULT_BUILD_SEQUENCE


def write_build_sequence(sequence: int) -> None:
    """Persist the local setup sequence."""
    BUILD_SEQUENCE_FILE.write_text(f"{max(DEFAULT_BUILD_SEQUENCE, int(sequence))}\n", encoding="utf-8")


def read_app_update_sequence() -> int:
    """Read the update sequence embedded into the application source."""
    if not APP_VERSION_FILE.exists():
        return DEFAULT_BUILD_SEQUENCE
    match = UPDATE_SEQUENCE_PATTERN.search(APP_VERSION_FILE.read_text(encoding="utf-8"))
    return int(match.group(1)) if match else DEFAULT_BUILD_SEQUENCE


def next_build_sequence() -> int:
    """Return the next setup sequence number."""
    return max(read_build_sequence(), read_app_update_sequence()) + 1


def write_version(version: str, sequence: int | None = None) -> None:
    """Persist app version and update sequence into source files."""
    update_sequence = read_build_sequence() if sequence is None else sequence
    VERSION_FILE.write_text(version_file_value(version), encoding="utf-8")
    APP_VERSION_FILE.write_text(app_version_source(version, update_sequence), encoding="utf-8")
    synchronize_version_mirrors(version_file_value(version))


def synchronize_version_mirrors(version: str) -> None:
    """Update project metadata from the release version selected for version.txt."""
    if not NUMERIC_VERSION.fullmatch(version):
        return
    project_path = ROOT / "pyproject.toml"
    project_source = project_path.read_text(encoding="utf-8")
    project_path.write_text(re.sub(r'(?m)^version = "[^"]+"', f'version = "{version}"', project_source), encoding="utf-8")


def app_version_source(version: str, sequence: int) -> str:
    """Build generated app_version.py contents."""
    return (
        '"""Generated by build_setup.py."""\n\n'
        f"APP_VERSION = {json.dumps(version_file_value(version), ensure_ascii=False)}\n"
        f"APP_UPDATE_SEQUENCE = {max(DEFAULT_BUILD_SEQUENCE, int(sequence))}\n"
    )


def bump_minor(version: str) -> str:
    """Increment the second and final application version component."""
    match = NUMERIC_VERSION.fullmatch(normalize_version(version))
    if match is None:
        raise ValueError(f"Invalid version string: {version}")
    major = int(match.group(1))
    minor = int(match.group(2) or 0) + 1
    return normalize_version(f"V{major}.{minor}")


def bump_major(version: str) -> str:
    """Return version with the major number incremented."""
    match = NUMERIC_VERSION.fullmatch(normalize_version(version))
    if match is None:
        raise ValueError(f"Invalid version string: {version}")
    return f"V{int(match.group(1)) + 1}.0"


def resolve_build_version(
    current_version: str,
    bump_minor_version: bool,
    bump_major_version: bool,
    manual_version: str | None,
) -> str:
    """Resolve the version that should be used for this setup."""
    if manual_version is not None:
        return selected_version_label(manual_version)
    if bump_major_version:
        return bump_major(current_version)
    if bump_minor_version:
        return bump_minor(current_version)
    return normalize_version(current_version)


def setup_name_for_version(version: str) -> str:
    return installer_basename(version)


def build_app(workspace: Path) -> None:
    ensure_build_dependencies()
    progress(12, "Building shared Rust calculation core...")
    build_rust_acceleration()
    environment = qt_widgets_build_environment(workspace)
    progress(18, "Building Gitterburg app with PyInstaller...")
    command = [
        sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
        "--distpath", str(workspace / "dist_release"), "--workpath", str(workspace / "build_release"), "Gitterburg.spec",
    ]
    run_pyinstaller(command, APP_PACKAGE_PROGRESS_START, APP_PACKAGE_PROGRESS_END, environment=environment)


def build_rust_acceleration() -> None:
    """Build and install the native module before PyInstaller discovery."""
    run([
        "powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass",
        "-File", str(RUST_BUILD_SCRIPT),
        "-Python", sys.executable,
        "-Manifest", str(RUST_ACCELERATION_MANIFEST),
    ])


def write_setup_zip(payload_app_dir: Path, workspace: Path) -> Path:
    detail("Kurulum dosyalari tek bir sikistirilmis pakette birlestiriliyor.")
    setup_zip = workspace / SETUP_ZIP_NAME
    with zipfile.ZipFile(setup_zip, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for path in payload_app_dir.rglob("*"):
            if path.is_file():
                archive.write(path, path.relative_to(payload_app_dir.parent))
    return setup_zip


def build_setup_exe(version: str, setup_zip: Path) -> Path:
    workspace = setup_zip.parent
    wizard = workspace / WIZARD_FILE_NAME
    source = SETUP_WIZARD_SOURCE.replace('"__APP_VERSION__"', json.dumps(version, ensure_ascii=False))
    source = source.replace("__APP_UPDATE_SEQUENCE__", str(read_build_sequence()))
    source = source.replace("__SETUP_PAYLOAD_DIR__", SETUP_PAYLOAD_DIR)
    wizard.write_text(source, encoding="utf-8")
    setup_name = setup_name_for_version(version)
    run_setup_pyinstaller(setup_name, setup_zip, wizard)
    return workspace / "setup_dist" / f"{setup_name}.exe"


def setup_tk_data_arguments(staging: Path) -> list[str]:
    from PyInstaller.utils.hooks.tcl_tk import tcltk_info

    if not tcltk_info.available:
        raise RuntimeError("Tcl/Tk is required to build the setup wizard.")

    arguments = []
    library_dir = Path(sys.base_prefix) / "tcl"
    libraries = (
        ("tcl", tcltk_info.tcl_version, tcltk_info.tcl_data_dir, "init.tcl"),
        ("tk", tcltk_info.tk_version, tcltk_info.tk_data_dir, "tk.tcl"),
    )
    for name, version, data_dir, startup_script in libraries:
        if data_dir and (Path(data_dir) / startup_script).is_file():
            continue

        # Python 3.14 can store the script libraries in ZIP files mounted by
        # Tcl. PyInstaller's filesystem scan cannot see the virtual paths.
        major, minor = version
        archives = list(library_dir.glob(f"lib{name}{major}.{minor}.*.zip"))
        if len(archives) != 1:
            raise RuntimeError(f"Could not locate the {name} {major}.{minor} script library in {library_dir}.")
        with zipfile.ZipFile(archives[0]) as archive:
            archive.extractall(staging)
        extracted = staging / f"{name}_library"
        if not (extracted / startup_script).is_file():
            raise RuntimeError(f"{archives[0]} does not contain {startup_script}.")
        arguments.extend(["--add-data", f"{extracted};_{name}_data"])
    return arguments


def verify_setup_tk_data(installer: Path) -> None:
    from PyInstaller.archive.readers import CArchiveReader

    archive = CArchiveReader(str(installer))
    entries = {entry.replace("\\", "/") for entry in archive.toc}
    missing = {"_tcl_data/init.tcl", "_tk_data/tk.tcl"} - entries
    if missing:
        raise RuntimeError(f"Setup wizard is missing Tcl/Tk data: {', '.join(sorted(missing))}. Rebuild setup.")


def run_setup_pyinstaller(setup_name: str, setup_zip: Path, wizard: Path) -> None:
    dist_dir = wizard.parent / "setup_dist"
    assets = ROOT / "installer_assets"
    media = assets / "setup_media"
    icon = assets / "gitterburg_icon.ico"
    data_files = [
        icon, media / "kadim_bir_nizam.mp3",
        *(media / f"setup_slide_{index:02}.bmp" for index in range(1, 5)),
        assets / "gitterburg_auto_update.ps1", ROOT / "LICENSE.md", setup_zip.resolve(),
    ]
    command = [
        sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--onefile", "--windowed",
        "--distpath", str(dist_dir), "--workpath", str(wizard.parent / "setup_build"),
        "--specpath", str(wizard.parent), "--uac-admin", "--paths", str(ROOT),
        "--name", setup_name, "--icon", str(icon),
    ]
    for path in data_files:
        command.extend(["--add-data", f"{path};."])
    command.extend(setup_tk_data_arguments(wizard.parent))
    command.append(str(wizard))
    run_pyinstaller(command, SETUP_PACKAGE_PROGRESS_START, SETUP_PACKAGE_PROGRESS_END)
    verify_setup_tk_data(dist_dir / f"{setup_name}.exe")


def installer_sha256(installer: Path) -> str:
    """Hash the installer without retaining its contents in memory."""
    with installer.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def write_installer_update_manifest(installer: Path) -> None:
    """Record silent setup support for this exact newly built binary."""
    metadata = {"silentUpdate": 1, "sequence": read_build_sequence(), "sha256": installer_sha256(installer)}
    installer.with_suffix(".update.json").write_text(json.dumps(metadata), encoding="utf-8")


def installer_supports_silent_update(installer: Path, sequence: int, sha256: str | None = None) -> bool:
    """Never advertise silent installation for a legacy or replaced installer."""
    try:
        metadata = json.loads(installer.with_suffix(".update.json").read_text(encoding="utf-8"))
        return (metadata.get("silentUpdate") == 1 and metadata.get("sequence") == sequence
                and metadata.get("sha256") == (sha256 or installer_sha256(installer)))
    except (OSError, ValueError, AttributeError):
        return False


def publish_dir() -> Path:
    config = load_publish_config()
    return Path(config.get("publish_dir") or MYDRIVE_DEFAULT_DIR)


def copy_installer_to_publish_dir(installer: Path) -> Path:
    target_dir = publish_dir()
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / installer.name
    with NamedTemporaryFile(dir=target_dir, prefix=".setup-", suffix=".tmp", delete=False) as stream:
        staged = Path(stream.name)
    try:
        shutil.copyfile(installer, staged)
        staged.replace(target)
    finally:
        staged.unlink(missing_ok=True)
    return target


def github_repo() -> str:
    config = load_publish_config()
    owner = str(config.get("github_owner") or "aserdargl")
    repo = str(config.get("github_repo") or "Gitterburg-Releases")
    return f"{owner}/{repo}"


def release_source_branch() -> str:
    """Return the only branch authorized to publish releases."""
    return str(load_publish_config().get("release_source_branch") or "main")


def current_git_branch() -> str:
    """Return the checked-out Git branch name."""
    result = subprocess.run(
        ["git", "branch", "--show-current"], cwd=ROOT,
        capture_output=True, text=True, check=True,
    )
    return result.stdout.strip()


def ensure_release_source_branch() -> None:
    """Block GitHub publishing outside the configured release branch."""
    current = current_git_branch()
    required = release_source_branch()
    if current != required:
        raise RuntimeError(f"GitHub releases must be published from branch '{required}', not '{current or 'detached HEAD'}'.")


def find_github_cli() -> str | None:
    gh = shutil.which("gh")
    if gh:
        return gh
    for candidate in GITHUB_CLI_CANDIDATES:
        if candidate.exists():
            return str(candidate)
    return None


def gh_command_succeeds(gh: str, args: list[str]) -> bool:
    result = subprocess.run([gh, *args], cwd=ROOT, capture_output=True, text=True)
    return result.returncode == 0


def ensure_github_cli_ready(gh: str) -> None:
    if not gh_command_succeeds(gh, list(GITHUB_AUTH_CHECK_ARGS)):
        raise RuntimeError("GitHub CLI is not authenticated. Run: gh auth login")


def github_release_exists(gh: str, repo: str, version: str) -> bool:
    return gh_command_succeeds(gh, ["release", "view", version, "--repo", repo])


def require_current_release_sequence(gh: str, repo: str, sequence: int) -> None:
    """Prevent a publisher with an older local build from replacing the update feed."""
    result = subprocess.run(
        [gh, "release", "view", "--repo", repo, "--json", "body"],
        cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
    )
    if result.returncode and GITHUB_RELEASE_NOT_FOUND_TEXT in result.stderr.lower():
        return
    result.check_returncode()
    body = json.loads(result.stdout).get("body") or ""
    published = re.search(r"updateSequence\s*:\s*(\d+)", body, re.IGNORECASE)
    if published and sequence < int(published.group(1)):
        raise ValueError(f"Build sequence {sequence} is older than published sequence {published.group(1)}.")


def release_notes(version: str, sequence: int, silent_update: bool = False, installer_hash: str = "") -> str:
    """Build release notes containing updater metadata."""
    notes = f"updateSequence: {sequence}\nreleaseLabel: {json.dumps(version, ensure_ascii=False)}"
    if installer_hash:
        notes += f"\ninstallerSha256: {installer_hash}"
    if silent_update:
        notes += "\nsilentUpdate: 1"
    return notes + f"\n\n{APP_NAME} {version} setup release."


def publish_github_release(installer: Path, version: str, sequence: int, delete_old: bool,
                           repo_override: str = "", user_notes: str = "") -> None:
    """Publish installer and sequence metadata to GitHub releases."""
    gh = find_github_cli()
    if not gh:
        raise RuntimeError("GitHub CLI was not found. Install gh and run: gh auth login")
    repo = repo_override or github_repo()
    tag = release_tag(sequence)
    ensure_github_cli_ready(gh)
    require_current_release_sequence(gh, repo, sequence)
    digest = installer_sha256(installer)
    silent_update = installer_supports_silent_update(installer, sequence, digest)
    if silent_update:
        verify_setup_tk_data(installer)
    notes = release_notes(version, sequence, silent_update, digest)
    if user_notes:
        if re.search(r"^\s*(?:updateSequence|releaseLabel|installerSha256|silentUpdate)\s*:", user_notes,
                     re.IGNORECASE | re.MULTILINE):
            raise ValueError("Release notes contain a reserved updater metadata field.")
        notes += "\n\n" + user_notes
    release_options = ["--repo", repo, "--title", f"{APP_NAME} {version}", "--notes", notes]
    with TemporaryDirectory(prefix="gitterburg-release-") as directory:
        asset = Path(directory) / RELEASE_SETUP_ASSET_NAME
        try:
            asset.hardlink_to(installer.resolve())
        except OSError:
            shutil.copyfile(installer, asset)
        if github_release_exists(gh, repo, tag):
            run([gh, "release", "upload", tag, str(asset), "--repo", repo, "--clobber"])
        else:
            run([gh, "release", "create", tag, str(asset), *release_options, "--draft"])
        require_current_release_sequence(gh, repo, sequence)
        run([gh, "release", "edit", tag, *release_options, "--draft=false", "--latest"])
    if delete_old:
        cleanup_old_releases(gh, repo, tag)


def cleanup_old_releases(gh: str, repo: str, current: str) -> None:
    for tag in github_release_tags(gh, repo):
        if tag != current:
            delete_github_release(gh, repo, tag)


def github_release_tags(gh: str, repo: str) -> list[str]:
    result = subprocess.run(
        [gh, "release", "list", "--repo", repo, "--limit", GITHUB_RELEASE_LIST_LIMIT, "--json", "tagName"],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        return []
    releases = json.loads(result.stdout or "[]")
    return [str(release.get("tagName") or "") for release in releases if release.get("tagName")]


def delete_github_release(gh: str, repo: str, tag: str) -> None:
    result = subprocess.run(
        [gh, "release", "delete", tag, "--repo", repo, "--yes", "--cleanup-tag"],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    output = f"{result.stdout}\n{result.stderr}".lower()
    if result.returncode != 0 and GITHUB_RELEASE_NOT_FOUND_TEXT not in output:
        result.check_returncode()


def ensure_build_dependencies() -> None:
    """Install packaging tools from the shared build extra for this interpreter."""
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    subprocess.run([sys.executable, "-m", "pip", "install", *project["optional-dependencies"]["build"]], check=True)


def run_build_steps(version: str, sequence: int, publish_github: bool, delete_old_releases: bool,
                    repo_override: str = "", user_notes: str = "", *, decision: Path | None = None) -> None:
    with TemporaryDirectory(prefix="gitterburg-setup-") as directory:
        workspace = Path(directory)
        if decision is not None and decision.exists():
            raise BuildStopped
        # Both entry points commit release metadata when the Drive copy succeeds.
        originals = {}
        for path in (VERSION_FILE, APP_VERSION_FILE, BUILD_SEQUENCE_FILE, ROOT / "pyproject.toml"):
            try:
                originals[path] = path.read_bytes()
            except FileNotFoundError:
                originals[path] = None
        try:
            write_version(version, sequence)
            write_build_sequence(sequence)
            if decision is None:
                installer = package_setup(version, workspace)
            else:
                run_build_tree([__file__, "--version", version, "--setupmaker-decision", str(decision),
                                "--setupmaker-stage", str(workspace), "--setupmaker-job"], decision)
                installer = workspace / "setup_dist" / f"{setup_name_for_version(version)}.exe"
                try:
                    decision.touch(exist_ok=False)
                except FileExistsError:
                    raise BuildStopped from None
                print("DELIVERY|Kurulum dosyası Drive klasörüne aktarılıyor...", flush=True)
            progress(86, "Copying setup to publish folder...")
            target = copy_installer_to_publish_dir(installer)
        except (Exception, KeyboardInterrupt):
            for path, contents in originals.items():
                if contents is None:
                    path.unlink(missing_ok=True)
                else:
                    path.write_bytes(contents)
            raise
        print(f"Installer ready: {target}", flush=True)
        maybe_publish_github(installer, version, sequence, publish_github, delete_old_releases, repo_override, user_notes)
    progress(100, "Setup build completed.")


def package_setup(version: str, workspace: Path) -> Path:
    detail("Bu asama buyuk kutuphaneler nedeniyle uzun surebilir; islem devam ettikce ayrintilar burada yenilenir.")
    detail("Preparing the OrcaSlicer runtime and printer profiles...")
    orca_archive = cache_orca_runtime()
    detail("Preparing the PrusaSlicer and UVtools runtimes for SLA printing...")
    sla_archives = cache_sla_runtimes()
    build_app(workspace)
    progress(70, "Preparing Gitterburg setup payload...")
    app_directory = workspace / "dist_release" / APP_NAME
    stage_orca_runtime(orca_archive, app_directory)
    stage_sla_runtimes(sla_archives, app_directory)
    setup_zip = write_setup_zip(app_directory, workspace)
    progress(78, "Building classic setup wizard...")
    return build_setup_exe(version, setup_zip)


def maybe_publish_github(
    installer: Path,
    version: str,
    sequence: int,
    publish_github: bool,
    delete_old_releases: bool,
    repo_override: str = "",
    user_notes: str = "",
) -> None:
    if not publish_github:
        return
    write_installer_update_manifest(installer)
    progress(92, f"Uploading GitHub release ({installer_size_label(installer)}, this can take several minutes)...")
    publish_github_release(installer, version, sequence, delete_old_releases, repo_override, user_notes)
    progress(96, "GitHub release uploaded.")


def installer_size_label(installer: Path) -> str:
    try:
        return f"{installer.stat().st_size // 1_000_000} MB"
    except OSError:
        return "large file"


def build_without_lock(
    *,
    bump_minor_version: bool,
    bump_major_version: bool,
    manual_version: str | None,
    publish_github: bool,
    delete_old_releases: bool,
    repo_override: str = "",
    user_notes: str = "",
    decision: Path | None = None,
) -> None:
    if publish_github:
        ensure_release_source_branch()
    version = resolve_build_version(read_version(), bump_minor_version, bump_major_version, manual_version)
    run_build_steps(version, next_build_sequence(), publish_github, delete_old_releases, repo_override, user_notes,
                    decision=decision)


def build(
    *,
    bump_minor_version: bool,
    bump_major_version: bool,
    manual_version: str | None,
    publish_github: bool,
    delete_old_releases: bool,
    repo_override: str = "",
    user_notes: str = "",
    decision: Path | None = None,
) -> None:
    lock = acquire_build_lock()
    try:
        build_without_lock(
            bump_minor_version=bump_minor_version,
            bump_major_version=bump_major_version,
            manual_version=manual_version,
            publish_github=publish_github,
            delete_old_releases=delete_old_releases,
            repo_override=repo_override,
            user_notes=user_notes,
            decision=decision,
        )
    finally:
        release_build_lock(lock)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Build the Gitterburg setup installer.")
    parser.add_argument("--bump-minor", action="store_true")
    parser.add_argument("--bump-major", action="store_true")
    parser.add_argument("--version", default=None)
    parser.add_argument("--publish-github", "--publish", action="store_true")
    parser.add_argument("--delete-old-releases", "--delete-old-github-releases", action="store_true")
    parser.add_argument("--github-repo", default="")
    parser.add_argument("--release-notes-file", type=Path)
    parser.add_argument("--setupmaker-decision", type=Path, help=argparse.SUPPRESS)
    parser.add_argument("--setupmaker-stage", type=Path, help=argparse.SUPPRESS)
    parser.add_argument("--setupmaker-job", help=argparse.SUPPRESS)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if args.setupmaker_job:
        join_build_job(args.setupmaker_job)
        if not args.setupmaker_decision.exists():
            package_setup(args.version, args.setupmaker_stage)
        return 0
    try:
        build(
            bump_minor_version=args.bump_minor,
            bump_major_version=args.bump_major,
            manual_version=args.version,
            publish_github=args.publish_github,
            delete_old_releases=args.delete_old_releases,
            repo_override=args.github_repo,
            user_notes=args.release_notes_file.read_text(encoding="utf-8") if args.release_notes_file else "",
            decision=args.setupmaker_decision,
        )
    except BuildStopped:
        print("STOPPED|Derleme durduruldu.", flush=True)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
