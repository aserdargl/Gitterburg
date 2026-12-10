"""Slice an exact STL with an exported PrusaSlicer SLA configuration."""

from __future__ import annotations

from collections.abc import Callable
from configparser import ConfigParser, Error as IniError
from dataclasses import dataclass, replace
import os
from pathlib import Path
import re
from shutil import copyfileobj, which
import subprocess
import sys
from typing import TYPE_CHECKING
from zipfile import BadZipFile, ZipFile

from services.phrozen_sla_presets import PHROZEN_SLA_PRESETS, ResinPrinterPreset
from services.task_cancellation import raise_if_task_cancelled
from services.work_directory import publish_work_file, temporary_work_directory

if TYPE_CHECKING:
    from services.sla_plate import SlaPlacement


# Machine geometry and UVtools conversion settings from the corresponding
# UVtools PrusaSlicer presets: https://github.com/sn4k3/UVtools/tree/master/PrusaSlicer/printer
_UVTOOLS_PRINTERS = {
    **PHROZEN_SLA_PRESETS,
    "Anycubic Photon Mono M7": ResinPrinterPreset(
        "223.642", "126.976", 13312, 5120, 230, "PM7",
        ("WaitTimeBeforeCure_2.5", "BottomLiftHeight_8", "LiftHeight_8",
         "BottomLiftSpeed_120", "LiftSpeed_120", "RetractSpeed_120"),
        gamma="0",
    ),
}
_SLA_BUNDLE_MARKER = re.compile(r"^\s*printer_technology\s*=\s*SLA\s*$", re.IGNORECASE | re.MULTILINE)


@dataclass(frozen=True)
class SlaProfile:
    config: str
    printer: str
    extension: str
    bed_shape: str = ""
    max_print_height: str = ""
    archive_extension: str = ""
    conversion_version: int = 0
    conversion_encoder: str = "auto"
    png_zip: bool = False

    @property
    def requires_uvtools(self) -> bool:
        return bool(self.archive_extension) and not self.png_zip


def find_prusa_executable(configured: str = "") -> Path | None:
    """Prefer the Windows console executable to the GUI launcher."""
    name = "prusa-slicer-console.exe" if os.name == "nt" else "prusa-slicer"
    if bundled := _bundled_slicer("PrusaSlicer", name):
        return bundled
    if configured:
        chosen = Path(configured).expanduser()
        if os.name == "nt" and chosen.name.lower() == "prusa-slicer.exe":
            chosen = chosen.with_name("prusa-slicer-console.exe")
        if chosen.is_file():
            return chosen.resolve()
    on_path = which(name)
    if on_path:
        return Path(on_path).resolve()
    if os.name == "nt":
        for key in ("ProgramW6432", "ProgramFiles", "ProgramFiles(x86)"):
            root = os.environ.get(key)
            if root:
                installed = Path(root) / "Prusa3D" / "PrusaSlicer" / name
                if installed.is_file():
                    return installed.resolve()
    return None


def find_uvtools_executable(configured: str = "") -> Path | None:
    name = "UVtoolsCmd.exe" if os.name == "nt" else "UVtoolsCmd"
    if bundled := _bundled_slicer("UVtools", name):
        return bundled
    candidates = [Path(configured).expanduser()] if configured else []
    if found := which(name):
        candidates.append(Path(found))
    for key in ("ProgramFiles", "ProgramW6432", "LOCALAPPDATA"):
        if root := os.environ.get(key):
            candidates.extend(Path(root) / folder / name for folder in ("UVtools", "Programs/UVtools"))
    return next((path.resolve() for path in candidates if path.is_file()), None)


def _bundled_slicer(directory: str, name: str) -> Path | None:
    if getattr(sys, "frozen", False):
        path = Path(sys.executable).resolve().parent / directory / name
        if path.is_file():
            return path
    return None


def load_sla_profile(path: Path) -> SlaProfile:
    """Read one flat config containing the active printer, resin and print presets."""
    return _parse_sla_profile(path.read_text(encoding="utf-8-sig"))


def load_bundled_sla_profiles(executable: Path) -> dict[str, SlaProfile]:
    """Combine bundled printer presets with their default print and resin presets."""
    profiles = {}
    for root in (executable.parent / "resources", executable.parent.parent / "Resources"):
        for path in sorted((root / "profiles").glob("*.ini")):
            bundle = ConfigParser(interpolation=None, delimiters=("=",))
            try:
                contents = path.read_text(encoding="utf-8-sig")
                # Each bundle resolves inheritance locally. FDM-only bundles
                # cannot contribute any of the printer sections below.
                if not _SLA_BUNDLE_MARKER.search(contents):
                    continue
                bundle.read_string(contents, source=str(path))
            except (OSError, ValueError, IniError):
                continue
            for section in bundle.sections():
                if not section.startswith("printer:") or section.endswith("*"):
                    continue
                try:
                    printer = _bundle_options(bundle, section)
                    if printer.get("printer_technology", "").upper() != "SLA":
                        continue
                    material = printer["default_sla_material_profile"]
                    if not bundle.has_section(f"sla_material:{material}"):
                        model = bundle[f'printer_model:{printer["printer_model"]}']
                        material = model["default_materials"].split(";")[0].strip()
                    print_name = printer["default_sla_print_profile"]
                    model_name = printer["printer_model"]
                    print_section = f"sla_print:{print_name}"
                    # Bundled Photon presets reference the shared name before the model suffix.
                    if not bundle.has_section(print_section) and model_name.startswith("PHOTON "):
                        print_section += f' {model_name.removeprefix("PHOTON ")}'
                    printing = _bundle_options(bundle, print_section)
                    resin = _bundle_options(bundle, f"sla_material:{material}")
                    config = printing | resin | printer
                    name = section.removeprefix("printer:")
                    profiles[name] = _parse_sla_profile(
                        "".join(f"{key} = {value}\n" for key, value in config.items())
                    )
                except (KeyError, ValueError, RecursionError):
                    continue
    base = profiles.get("Original Prusa SL1")
    if base is not None:
        for name, machine in _UVTOOLS_PRINTERS.items():
            profiles.setdefault(name, _uvtools_printer_profile(base, name, machine))
    return profiles


def _uvtools_printer_profile(base: SlaProfile, name: str, machine: ResinPrinterPreset) -> SlaProfile:
    width, depth = machine.width, machine.depth
    ini = ConfigParser(interpolation=None, delimiters=("=",))
    ini.read_string(f"[config]\n{base.config}")
    notes = r"\n".join((
        f"FILEFORMAT_{machine.target}", "START_CUSTOM_VALUES", *machine.motion,
        "BottomLightPWM_255", "LightPWM_255", "END_CUSTOM_VALUES",
    ))
    options = dict(ini["config"]) | {
        "bed_shape": f"0x0,{width}x0,{width}x{depth},0x{depth}",
        "max_print_height": str(machine.height),
        "display_width": width,
        "display_height": depth,
        "display_pixels_x": str(machine.pixels_x),
        "display_pixels_y": str(machine.pixels_y),
        "display_orientation": "landscape",
        "display_mirror_x": str(int(machine.mirror_x)),
        "display_mirror_y": "0",
        "gamma_correction": machine.gamma,
        "printer_settings_id": name,
        "printer_notes": notes,
        "sla_archive_format": "SL1",
    }
    profile = _parse_sla_profile("".join(f"{key} = {value}\n" for key, value in options.items()))
    encoder = machine.encoder
    if machine.target == "ZIP" and encoder == "auto":
        encoder = "GenericZIPFile"
    return replace(
        profile, printer=name,
        conversion_version=machine.version, conversion_encoder=encoder,
        png_zip=machine.png_zip,
    )


def _bundle_options(bundle, section, parents=()):
    if section in parents:
        raise ValueError(f"Circular PrusaSlicer preset inheritance: {section}")
    kind = section.split(":", 1)[0]
    options = dict(bundle[section])
    inherited = {}
    for parent in options.pop("inherits", "").split(";"):
        if parent.strip():
            inherited.update(_bundle_options(bundle, f"{kind}:{parent.strip()}", (*parents, section)))
    return inherited | options


def _parse_sla_profile(config: str) -> SlaProfile:
    ini = ConfigParser(interpolation=None, delimiters=("=",))
    error = "Select a PrusaSlicer SLA .ini saved with File > Export > Export Config."
    try:
        ini.read_string(f"[config]\n{config}")
    except IniError as exc:
        raise ValueError(error) from exc
    profile = ini["config"]
    if ini.sections() != ["config"] or profile.get("printer_technology", "").upper() != "SLA":
        raise ValueError(error)
    printer = profile.get("printer_model", "")
    archive = profile.get("sla_archive_format", "").lower()
    if not archive and printer.upper() not in {"SL1", "SL1S"}:
        raise ValueError("The SLA profile does not specify its printer archive format.")
    if archive in {"", "sl1"}:
        archive = "sl1s" if printer.upper() == "SL1S" else "sl1"
    if not re.fullmatch(r"[a-z0-9_]+", archive):
        raise ValueError("The SLA profile specifies an invalid printer archive format.")
    notes = profile.get("printer_notes", "").replace(r"\n", "\n")
    target = re.search(r"(?m)^FILEFORMAT_([a-zA-Z0-9_]+(?:\.[a-zA-Z0-9_]+)*)\s*$", notes)
    archive_extension = f".{archive}"
    if target and archive_extension in {".sl1", ".sl1s"}:
        extension = "." + target[1].lower()
        if extension not in {".sl1", ".sl1s"}:
            return SlaProfile(config, printer, extension, profile.get("bed_shape", ""),
                              profile.get("max_print_height", ""), archive_extension)
    return SlaProfile(config, printer, archive_extension, profile.get("bed_shape", ""),
                      profile.get("max_print_height", ""))


def slice_with_prusa(
    executable: Path, profile: SlaProfile, destination: Path,
    export_stl: Callable[[Path, Callable[[], bool] | None], None], cancel_check=None, progress=None, *, uvtools: Path | None = None,
) -> Path:
    def stage(work, cancel):
        model = work / "model.stl"
        export_stl(model, cancel)
        return [model.name]

    return _slice(executable, profile, destination, stage, cancel_check, progress, uvtools)


def slice_plate_with_prusa(
    executable: Path, profile: SlaProfile, destination: Path, placements: tuple[SlaPlacement, ...],
    cancel_check=None, progress=None, *, uvtools: Path | None = None,
) -> Path:
    from services.sla_plate import stage_sla_plate

    def stage(work, cancel):
        return ["--merge", "--dont-arrange", *stage_sla_plate(work, placements, cancel)]

    return _slice(executable, profile, destination, stage, cancel_check, progress, uvtools)


def _slice(executable, profile, destination, stage, cancel_check, progress, uvtools) -> Path:
    """Keep input, Prusa data and output isolated until the slice succeeds."""
    if not destination.name.lower().endswith(profile.extension):
        raise ValueError(f"The selected printer requires a {profile.extension} output file.")
    if profile.requires_uvtools and uvtools is None:
        uvtools = find_uvtools_executable()
        if uvtools is None:
            raise RuntimeError("Install UVtools or locate UVtoolsCmd for this printer profile.")
    raise_if_task_cancelled(cancel_check)
    report = progress if progress is not None else lambda _message: None
    with temporary_work_directory(prefix="gitterburg-sla-") as directory:
        work = Path(directory)
        (work / "profile.ini").write_text(profile.config, encoding="utf-8")
        report("Preparing geometry for PrusaSlicer...")
        inputs = stage(work, cancel_check)
        raise_if_task_cancelled(cancel_check)
        # SL1-family printers use the archive stem as part of the layer filenames.
        output = work / "sliced" / destination.name
        if profile.archive_extension:
            output = output.with_name("conversion" + profile.archive_extension)
        output.parent.mkdir()
        command = [
            str(executable), "--datadir", str(work / "data"), "--load", "profile.ini",
            "--export-sla", "--output", str(output), *inputs,
        ]
        report("Slicing resin layers with PrusaSlicer...")
        _run_prusa(command, work, cancel_check)
        raise_if_task_cancelled(cancel_check)
        if not output.is_file() or not output.stat().st_size:
            raise RuntimeError("PrusaSlicer did not produce the selected printer archive.")
        if output.suffix.lower() in {".sl1", ".sl1s"}:
            try:
                with ZipFile(output) as archive:
                    has_layers = any(item.filename.lower().endswith(".png") and item.file_size
                                     for item in archive.infolist())
                    if "config.ini" not in archive.namelist() or not has_layers:
                        raise BadZipFile("Missing print configuration or layers")
            except BadZipFile as exc:
                raise RuntimeError("PrusaSlicer produced an incomplete SLA archive.") from exc
        raise_if_task_cancelled(cancel_check)
        if profile.png_zip:
            report("Packaging PNG layers for NanoDLP...")
            converted = output.with_suffix(profile.extension)
            _package_nanodlp_layers(output, converted, cancel_check)
            output = converted
        elif profile.archive_extension:
            report("Converting resin archive with UVtools...")
            converted = output.with_suffix(profile.extension)
            command = [str(uvtools), "convert", str(output), profile.conversion_encoder, str(converted)]
            if profile.conversion_version:
                command.extend(("--version", str(profile.conversion_version)))
            _run_slicer(command,
                        work, cancel_check, "UVtools")
            output = converted
            if not output.is_file() or not output.stat().st_size:
                raise RuntimeError(f"UVtools did not produce the required {profile.extension} archive.")
        raise_if_task_cancelled(cancel_check)
        publish_work_file(output, destination)
    return destination


def _package_nanodlp_layers(source: Path, destination: Path, cancel_check) -> None:
    """Write the numbered PNG layers accepted by NanoDLP's ZIP importer."""
    layer_pattern = re.compile(rf"{re.escape(source.stem)}(\d+)\.png", re.IGNORECASE)
    with ZipFile(source) as archive:
        layers = [
            (int(match[1]), item)
            for item in archive.infolist()
            if (match := layer_pattern.fullmatch(item.filename))
        ]
        layers.sort(key=lambda layer: layer[0])
        numbers = [index for index, _ in layers]
        if not numbers or numbers != list(range(numbers[0], numbers[0] + len(numbers))):
            raise RuntimeError("PrusaSlicer did not produce a complete set of PNG layers for NanoDLP.")
        with ZipFile(destination, "w") as plate:
            for index, (_, layer) in enumerate(layers, 1):
                raise_if_task_cancelled(cancel_check)
                with archive.open(layer) as image, plate.open(f"{index}.png", "w") as target:
                    copyfileobj(image, target)


def _run_prusa(command: list[str], work: Path, cancel_check) -> None:
    _run_slicer(command, work, cancel_check, "PrusaSlicer")


def _run_slicer(command, work, cancel_check, name):
    with (work / f"{name}.log").open("w+b") as log, subprocess.Popen(
        command, cwd=work, stdout=log, stderr=subprocess.STDOUT,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    ) as process:
        try:
            while True:
                raise_if_task_cancelled(cancel_check)
                try:
                    exit_code = process.wait(timeout=0.2)
                    break
                except subprocess.TimeoutExpired:
                    continue
        finally:
            if process.poll() is None:
                process.kill()
                process.wait()
        raise_if_task_cancelled(cancel_check)
        if exit_code:
            log.seek(max(0, log.seek(0, os.SEEK_END) - 4096))
            lines = log.read().decode("utf-8", errors="replace").strip().splitlines()
            detail = "\n".join(lines[-4:])[-1000:]
            raise RuntimeError(f"{name} exited with code {exit_code}.\n{detail}".strip())
