from __future__ import annotations

import json
import struct
from xml.etree import ElementTree
from zipfile import ZipFile

import pytest

from services import orca_slicer
from services.task_cancellation import TaskCancelledError
from source_behavior_fixtures import behavior_window, select_mode  # noqa: F401


def _write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")


@pytest.fixture
def orca_installation(tmp_path):
    executable = tmp_path / "orca-slicer.exe"
    executable.touch()
    root = executable.parent / "resources/profiles"
    for vendor in ("BBL", "Creality"):
        model = f"{vendor} Test Printer"
        printer = f"{model} 0.4 nozzle"
        process = f"0.20mm Standard @{model}"
        filament = f"Test PLA @{model}"
        profiles = {
            "machine_model": [(model, {"model_id": f"{vendor}-ID"})],
            "machine": [("base", {"nozzle_diameter": ["0.4"], "printable_height": "200"}),
                        (printer, {"inherits": "base", "printer_model": model, "instantiation": "true",
                                   "default_print_profile": process, "default_filament_profile": [filament]})],
            "process": [(process, {"instantiation": "true", "layer_height": "0.2"})],
            "filament": [(filament, {"instantiation": "true", "filament_id": "PLA-01"})],
        }
        manifest = {"name": vendor}
        for kind, entries in profiles.items():
            manifest[f"{kind}_list"] = []
            for index, (name, values) in enumerate(entries):
                relative = f"{kind}/{index}.json"
                _write_json(root / vendor / relative, {"name": name, **values})
                manifest[f"{kind}_list"].append({"name": name, "sub_path": relative})
        _write_json(root / f"{vendor}.json", manifest)
    return executable


def test_fdm_printer_selection_is_restored(window, orca_installation, tmp_path, monkeypatch):
    from services.serial_settings_writer import settings_writer

    select_mode(window, "fdm", "FDM")
    controls = window.orca_slicer_controls
    monkeypatch.setattr(controls, "settings_path", tmp_path / "orca-selection.json")
    monkeypatch.setattr(controls, "selection", {})
    printers = orca_slicer.load_orca_printers(orca_installation)
    controls._set_printers(printers)
    preferred = next(printer for printer in printers if printer.brand == "Creality")
    controls.brand.setCurrentIndex(controls.brand.findData(preferred.brand))
    assert controls._printer() is preferred
    assert settings_writer.flush(timeout=2)
    controls.selection = {}
    controls._set_printers(())
    controls.selection = controls._load_selection()
    controls._set_printers(printers)
    assert controls._printer() is preferred


@pytest.mark.parametrize("enable_support", [None, False, True])
def test_slice_uses_matching_profiles_and_publishes_a_bambu_plate(
    orca_installation, tmp_path, monkeypatch, enable_support,
):
    executable = orca_installation
    printers = orca_slicer.load_orca_printers(executable)
    assert [(printer.brand, printer.nozzles, printer.extension) for printer in printers] == [
        ("Bambu Lab", (0.4,), ".gcode.3mf"),
        ("Creality", (0.4,), ".gcode"),
    ]
    printer = printers[0]
    destination = tmp_path / "sliced.gcode.3mf"
    monkeypatch.setenv("GITTERBURG_WORK_DIR", str(tmp_path))

    def run(command, work, _cancel):
        settings = command[command.index("--load-settings") + 1].split(";")
        machine, process = [json.loads((work / path).read_text(encoding="utf-8")) for path in settings]
        assert machine["name"] == printer.machine.name
        assert machine["nozzle_diameter"] == ["0.4"] and machine["printable_height"] == "200"
        assert process["layer_height"] == "0.2"
        if enable_support is not None:
            assert process["enable_support"] == str(int(enable_support))
        (work / "plate_1.gcode").write_bytes(b"G1 X0")
        with ZipFile(work / "print.gcode.3mf", "w") as package:
            package.writestr("Metadata/plate_1.gcode", b"G1 X0")
            package.writestr("Metadata/slice_info.config", "<config><plate /></config>")

    monkeypatch.setattr(orca_slicer, "_run_orca", run)
    orca_slicer.slice_with_orca(
        executable, printer, printer.filaments[0], destination, _export_fixture_stl, enable_support=enable_support,
    )
    with ZipFile(destination) as result:
        assert result.read("Metadata/plate_1.gcode") == b"G1 X0"
        metadata = ElementTree.fromstring(result.read("Metadata/slice_info.config"))
        assert metadata.find("./plate/metadata[@key='printer_model_id']").get("value") == "BBL-ID"


def test_cancelled_slice_preserves_previous_file(orca_installation, tmp_path, monkeypatch):
    executable = orca_installation
    printer = next(p for p in orca_slicer.load_orca_printers(executable) if p.brand == "Creality")
    destination = tmp_path / "sliced.gcode"
    destination.write_bytes(b"G1 X5")
    monkeypatch.setenv("GITTERBURG_WORK_DIR", str(tmp_path))
    cancelled = False

    def run(_command, work, _cancel):
        nonlocal cancelled
        (work / "plate_1.gcode").write_bytes(b"G1 X0")
        cancelled = True

    monkeypatch.setattr(orca_slicer, "_run_orca", run)
    with pytest.raises(TaskCancelledError):
        orca_slicer.slice_with_orca(
            executable, printer, printer.filaments[0], destination, _export_fixture_stl, lambda: cancelled,
        )
    assert destination.read_bytes() == b"G1 X5"
    assert not list(tmp_path.glob("gitterburg-orca-*"))


def _export_fixture_stl(path, _cancel):
    path.write_bytes(b"\0" * 80 + struct.pack("<I", 1) + b"\0" * 50)
