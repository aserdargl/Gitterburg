"""Discover installed OrcaSlicer presets and slice a staged STL."""

from __future__ import annotations

import json
import os
import shutil
import struct
import subprocess
import sys
from collections.abc import Callable
from copy import copy
from dataclasses import dataclass
from pathlib import Path
from xml.etree import ElementTree
from zipfile import ZipFile

from services.fdm_plate import FdmPlacement, OrcaBed, stage_fdm_plate
from services.orca_profile_cache import read_orca_profile_cache
from services.task_cancellation import raise_if_task_cancelled
from services.work_directory import publish_work_file, temporary_work_directory

_FILAMENT_LIBRARY = "OrcaFilamentLibrary"
_KINDS = ("machine", "process", "filament")


@dataclass(frozen=True)
class OrcaPreset:
    name: str
    kind: str
    bundle: Path
    values: dict


@dataclass(frozen=True)
class OrcaPrinter:
    brand: str
    model: str
    model_id: str
    nozzles: tuple[float, ...]
    machine: OrcaPreset
    process: OrcaPreset
    filaments: tuple[OrcaPreset, ...]
    bed: OrcaBed | None = None

    @property
    def extension(self) -> str:
        return ".gcode.3mf" if self.machine.bundle.stem == "BBL" else ".gcode"


def find_orca_executable(configured: str = "") -> Path | None:
    """Prefer the bundled slicer, then look in saved and standard locations."""
    names = ("orca-slicer.exe", "OrcaSlicer.exe") if os.name == "nt" else ("orca-slicer", "OrcaSlicer")
    candidates = []
    if getattr(sys, "frozen", False):
        candidates.extend(Path(sys.executable).parent / "OrcaSlicer" / name for name in names)
    if configured:
        candidates.append(Path(configured).expanduser())
    for name in names:
        found = shutil.which(name)
        if found:
            candidates.append(Path(found))
        if os.name == "nt":
            candidates.extend(
                Path(os.environ[key]) / "OrcaSlicer" / name
                for key in ("ProgramFiles", "ProgramW6432", "ProgramFiles(x86)") if os.environ.get(key)
            )
            if os.environ.get("LOCALAPPDATA"):
                candidates.append(Path(os.environ["LOCALAPPDATA"]) / "Programs" / "OrcaSlicer" / name)
        elif sys.platform == "darwin":
            candidates.append(Path("/Applications/OrcaSlicer.app/Contents/MacOS") / name)
    return next((path.absolute() for path in candidates if path.is_file()), None)


def load_orca_printers(executable: Path, cancel_check=None) -> tuple[OrcaPrinter, ...]:
    """List printers with a process and at least one usable filament preset."""
    roots = (executable.parent / "resources/profiles", executable.parent.parent / "Resources/profiles",
             executable.parent.parent / "share/OrcaSlicer/profiles")
    root = next((path for path in roots if path.is_dir()), None)
    if root is None:
        raise ValueError("OrcaSlicer profiles were not found beside this executable.")

    bundles = _profile_bundles(root)
    library_path = bundles.get(_FILAMENT_LIBRARY)
    library = _read_bundle(library_path)[2]["filament"] if library_path else {}
    printers = []
    unreadable = []
    for vendor, bundle in bundles.items():
        raise_if_task_cancelled(cancel_check)
        if vendor == _FILAMENT_LIBRARY:
            continue
        try:
            brand, models, groups = _read_bundle(bundle)
            printers.extend(_bundle_printers(brand, models, groups, library))
        except (OSError, ValueError, KeyError, TypeError, IndexError, struct.error):
            unreadable.append(bundle.name)
    if not printers:
        detail = f" Unreadable bundles: {', '.join(unreadable[:3])}." if unreadable else ""
        raise ValueError(f"No compatible FDM printer presets were found.{detail}")
    return tuple(sorted(printers, key=lambda p: (p.brand.casefold(), p.model.casefold(), p.nozzles, p.machine.name)))


def _profile_bundles(root: Path) -> dict[str, Path]:
    bundles = {path.stem: path for path in root.glob("*.opc")}
    bundles.update({path.stem: path for path in root.glob("*.json") if (root / path.stem).is_dir()
                    and path.stem not in bundles})
    return bundles


def _read_bundle(path: Path) -> tuple[str, dict, dict[str, dict[str, OrcaPreset]]]:
    if path.suffix == ".opc":
        brand, models, groups = read_orca_profile_cache(path)
    else:
        manifest = _read_json(path)
        brand = manifest.get("name", path.stem)
        brand_dir = path.with_suffix("")
        models = {}
        for entry in manifest.get("machine_model_list", []):
            model = _read_json(brand_dir / entry["sub_path"])
            if model.get("technology", "FFF") == "FFF":
                models[entry["name"]] = (model.get("name", entry["name"]), model.get("model_id", ""))
        groups = {kind: [_read_json(brand_dir / entry["sub_path"])
                         for entry in manifest.get(f"{kind}_list", [])] for kind in _KINDS}
    if path.stem == "BBL":
        brand = "Bambu Lab"
    return brand, models, {kind: {data["name"]: OrcaPreset(data["name"], kind, path, data)
                                   for data in presets} for kind, presets in groups.items()}


def _read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def _preset_values(preset: OrcaPreset, presets: dict[str, OrcaPreset], seen=frozenset()) -> dict:
    """Resolve the selected preset's parent and includes in Orca's merge order."""
    if preset.name in seen:
        raise ValueError(f"Cyclic OrcaSlicer preset inheritance: {preset.name}.")
    seen = seen | {preset.name}
    values = preset.values
    parent = values.get("inherits")
    resolved = _preset_values(presets[parent], presets, seen) if parent else {}
    includes = values.get("include", [])
    for name in includes.split(";") if isinstance(includes, str) else includes:
        resolved.update(_preset_values(presets[name], presets, seen))
    for key, value in values.items():
        if key != "filament_id" or value:
            resolved[key] = value
    return resolved


def _selectable(preset: OrcaPreset) -> bool:
    return preset.values.get("instantiation") in (True, "true", "1")


def _bundle_printers(brand: str, models: dict, groups: dict, library: dict) -> list[OrcaPrinter]:
    machines = groups["machine"]
    processes = groups["process"]
    filaments = library | groups["filament"]
    candidates = []
    for machine in machines.values():
        if not _selectable(machine):
            continue
        try:
            values = _preset_values(machine, machines)
            model, model_id = models.get(values.get("printer_model"), ("", ""))
            nozzles = tuple(float(size) for size in values.get("nozzle_diameter", []))
            if not model or not nozzles or any(not 0 < size < 10 for size in nozzles):
                continue
            process = processes.get(values.get("default_print_profile"))
            if process is None or not _selectable(process):
                process = next((p for p in processes.values() if _selectable(p)
                                and machine.name in p.values.get("compatible_printers", [])), None)
            if process is None:
                continue
            materials = _matching_filaments(machine, values, groups["filament"], filaments)
            if materials:
                bed = OrcaBed.from_settings(values)
                candidates.append(OrcaPrinter(brand, model, model_id, nozzles, machine, process, materials, bed))
        except (KeyError, TypeError, ValueError):
            continue  # A single incomplete preset need not hide the entire vendor.
    return candidates


def _matching_filaments(machine, settings, vendor_filaments, all_filaments) -> tuple[OrcaPreset, ...]:
    defaults = settings.get("default_filament_profile", [])
    materials = {name: all_filaments[name] for name in defaults
                 if name in all_filaments and _selectable(all_filaments[name])}
    for name, preset in sorted(vendor_filaments.items()):
        if _selectable(preset) and machine.name in preset.values.get("compatible_printers", []):
            materials.setdefault(name, preset)
    generic_pla = all_filaments.get("Generic PLA @System")
    if generic_pla is not None:
        materials.setdefault(generic_pla.name, generic_pla)
    return tuple(materials.values())


def slice_with_orca(
    executable: Path, printer: OrcaPrinter, filament: OrcaPreset, destination: Path,
    export_stl: Callable[[Path, Callable[[], bool] | None], None] | None, cancel_check=None, progress=None,
    *, placements: tuple[FdmPlacement, ...] = (), enable_support: bool | None = None,
) -> Path:
    """Export and slice in isolation, then replace the destination after validation."""
    if filament not in printer.filaments or not destination.name.lower().endswith(printer.extension):
        raise ValueError("The selected filament or output format does not match this printer.")
    if not placements and export_stl is None:
        raise ValueError("Add a model or a positioned build plate before slicing.")
    report = progress if progress is not None else lambda _message: None
    with temporary_work_directory(prefix="gitterburg-orca-") as temp:
        work = Path(temp)
        data_dir = work / "data"
        presets = _stage_presets(data_dir, (printer.machine, printer.process, filament))
        if enable_support is not None:
            process = presets[1]
            values = json.loads(process.read_text(encoding="utf-8"))
            values["enable_support"] = "1" if enable_support else "0"
            process.write_text(json.dumps(values, ensure_ascii=False), encoding="utf-8")
        if placements:
            report("Preparing build plate for OrcaSlicer...")
            model = work / "plate.3mf"
            triangle_count = stage_fdm_plate(model, placements, cancel_check)
        else:
            model = work / "model.stl"
            report("Preparing STL for OrcaSlicer...")
            export_stl(model, cancel_check)
            with model.open("rb") as stream:
                stream.seek(80)  # Binary STL triangle count
                triangle_count = struct.unpack("<I", stream.read(4))[0]
        raise_if_task_cancelled(cancel_check)
        package = work / "print.gcode.3mf"
        command = [str(executable), "--datadir", str(data_dir), "--outputdir", str(work),
                   "--load-settings", ";".join(map(str, presets[:2])), "--load-filaments", str(presets[2]),
                   "--arrange", "0" if placements else "1", "--orient", "0", "--slice", "0",
                   "--mtcpp", str(max(1_000_000, triangle_count)),
                   "--export-3mf", package.name, str(model)]
        report("Slicing with OrcaSlicer...")
        _run_orca(command, work, cancel_check)
        source = _slice_output(work, package, printer)
        raise_if_task_cancelled(cancel_check)
        publish_work_file(source, destination)
    return destination


def _stage_presets(data_dir: Path, presets: tuple[OrcaPreset, ...]) -> list[Path]:
    """Use Orca's inheritance resolver for installed caches and flatten legacy JSON."""
    folders = {preset.bundle.parent for preset in presets}
    libraries = {bundle for folder in folders
                 if (bundle := _profile_bundles(folder).get(_FILAMENT_LIBRARY))}
    bundles = {preset.bundle for preset in presets} | libraries
    system = data_dir / "system"
    system.mkdir(parents=True)
    for bundle in bundles:
        if bundle.suffix == ".opc":
            shutil.copyfile(bundle, system / bundle.name)
    paths = []
    for preset in presets:
        available = {}
        if preset.kind == "filament":
            for library in libraries:
                available.update(_read_bundle(library)[2]["filament"])
        if preset.kind == "filament" or preset.bundle.suffix != ".opc":
            available.update(_read_bundle(preset.bundle)[2][preset.kind])
        if preset.bundle.suffix == ".opc":
            name = f"{preset.name} - Gitterburg"
            values = {"name": name, "type": preset.kind, "from": "User", "inherits": preset.name,
                      "version": "02.05.00.00", "instantiation": "true"}
            if preset.kind == "filament":
                values["filament_id"] = _preset_values(preset, available).get("filament_id", "")
            folder = data_dir / "user/default" / preset.kind
        else:
            values = _preset_values(preset, available)
            values.update({"from": "system", "type": preset.kind, "inherits": ""})
            values.pop("include", None)
            name = preset.kind
            folder = data_dir
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"{name}.json"
        path.write_text(json.dumps(values, ensure_ascii=False), encoding="utf-8")
        paths.append(path)
    return paths


def _run_orca(command: list[str], work: Path, cancel_check) -> None:
    log_path = work / "orca.log"
    command = [*command[:-1], "--debug", "2", "--logfile", str(log_path), command[-1]]
    with (work / "console.log").open("w+b") as console:
        flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        with subprocess.Popen(command, cwd=work, stdout=console, stderr=subprocess.STDOUT,
                              creationflags=flags) as process:
            try:
                while True:
                    raise_if_task_cancelled(cancel_check)
                    try:
                        code = process.wait(timeout=0.2)
                        break
                    except subprocess.TimeoutExpired:
                        continue
            finally:
                if process.poll() is None:
                    process.kill()
                    process.wait()
        raise_if_task_cancelled(cancel_check)
        if code:
            status_path = work / "result.json"
            try:
                reason = _read_json(status_path).get("error_string", "")
            except (OSError, ValueError):
                reason = ""
            if not reason:
                if log_path.is_file():
                    with log_path.open("rb") as log:
                        reason = _log_tail(log)
                reason = reason or _log_tail(console)
            raise RuntimeError(f"OrcaSlicer exited with code {code}. {reason}".strip())


def _log_tail(log) -> str:
    log.seek(max(0, log.seek(0, os.SEEK_END) - 4096))
    lines = [line.strip() for line in log.read().decode(errors="replace").splitlines() if line.strip()]
    return " | ".join(lines[-3:])[-700:]


def _slice_output(work: Path, package: Path, printer: OrcaPrinter) -> Path:
    plates = sorted(work.glob("plate_*.gcode"))
    if len(plates) == 1 and plates[0].stat().st_size:
        if printer.extension == ".gcode":
            return plates[0]
        with ZipFile(package) as zipped:
            if any(info.filename.lower().endswith(".gcode") and info.file_size for info in zipped.infolist()):
                return _bambu_package(zipped, package, printer.model_id)
    raise RuntimeError("OrcaSlicer did not produce a single sliced build plate.")


def _bambu_package(zipped: ZipFile, package: Path, model_id: str) -> Path:
    """Supply the model ID when the Orca CLI omits it for a cache-only installation."""
    if not model_id:
        return package
    metadata = "Metadata/slice_info.config"
    root = ElementTree.fromstring(zipped.read(metadata))
    setting = root.find("./plate/metadata[@key='printer_model_id']")
    if setting is not None and setting.get("value"):
        return package
    if setting is None:
        plate = root.find("plate")
        if plate is None:
            raise ValueError("OrcaSlicer did not include a plate in the 3MF print file.")
        setting = ElementTree.SubElement(plate, "metadata", {"key": "printer_model_id"})
    setting.set("value", model_id)
    updated = package.with_name("bambu.gcode.3mf")
    with ZipFile(updated, "w") as output:
        for info in zipped.infolist():
            if info.filename == metadata:
                output.writestr(copy(info), ElementTree.tostring(root, encoding="UTF-8", xml_declaration=True))
            else:
                with zipped.open(info) as source, output.open(copy(info), "w", force_zip64=info.file_size >= 2**31 - 1) as target:
                    shutil.copyfileobj(source, target)
    return updated


