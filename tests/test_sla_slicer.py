"""SLA profile validation and the desktop slice-to-file command."""

from pathlib import Path
from time import monotonic
from zipfile import ZipFile

import pytest
from PySide6.QtTest import QTest

from services import sla_slicer
from services.task_cancellation import TaskCancelledError
from source_behavior_fixtures import behavior_window, select_mode  # noqa: F401


def test_sla_tools_are_discovered_beside_the_installed_application(tmp_path, monkeypatch):
    from services import sla_slicer

    monkeypatch.setattr(sla_slicer.sys, "frozen", True, raising=False)
    monkeypatch.setattr(sla_slicer.sys, "executable", str(tmp_path / "Gitterburg.exe"))
    for directory, name, finder in (
        ("PrusaSlicer", "prusa-slicer-console" if sla_slicer.os.name == "nt" else "prusa-slicer",
         sla_slicer.find_prusa_executable),
        ("UVtools", "UVtoolsCmd", sla_slicer.find_uvtools_executable),
    ):
        executable = tmp_path / directory / (name + (".exe" if sla_slicer.os.name == "nt" else ""))
        executable.parent.mkdir()
        executable.touch()
        assert finder() == executable


def test_support_pick_interpolates_visible_surface_near_vertex(qt_application):
    from types import SimpleNamespace

    import numpy as np
    from PySide6.QtCore import QPointF

    from services.sla_plate import SlaBed, SlaSpecimen
    from services.mesh_chunk import MeshChunk
    from ui_components.build_plate_orbit import BuildPlateOrbit

    bottom = np.array([(0, 0, 2), (10, 0, 4), (0, 10, 6)], dtype=float)
    mesh = MeshChunk(np.vstack((bottom + (0, 0, 10), bottom)), np.array([(0, 1, 2), (3, 4, 5)]))
    specimen = SlaSpecimen("Sloped", (0, 0, 2), (10, 10, 14), mesh, False)
    part = SimpleNamespace(specimen=specimen, x=lambda: 5, y=lambda: -6)
    plate = SimpleNamespace(bed=SlaBed(0, 0, 100, 80, 150), parts=[part], frames=[])
    orbit = BuildPlateOrbit(plate)
    try:
        orbit.resize(640, 450)
        orbit.set_camera((0, 0, -1), (0, 1, 0))
        orbit.set_pick_geometry([specimen], {})
        frame = orbit.current_frame()
        xy, _ = frame.project([(5.2, 6.2, 0.12)])
        index, contact = orbit.pick_specimen_point(QPointF(*xy[0]), [specimen])
        assert index == 0
        assert contact == pytest.approx((0.2, 0.2, 2.12), abs=1e-5)
    finally:
        orbit.deleteLater()


def test_support_pick_filter_shows_and_selects_only_lowest_faces(qt_application, tmp_path):
    from types import SimpleNamespace
    from unittest.mock import Mock

    import numpy as np
    from PySide6.QtCore import QPointF
    from PySide6.QtGui import QColor, QImage, QPainter

    from services.mesh_chunk import MeshChunk
    from services.sla_plate import SlaBed, SlaSpecimen
    from ui_components.build_plate_orbit import BuildPlateOrbit

    vertices = np.array([
        (0, 0, 2), (8, 0, 2), (0, 8, 2),
        (10, 0, 4), (18, 0, 4), (10, 8, 4),
        (20, 0, 2), (28, 0, 2), (20, 8, 5),
    ], dtype=float)
    vertices = np.vstack((vertices, ((4, 4, 2),)))
    mesh = MeshChunk(vertices, np.array(((0, 1, 9), (0, 9, 2), (3, 4, 5), (6, 7, 8))))
    specimen = SlaSpecimen("Stepped", (0, 0, 2), (28, 8, 3), mesh, False)
    part = SimpleNamespace(specimen=specimen, x=lambda: 5, y=lambda: -6)
    plate = SimpleNamespace(bed=SlaBed(0, 0, 100, 80, 150), parts=[part], frames=[])
    orbit = BuildPlateOrbit(plate)
    try:
        orbit.resize(640, 450)
        orbit.set_camera((0, 0, -1), (0, 1, 0))
        orbit.pick_support = True
        orbit.set_pick_geometry([specimen], {specimen: ((12, 2, 4),)})
        frame = orbit.current_frame()
        points, _ = frame.project([(7, 8, 0), (17, 8, 2), (27, 8, 0.75), (27, 6.1, 0.0375)])
        bottom, raised, slope, low_slope = (QPointF(*point) for point in points)
        assert orbit.pick_specimen_point(raised, [specimen]) == (0, (12, 2, 4))

        orbit.set_lowest_surface_only(True)
        edges, markers = orbit._pick_projection(frame)
        assert edges.contains(bottom)
        assert not edges.contains(raised)
        assert not edges.contains(slope)
        assert edges.contains(low_slope)
        assert not markers
        index, contact = orbit.pick_specimen_point(bottom, [specimen])
        assert index == 0 and contact == pytest.approx((2, 2, 2), abs=1e-5)
        assert orbit.pick_specimen_point(raised, [specimen]) is None
        assert orbit.pick_specimen_point(slope, [specimen]) is None
        assert orbit.pick_specimen_point(low_slope, [specimen])[1] == pytest.approx((22, 0.1, 2.0375), abs=1e-5)
        islands = list(orbit.support_island_contacts(spacing=5))
        assert len(islands) == 2
        assert islands[0][0] is specimen
        assert islands[0][1] == pytest.approx((8 / 3, 8 / 3, 2))
        assert 2 <= islands[1][1][2] <= 2.100001

        orbit.set_support_surface_offset(0.70)
        edges, markers = orbit._pick_projection(frame)
        assert edges.contains(slope) and not edges.contains(low_slope)
        assert not markers
        assert orbit.pick_specimen_point(slope, [specimen])[1] == pytest.approx((22, 2, 2.75), abs=1e-5)
        assert orbit.pick_specimen_point(low_slope, [specimen]) is None

        orbit.set_support_surface_offset(2.0)
        edges, markers = orbit._pick_projection(frame)
        raised_islands = list(orbit.support_island_contacts(spacing=5))
        assert len(raised_islands) == 2
        assert raised_islands[0][1] == pytest.approx((10 + 8 / 3, 8 / 3, 4))
        assert edges.contains(raised) and not edges.contains(bottom)
        assert len(markers) == 1
        assert orbit.pick_specimen_point(bottom, [specimen]) is None
        assert orbit.pick_specimen_point(raised, [specimen]) == (0, (12, 2, 4))

        orbit.set_support_surface_offset(0.0)
        assert orbit._pick_projection(frame)[0].contains(bottom)

        orbit.set_camera((0, -1, -1), (0, 0, 1))
        frame = orbit.current_frame()
        painter = Mock()
        orbit._draw_support_planes(painter, frame)
        assert 0 < painter.setBrush.call_args.args[0].alpha() < 255
        bottom_plane = painter.drawPolygon.call_args.args[0]
        orbit.set_support_surface_offset(2.0)
        orbit._draw_support_planes(painter, frame)
        raised_plane = painter.drawPolygon.call_args.args[0]
        projected, _ = frame.project(((4, 5, 0), (4, 5, 2)))
        displacement = raised_plane.at(0) - bottom_plane.at(0)
        assert (displacement.x(), displacement.y()) == pytest.approx(projected[1] - projected[0])
        image = QImage(orbit.size(), QImage.Format.Format_ARGB32)
        image.fill(QColor("white"))
        with QPainter(image) as actual_painter:
            actual_painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            orbit._draw_pick_geometry(actual_painter, frame)
        assert image.save(str(tmp_path / "support_plane.png"))
    finally:
        orbit.deleteLater()


@pytest.mark.parametrize("angle", [0, 37, 90])
def test_lowest_surface_supports_follow_rotated_strip(qt_application, angle):
    from types import SimpleNamespace

    import numpy as np

    from services.mesh_chunk import MeshChunk
    from services.sla_plate import SlaBed, SlaSpecimen
    from ui_components.build_plate_orbit import BuildPlateOrbit

    radians = np.deg2rad(angle)
    c, s = np.cos(radians), np.sin(radians)
    rotation = np.array(((c, s), (-s, c)))
    longitudinal_axis = rotation[0]
    vertices = np.array([(-21, -1, 2), (21, -1, 2), (21, 1, 2), (-21, 1, 2),
                         (-21, -1, 4), (21, -1, 4), (21, 1, 4), (-21, 1, 4)], dtype=float)
    vertices[:, :2] = vertices[:, :2] @ rotation
    mesh = MeshChunk(vertices, np.array(((0, 1, 2), (0, 2, 3), (4, 5, 6), (4, 6, 7))))
    specimen = SlaSpecimen("Strip", tuple(vertices.min(axis=0)), tuple(np.ptp(vertices, axis=0)), mesh, False)
    orbit = BuildPlateOrbit(SimpleNamespace(bed=SlaBed(0, 0, 100, 80, 150), parts=[], frames=[]))
    try:
        orbit.set_pick_geometry([specimen], {})
        contacts = np.array([point for _, point in orbit.support_island_contacts(spacing=5)])
        assert contacts[0] == pytest.approx((0, 0, 2), abs=1e-6)
        local_xy = contacts[:, :2] @ rotation.T
        assert sorted(local_xy[:, 0]) == pytest.approx([-15, -10, -5, 0, 5, 10, 15], abs=1e-6)
        assert local_xy[:, 1] == pytest.approx(np.zeros(7), abs=1e-6)
        assert contacts[:, 2] == pytest.approx(np.full(7, 2))
        wider_contacts = np.array([point for _, point in orbit.support_island_contacts(spacing=8)])
        wider_distances = wider_contacts[:, :2] @ longitudinal_axis
        assert sorted(wider_distances) == pytest.approx([-16, -8, 0, 8, 16], abs=1e-6)
        orbit.set_support_surface_offset(2)
        assert all(point[2] == pytest.approx(4) for _, point in orbit.support_island_contacts(spacing=5))
    finally:
        orbit.close()


def test_support_pick_filter_uses_material_under_an_already_supported_model(qt_application):
    from types import SimpleNamespace

    import pyvista as pv
    from PySide6.QtCore import QPointF

    from services.conical_supports import SupportSettings, editable_supports
    from services.sla_plate import SlaBed, capture_specimen, support_sla_specimen
    from ui_components.build_plate_orbit import BuildPlateOrbit

    original = capture_specimen("Lifted", None, pv.Cube(x_length=8, y_length=8).triangulate())
    supported = support_sla_specimen(original, SupportSettings(count=1, height=2))
    support = editable_supports(supported.source)
    assert supported.lower[2] == 0
    part = SimpleNamespace(specimen=supported, x=lambda: 5, y=lambda: -6)
    plate = SimpleNamespace(bed=SlaBed(0, 0, 100, 80, 150), parts=[part], frames=[])
    orbit = BuildPlateOrbit(plate)
    try:
        orbit.resize(640, 450)
        orbit.set_camera((0, 0, -1), (0, 1, 0))
        orbit.pick_support = True
        orbit.set_lowest_surface_only(True)
        orbit.set_pick_geometry([supported], {})
        x, y = support.sites[0]
        contact = (x, y, original.lower[2])
        frame = orbit.current_frame()
        screen, _ = frame.project([orbit._specimen_offset(part) + contact, (85, 75, 0)])
        material_hit, empty_plate = (QPointF(*point) for point in screen)
        edges, _ = orbit._pick_projection(frame)
        assert edges.contains(material_hit)
        assert not edges.contains(empty_plate)
        index, point = orbit.pick_specimen_point(material_hit, [supported])
        assert index == 0
        assert point == pytest.approx(contact, abs=1e-5)
        assert orbit.pick_specimen_point(empty_plate, [supported]) is None
    finally:
        orbit.deleteLater()


def test_support_zoom_keeps_pointer_and_framing_when_bounds_change(qt_application):
    from types import SimpleNamespace

    from PySide6.QtCore import QPointF

    from services.sla_plate import SlaBed
    from ui_components.build_plate_orbit import BuildPlateOrbit

    specimen = SimpleNamespace(size=(6, 6, 12))
    plate = SimpleNamespace(bed=SlaBed(0, 0, 100, 80, 150), parts=[SimpleNamespace(specimen=specimen)], frames=[])
    orbit = BuildPlateOrbit(plate)
    try:
        orbit.resize(640, 450)
        orbit.set_camera((0, 0, -1), (0, 1, 0))
        frame = orbit.current_frame()
        point = frame.focus + frame.screen_offset(34, -45)
        pointer = QPointF(frame.center[0] + 34, frame.center[1] - 45)
        orbit._zoom_at(20, pointer)
        assert orbit.zoom == 12
        orbit.pick_support = True
        orbit._zoom_at(4, pointer)
        assert orbit.zoom == 48
        previous = orbit.current_frame()
        assert previous.project([point])[0][0] == pytest.approx((pointer.x(), pointer.y()), abs=0.005)

        specimen.size = (6, 6, 32)
        orbit.restore_framing(previous)
        current = orbit.current_frame()
        assert current.scale == pytest.approx(previous.scale)
        assert current.focus == pytest.approx(previous.focus)
        orbit.pick_support = False
        zoom = orbit.zoom
        orbit._zoom_at(0.9, pointer)
        assert orbit.zoom == pytest.approx(zoom * 0.9)
    finally:
        orbit.deleteLater()


@pytest.mark.parametrize("picking", [False, True])
def test_left_drag_orbits_without_picking_support(qt_application, picking):
    from types import SimpleNamespace

    from PySide6.QtCore import QPoint, QPointF, Qt

    from services.sla_plate import SlaBed
    from ui_components.build_plate_orbit import BuildPlateOrbit

    orbit = BuildPlateOrbit(SimpleNamespace(bed=SlaBed(0, 0, 100, 80, 150)))
    orbit.resize(640, 450)
    orbit.pick_support = picking
    requests = []
    orbit.support_pick_requested.connect(requests.append)
    start = QPoint(100, 100)
    left = Qt.MouseButton.LeftButton
    initial_azimuth = orbit.azimuth
    try:
        QTest.mousePress(orbit, left, pos=start)
        QTest.mouseMove(orbit, start + QPoint(30, 10))
        assert orbit.azimuth != initial_azimuth
        QTest.mouseMove(orbit, start)
        QTest.mouseRelease(orbit, left, pos=start)
        assert requests == []
        assert orbit.drag_point is None

        QTest.mouseClick(orbit, left, pos=start)
        assert requests == ([QPointF(start)] if picking else [])
    finally:
        orbit.deleteLater()


def test_plate_preview_preserves_ring_geometry_at_bounded_resolution():
    import numpy as np
    import pyvista as pv

    from services.plate_mesh_preview import PLATE_PREVIEW_FACE_LIMIT
    from services.sla_plate import capture_specimen

    for resolution in (24, 100):
        ring = pv.ParametricTorus(ringradius=12, crosssectionradius=4, u_res=resolution, v_res=resolution)
        ring.translate((37, -3, 15), inplace=True)
        specimen = capture_specimen("Ring", None, ring)
        preview = specimen.preview
        assert len(preview.faces) == min(ring.n_cells, PLATE_PREVIEW_FACE_LIMIT)
        assert len(specimen.source.faces) == ring.n_cells
        relative_xy = preview.vertices[:, :2] - np.array(specimen.size[:2]) / 2
        assert np.linalg.norm(relative_xy, axis=1).min() > 7.5
        assert preview.vertices.min() >= 0


def test_sla_named_parameters_follow_imported_profile_and_reload(window, monkeypatch, tmp_path):
    from PySide6.QtCore import QSettings
    from PySide6.QtWidgets import QPushButton
    from ui_components import sla_slicer_controls
    from ui_components.printing_parameter_profiles import QInputDialog

    select_mode(window, "sla", "SLA")
    controls = window.sla_slicer_controls
    original_decimal = controls.decimal.value()
    assert all(button.text() != "Select SLA Profile" for button in controls.findChildren(QPushButton))
    profiles = controls.parameter_profiles
    settings_path = tmp_path / "parameters.ini"
    machine_settings = QSettings(str(tmp_path / "machine.ini"), QSettings.Format.IniFormat)
    monkeypatch.setattr(controls, "settings", machine_settings)
    monkeypatch.setattr(profiles, "settings", QSettings(str(settings_path), QSettings.Format.IniFormat))
    first, second = tmp_path / "First.ini", tmp_path / "Second.ini"
    machine_settings.setValue("imported_profiles", [str(first), str(second)])
    for path, height in ((first, 0.05), (second, 0.08)):
        path.write_text(f"printer_technology = SLA\nprinter_model = SL1S\nlayer_height = {height}\n")
        controls._refresh_printers(f"imported:{path}")
        assert controls.support.currentData() == "0"
        if path == first:
            monkeypatch.setattr(QInputDialog, "getText", lambda *args, **kwargs: ("Fine", True))
            profiles.save_action.trigger()
            controls.support.setCurrentIndex(controls.support.findData("1"))
            controls.print_fields["layer_height"].setValue(0.035)
            controls.decimal.setValue(2)
            layer = controls.print_fields["layer_height"]
            assert layer.text() == "0.04"
            assert controls.print_fields["exposure_time"].text() == "Profile"
            layer.interpretText()
            assert layer.value() == 0.035
            controls.plate.specimen_gap.setValue(4.5)

    assert controls.print_fields["layer_height"].value() == 0.08
    profiles.settings.sync()
    profiles.settings = QSettings(str(settings_path), QSettings.Format.IniFormat)
    machine_settings.sync()
    controls.settings = QSettings(str(tmp_path / "machine.ini"), QSettings.Format.IniFormat)
    assert "layer_height = 0.05" in first.read_text()
    def unexpected_file_open(*args, **kwargs):
        pytest.fail("Selecting a saved profile opened a file.")

    monkeypatch.setattr(sla_slicer_controls, "load_sla_profile", unexpected_file_open)
    first_choice = controls.printer.findData(f"imported:{first}")
    assert first_choice >= 0
    controls.printer.setCurrentIndex(first_choice)
    assert profiles.selector.currentText() == "Fine"
    assert controls.support.currentData() == "1"
    assert controls.print_fields["layer_height"].value() == 0.035
    assert controls.print_fields["layer_height"].text() == "0.04"
    assert controls.settings.value("printing_decimal_places", type=int) == 2
    assert controls.plate.specimen_gap.value() == 4.5
    assert controls.settings.value("printer") == f"imported:{first}"
    controls.printer.setCurrentIndex(0)
    controls.decimal.setValue(original_decimal)


@pytest.mark.parametrize(("printer", "archive", "extension"), [
    ("SL1", "", ".sl1"), ("SL1S", "SL1", ".sl1s"), ("PHOTON MONO", "pwmo", ".pwmo"),
])
def test_archive_extension_follows_sla_profile(tmp_path, printer, archive, extension):
    path = tmp_path / "profile.ini"
    path.write_text(f"printer_technology = SLA\nprinter_model = {printer}\nsla_archive_format = {archive}\n")
    assert sla_slicer.load_sla_profile(path).extension == extension


@pytest.mark.parametrize("contents", [
    "printer_technology = FFF\n",
    "[printer:SL1]\nprinter_technology = SLA\n",
])
def test_non_sla_configs_are_rejected(tmp_path, contents):
    path = tmp_path / "wrong.ini"
    path.write_text(contents)
    with pytest.raises(ValueError, match="Export Config"):
        sla_slicer.load_sla_profile(path)


@pytest.mark.parametrize("cancel", [False, True])
def test_failed_or_cancelled_slice_keeps_existing_destination(tmp_path, monkeypatch, cancel):
    monkeypatch.setenv("GITTERBURG_WORK_DIR", str(tmp_path))
    destination = tmp_path / "existing.sl1"
    destination.write_bytes(b"existing")
    profile = sla_slicer.SlaProfile("printer_technology = SLA", "SL1", ".sl1")
    cancelled = False

    def run(command, work, cancel_check):
        nonlocal cancelled
        _command_output(command).write_bytes(b"incomplete")
        cancelled = cancel

    monkeypatch.setattr(sla_slicer, "_run_prusa", run)
    expected_error = TaskCancelledError if cancel else RuntimeError
    with pytest.raises(expected_error):
        sla_slicer.slice_with_prusa(Path("prusaslicer"), profile, destination,
                                  lambda path, check: path.write_bytes(b"stl"), lambda: cancelled)
    assert destination.read_bytes() == b"existing"


@pytest.mark.parametrize(("target", "printer", "encoder", "version"), [
    ("encrypted.ctb", "SL1", "auto", 0),
    ("pm7", "SL1", "auto", 0),
    ("ctb", "Phrozen Sonic Mini 4K", "auto", 3),
    ("zip", "Phrozen Shuffle 2018", "GenericZIPFile", 0),
    ("zip", "Phrozen Sonic 4K 2022", "ChituboxZipFile", 0),
    ("zip", "Phrozen Sonic XL 4K 2022", "ChituboxZipFile", 0),
    ("prz", "Phrozen Sonic Mini 8K S", "auto", 0),
])
@pytest.mark.parametrize("conversion_succeeds", [True, False])
def test_uvtools_conversion_publishes_only_completed_archive(
    tmp_path, monkeypatch, target, printer, encoder, version, conversion_succeeds,
):
    monkeypatch.setenv("GITTERBURG_WORK_DIR", str(tmp_path))
    profile_path = tmp_path / "printer.ini"
    profile_path.write_text(
        "printer_technology = SLA\nprinter_model = SL1\n"
        f"printer_notes = Profile notes\\nFILEFORMAT_{target.upper()}\\nEND\n"
    )
    profile = sla_slicer.load_sla_profile(profile_path)
    if printer != "SL1":
        profile = sla_slicer._uvtools_printer_profile(profile, printer, sla_slicer.PHROZEN_SLA_PRESETS[printer])
    assert profile.extension == f".{target}"
    destination = tmp_path / f"part.{target}"
    destination.write_bytes(b"previous")

    def run_prusa(command, work, cancel_check):
        output = _command_output(command)
        assert output.name == "conversion.sl1"
        with ZipFile(output, "w") as archive:
            archive.writestr("config.ini", "layerHeight = 0.05")
            archive.writestr("part00000.png", b"layer")

    def run_uvtools(command, work, cancel_check, name):
        assert name == "UVtools"
        source = work / "sliced" / "conversion.sl1"
        converted = source.with_suffix(f".{target}")
        expected = ["convert", str(source), encoder, str(converted)]
        if version:
            expected.extend(("--version", str(version)))
        assert command[1:] == expected
        if conversion_succeeds:
            converted.write_bytes(b"converted")

    monkeypatch.setattr(sla_slicer, "_run_prusa", run_prusa)
    monkeypatch.setattr(sla_slicer, "_run_slicer", run_uvtools)

    def run():
        sla_slicer.slice_with_prusa(Path("prusaslicer"), profile, destination,
                                   lambda path, check: path.write_bytes(b"stl"),
                                   uvtools=Path("UVtoolsCmd"))

    if conversion_succeeds:
        run()
        assert destination.read_bytes() == b"converted"
    else:
        with pytest.raises(RuntimeError, match="UVtools did not produce"):
            run()
        assert destination.read_bytes() == b"previous"


@pytest.mark.parametrize("second_layer", [1, 2])
def test_phrozen_make_exports_numbered_png_zip(tmp_path, monkeypatch, second_layer):
    monkeypatch.setenv("GITTERBURG_WORK_DIR", str(tmp_path))
    name = "Phrozen Make"
    base = sla_slicer.SlaProfile("printer_technology = SLA\nprinter_model = SL1\n", "SL1", ".sl1")
    profile = sla_slicer._uvtools_printer_profile(base, name, sla_slicer.PHROZEN_SLA_PRESETS[name])
    destination = tmp_path / "part.zip"
    destination.write_bytes(b"previous")

    def run_prusa(command, work, cancel_check):
        with ZipFile(_command_output(command), "w") as archive:
            archive.writestr("config.ini", "layerHeight = 0.05")
            archive.writestr(f"conversion{second_layer:05}.png", b"second")
            archive.writestr("conversion00000.png", b"first")
            archive.writestr("thumbnail/preview.png", b"preview")

    monkeypatch.setattr(sla_slicer, "_run_prusa", run_prusa)
    assert not profile.requires_uvtools

    def slice_part():
        return sla_slicer.slice_with_prusa(
            Path("prusaslicer"), profile, destination, lambda path, check: path.write_bytes(b"stl"),
        )

    if second_layer == 1:
        assert slice_part() == destination
        with ZipFile(destination) as archive:
            assert archive.namelist() == ["1.png", "2.png"]
            assert [archive.read(name) for name in archive.namelist()] == [b"first", b"second"]
    else:
        with pytest.raises(RuntimeError, match="complete set of PNG layers"):
            slice_part()
        assert destination.read_bytes() == b"previous"


def _command_output(command):
    return Path(command[command.index("--output") + 1])


def test_bundled_sla_printer_is_available_and_restored(window, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QApplication
    from ui_components import sla_slicer_controls

    executable = tmp_path / "prusa-slicer"
    directory = tmp_path / "resources" / "profiles"
    directory.mkdir(parents=True)
    (directory / "SLA.ini").write_text(
        "[printer:Resin printer]\nprinter_technology = SLA\nprinter_model = SL1S\n"
        "bed_shape = 0x0,50x0,50x40,0x40\nmax_print_height = 100\n"
        "default_sla_print_profile = Normal\ndefault_sla_material_profile = Tough\n"
        "[printer:Original Prusa SL1]\ninherits = Resin printer\nprinter_model = SL1\n"
        "[sla_print:*base*]\nlayer_height = 0.05\n"
        "[sla_print:Normal]\ninherits = *base*\n"
        "[sla_material:Tough]\nexposure_time = 3\n",
        encoding="utf-8",
    )
    select_mode(window, "sla", "SLA")
    controls = window.sla_slicer_controls
    settings_type = sla_slicer_controls.QSettings
    settings_path = str(tmp_path / "settings.ini")
    with monkeypatch.context() as patch:
        patch.setattr(controls, "executable", executable)
        patch.setattr(controls, "settings", settings_type(settings_path, settings_type.Format.IniFormat))
        try:
            controls._load_printers()
            for name, extension in (
                ("Anycubic Photon Mono M7", ".pm7"),
                ("Phrozen Make", ".zip"),
                ("Phrozen Sonic Mini", ".phz"),
                ("Phrozen Sonic Mini 4K", ".ctb"),
                ("Phrozen Sonic Mini 8K S", ".prz"),
                ("Phrozen Sonic Mighty 12K", ".encrypted.ctb"),
                ("Phrozen Sonic Mighty 8K", ".encrypted.ctb"),
                ("Phrozen Sonic Mighty Revo 16K MAX", ".prz"),
                ("Phrozen Sonic Mega 8K V2", ".encrypted.ctb"),
                ("Phrozen Sonic XL 4K Plus", ".prz"),
                ("Phrozen Sonic 4K 2022", ".zip"),
                ("Phrozen Sonic 4K 2022 Upgrade Kit", ".zip"),
                ("Phrozen Sonic XL 4K 2022", ".zip"),
                ("Phrozen Lumii DLP", ".prz"),
                ("Phrozen Shuffle XL Lite", ".cbddlp"),
                ("Phrozen Transform Fast", ".zip"),
            ):
                index = controls.printer.findData(name)
                assert index >= 0
                controls.printer.setCurrentIndex(index)
                assert controls.profile.extension == extension
                assert controls.profile.printer == name
            controls.printer.setCurrentIndex(controls.printer.findData("Resin printer"))
            assert controls.ready()
            assert "layer_height = 0.05" in controls.profile.config
            assert "exposure_time = 3" in controls.profile.config
            controls.settings.sync()
            controls.settings = settings_type(settings_path, settings_type.Format.IniFormat)
            assert controls.settings.value("printer") == "Resin printer"
            controls._load_printers()
            assert controls.printer.currentData() == "Resin printer"
        finally:
            controls.printer.setCurrentIndex(0)
    controls._load_printers()
    QApplication.processEvents()
    sections = window.page_meta["SLA"]["inspector_sections"]
    assert "target" not in sections
    assert sections["printer"].mapTo(window, sections["printer"].rect().topLeft()).y() < (
        sections["parameters"].mapTo(window, sections["parameters"].rect().topLeft()).y()
    )


def test_sla_command_exports_current_mesh_in_background(window, tmp_path, monkeypatch):
    import pyvista

    from ui_components import sla_slicer_controls

    profile_path = tmp_path / "profile.ini"
    profile_path.write_text(
        "printer_technology = SLA\nprinter_model = SL1S\nsupports_enable = 0\n"
        "layer_height = 0.05\nexposure_time = 3\ninitial_exposure_time = 20\n"
        "slice_closing_radius = 0.049\n"
    )
    destination = tmp_path / "resin part.sl1s"
    monkeypatch.setenv("GITTERBURG_WORK_DIR", str(tmp_path))
    monkeypatch.setattr(sla_slicer_controls, "find_prusa_executable", lambda *args: Path("prusa-slicer"))

    def run(command, work, cancel_check):
        assert (work / "model.stl").stat().st_size > 84
        config = (work / "profile.ini").read_text()
        assert "printer_model = SL1S" in config
        assert "supports_enable = 1" in config
        assert config.count("supports_enable") == 1
        assert "layer_height = 0.035\n" in config
        assert "exposure_time = 2.5\n" in config
        assert "initial_exposure_time = 20\n" in config
        assert "slice_closing_radius = 0.049\n" in config
        with ZipFile(_command_output(command), "w") as archive:
            archive.writestr("config.ini", "layerHeight = 0.05")
            archive.writestr("resin part00000.png", b"layer")

    monkeypatch.setattr(sla_slicer, "_run_prusa", run)
    select_mode(window, "sla", "SLA")
    controls = window.sla_slicer_controls
    command = window.sticky_generate_btn
    assert command.text() == "Slice"
    assert not command.isEnabled()
    fdm_actions = getattr(window, "fdm_actions_group", None)
    assert fdm_actions is None or fdm_actions.isHidden()
    controls.settings.setValue("profile", str(profile_path))
    controls._refresh_printers("custom")
    assert command.isEnabled()
    assert controls.settings.value("profile") == str(profile_path)
    sections = window.page_meta["SLA"]["inspector_sections"]
    parameters = sections["parameters"]
    assert sections["supports"].isAncestorOf(controls.support)
    assert parameters.isAncestorOf(controls.print_fields["layer_height"])
    assert parameters.isAncestorOf(controls.decimal)
    assert controls.print_fields["layer_height"].value() == 0.05
    controls.print_fields["layer_height"].setValue(0.035)
    controls.decimal.setValue(2)
    controls.print_fields["layer_height"].interpretText()
    controls.print_fields["exposure_time"].setValue(2.5)
    monkeypatch.setattr(controls, "_choose_output", lambda extension: destination)
    monkeypatch.setattr(window, "current_mesh", pyvista.Cube().triangulate())
    controls.support.setCurrentIndex(controls.support.findData("1"))
    command.click()
    deadline = monotonic() + 5
    while window.workspace_commands.busy() and monotonic() < deadline:
        QTest.qWait(25)
    assert command.text() == "Slice"
    assert destination.is_file()
    assert "supports_enable = 0" in profile_path.read_text()
    assert "layer_height = 0.05\n" in profile_path.read_text()
    assert "slice_closing_radius = 0.049\n" in profile_path.read_text()
    assert "Saved SLA print file" in window.status.text()
    controls.decimal.setValue(controls.decimal.minimum())
    select_mode(window, "fdm", "FDM")
    assert command.text() == "FDM Model"


def test_sla_preview_resolution_updates_mesh_and_keeps_original(window, monkeypatch, tmp_path):
    import pyvista
    from PySide6.QtCore import Qt

    from services.sla_plate import SlaBed, capture_specimen
    from ui_components.plate_webgl_view import encode_plate_mesh

    select_mode(window, "sla", "SLA")
    controls = window.sla_slicer_controls
    view = controls.plate.view
    orbit = view.orbit
    saved = {}
    monkeypatch.setattr(controls.settings, "setValue", lambda key, value: saved.update({key: value}))
    specimen = capture_specimen("Dense", None, pyvista.Sphere(theta_resolution=100, phi_resolution=100))
    view._set_resolution(100)
    original_bed = view.bed
    view.set_bed(SlaBed(0, 0, 12, 12, 20))
    view.add_specimen(specimen)
    try:
        part = view.parts[-1]
        drawing, = orbit._part_drawings((part,), exact=True)
        original, _, _ = next(drawing.meshes())
        assert original is specimen.source
        assert len(original.faces) == 19600
        full_payload = encode_plate_mesh(drawing)
        orbit._rotate(5, 0)
        assert encode_plate_mesh(orbit._part_drawings((part,), exact=True)[0]) == full_payload

        view.resolution_slider.setValue(50)
        assert view.resolution_field.value() == 50
        view.resolution_field.lineEdit().setText("25")
        QTest.keyClick(view.resolution_field, Qt.Key.Key_Return)
        assert view.resolution_slider.value() == saved["preview_resolution"] == 25

        deadline = monotonic() + 5
        while specimen not in orbit.reduced_layers and monotonic() < deadline:
            QTest.qWait(25)
        reduced, = orbit._part_drawings((part,))
        draw_mesh, _, _ = next(reduced.meshes())
        assert len(draw_mesh.faces) <= 3000
        assert len(encode_plate_mesh(reduced)) < len(full_payload)
        assert specimen.source is original
        assert len(specimen.source.faces) == 19600
        assert view.grab().save(str(tmp_path / "sla_preview_resolution.png"))
    finally:
        view.clear()
        view.set_bed(original_bed)
        view._set_resolution(100)


@pytest.mark.parametrize("count", [0, 4])
def test_automatic_plate_supports_stay_on_lowest_material(count):
    import pyvista

    from services.conical_supports import SupportSettings, editable_supports
    from services.sla_plate import capture_specimen, support_sla_specimen

    low = pyvista.Box(bounds=(0, 4, 0, 4, 0, 1))
    high = pyvista.Box(bounds=(6, 10, 0, 4, 2, 3))
    specimen = capture_specimen("Stepped", None, low.merge(high).triangulate())
    settings = SupportSettings(height=1, spacing=2, count=count)
    result = support_sla_specimen(specimen, settings)
    placement = editable_supports(result.source)
    assert len(placement.sites) == 4
    assert ((placement.sites >= 0) & (placement.sites <= 4)).all()
    assert set(placement.tops) == {1}
    assert placement.mesh.vertices[:, 2].max() == 1

    result = support_sla_specimen(specimen, settings, contact_points=((6, 0, 2),))
    placement = editable_supports(result.source)
    assert tuple(placement.sites[-1]) == (6, 0)
    assert placement.tops[-1] == 3
    assert set(placement.tops[:-1]) == {1}


def test_grouped_placement_keeps_order_on_wrap_and_rejects_oversize():
    import pyvista

    from services.sla_plate import arrange_sla_plate, capture_specimen, sla_bed

    bed = sla_bed("-10x5,25x5,25x50,-10x50", "15")
    first = capture_specimen("A1", None, pyvista.Cube(x_length=12, y_length=8), None)
    second = capture_specimen("B1", None, pyvista.Cube(x_length=12, y_length=6), None)
    third = capture_specimen("B2", None, pyvista.Cube(x_length=10, y_length=9), None)
    placed = arrange_sla_plate(bed, [[first], [second, third]], 2, 5)
    assert [(p.group, p.specimen.name, p.x, p.y) for p in placed] == [
        (0, "A1", -8, 7), (1, "B1", 9, 7), (1, "B2", -8, 20),
    ]
    tall = capture_specimen("Too tall", None, pyvista.Cube(z_length=16), None)
    with pytest.raises(ValueError, match="Too tall.*build volume"):
        arrange_sla_plate(bed, [[tall]], 2, 5)
    deep = capture_specimen("Deep", None, pyvista.Cube(x_length=29, y_length=23), None)
    with pytest.raises(ValueError, match="Deep.*current group order and spacing"):
        arrange_sla_plate(bed, [[deep, deep]], 2, 5)


def test_sla_group_controls_reorder_and_export_one_plate(window, tmp_path, monkeypatch):
    import pyvista
    from PySide6.QtCore import QSignalBlocker
    from PySide6.QtWidgets import QPushButton

    from ui_components import sla_plate_controls

    profile_path = tmp_path / "plate.ini"
    profile_path.write_text("printer_technology = SLA\nprinter_model = SL1S\n"
                            "bed_shape = 0x0,50x0,50x40,0x40\nmax_print_height = 100\n")
    mesh_path = tmp_path / "Imported.stl"
    pyvista.Cube(x_length=5, y_length=8).triangulate().save(mesh_path)
    destination = tmp_path / "ordered.sl1s"
    monkeypatch.setenv("GITTERBURG_WORK_DIR", str(tmp_path))
    monkeypatch.setattr(sla_plate_controls, "get_open_file_names", lambda *args, **kwargs: [str(mesh_path)])
    select_mode(window, "sla", "SLA")
    slicer = window.sla_slicer_controls
    with QSignalBlocker(slicer.support):
        slicer.support.setCurrentIndex(slicer.support.findData("profile"))
    plate = slicer.plate
    window.page_meta["SLA"]["inspector_sections"]["supports"].setChecked(True)
    slicer._apply_support_settings()
    monkeypatch.setattr(slicer, "executable", Path("prusa-slicer"))
    slicer._set_profile(profile_path)
    group_buttons = {button.text(): button for button in plate.findChildren(QPushButton)}
    assert "Add Current" not in group_buttons
    add_group = group_buttons["Add Group"]
    plate.layout().activate()
    assert add_group.y() == plate.frame_toggle.y() < plate.tree.y() < plate.up.y()
    assert plate.up.x() < plate.down.x() < plate.remove.x()
    assert not plate.frame_toggle.isWindow()
    add_group.click()
    plate.tree.currentItem().setText(0, "First study")
    title = window.page_meta["SLA"]["title"]
    import_button = next(button for button in title.parentWidget().findChildren(QPushButton)
                         if button.accessibleName() == "Import specimens to the SLA plate")
    import_button.click()
    _wait_for_sla(window)
    assert [p.specimen.name for p in plate.placements] == ["Imported"]
    assert len(plate.view.parcels) == 1
    plate._new_group().setText(0, "Second study")
    assert len(plate.view.parcels) == 1
    select_mode(window, "lattice", "Normal")
    monkeypatch.setattr(window, "current_mesh", pyvista.Cube(x_length=7, y_length=6))
    window.send_current_model_to_3d_printing("SLA")
    assert (window.current_main_tab, window.current_mode) == ("sla", "SLA"), window.status.text()
    _wait_for_sla(window)
    assert [p.specimen.name for p in plate.placements] == ["Imported", "Current Model"]
    plate.tree.setCurrentItem(plate.tree.topLevelItem(1))
    plate.up.click()
    assert plate.tree.topLevelItem(0).text(0) == "Second study"
    assert [p.specimen.name for p in plate.placements] == ["Current Model", "Imported"]
    assert [(p.x, p.y) for p in plate.placements] == [(3, 3), (16, 3)]
    parcels = plate.view.parcels
    assert len(parcels) == 2
    assert [parcel.pen().color() for parcel in parcels] == [
        plate.tree.topLevelItem(index).foreground(0).color() for index in range(2)
    ]
    assert parcels[0].pen().color() != parcels[1].pen().color()
    assert parcels[0].path().contains(plate.view.parts[0].sceneBoundingRect().center())
    assert not parcels[0].path().contains(plate.view.parts[1].sceneBoundingRect().center())
    first_bounds = parcels[0].path().boundingRect()
    plate.view.parts[0].setPos(26, -14)
    plate.view._refresh()
    assert [(p.x, p.y) for p in plate.placements] == [(26, 14), (16, 3)]
    assert plate.view.parcels[0].path().boundingRect() == first_bounds.translated(23, -11)

    def run(command, work, cancel_check):
        assert command[-4:] == ["--merge", "--dont-arrange", "p0.stl", "p1.stl"]
        bounds = [tuple(pyvista.read(work / name).bounds) for name in ("p0.stl", "p1.stl")]
        if slicer_supports:
            for part, placement in zip(bounds, plate.placements):
                assert (part[0], part[2], part[4]) == pytest.approx((placement.x, placement.y, 0))
            assert [part[5] for part in bounds] == pytest.approx([1.6, 1.6])
            assert "supports_enable = 0" in (work / "profile.ini").read_text()
        else:
            assert bounds == [(26, 33, 14, 20, 0, 1), (16, 21, 3, 11, 0, 1)]
        with ZipFile(_command_output(command), "w") as archive:
            archive.writestr("config.ini", "layerHeight = 0.05")
            archive.writestr("ordered00000.png", b"layer")

    slicer_supports = False
    monkeypatch.setattr(sla_slicer, "_run_prusa", run)
    monkeypatch.setattr(slicer, "_choose_output", lambda extension: destination)
    monkeypatch.setattr(window, "current_mesh", None)
    window.sticky_generate_btn.click()
    _wait_for_sla(window)
    assert destination.is_file()
    assert "Saved SLA print file" in window.status.text()

    def wait_for_supports():
        deadline = monotonic() + 5
        while plate.placements is None and monotonic() < deadline:
            QTest.qWait(25)
        assert plate.placements is not None, plate.summary.text()

    with monkeypatch.context() as settings_patch:
        import json
        from services.conical_supports import SUPPORT_REQUEST_KEY

        saved = {}
        def save_parameters(_key, value):
            state = json.loads(value)
            saved.update(state["profiles"][state["active"]]["values"])

        settings_patch.setattr(slicer.parameter_profiles.settings, "setValue", save_parameters)
        assert slicer.support_parameters.isHidden()
        slicer.support.setCurrentIndex(slicer.support.findData("1"))
        fields = slicer.support_fields
        fields["count"].setValue(0)
        fields["height"].setValue(0.6)
        fields["spacing"].setValue(1.4)
        assert not slicer.support_parameters.isHidden()
        assert fields["spacing"].isEnabled()
        wait_for_supports()
        assert all(p.specimen.source.profile[SUPPORT_REQUEST_KEY]["spacing"] == 1.4
                   for p in plate.placements)
        fields["count"].setValue(2)
        assert not fields["spacing"].isEnabled()
        assert plate.placements is None
        wait_for_supports()
        for placement in plate.placements:
            assert placement.specimen.source.profile["support_count"] == 2
            assert placement.specimen.size[2] == pytest.approx(1.6)
        assert (saved["support_count"], saved["support_height"], saved["support_spacing"]) == (2, 0.6, 1.4)
        assert (plate.placements[0].x, plate.placements[0].y) == (26, 14)
        window.page_meta["SLA"]["inspector_sections"]["supports"].setChecked(True)
        assert slicer.support_parameters.grab().save(str(tmp_path / "sla_support_parameters.png"))
        slicer_supports = True
        destination = tmp_path / "supported.sl1s"
        window.sticky_generate_btn.click()
        _wait_for_sla(window)
        assert destination.is_file()
        from PySide6.QtCore import QPoint, Qt
        from PySide6.QtGui import QColor
        from ui_components.printing_support_controls import QColorDialog
        from services.conical_supports import editable_supports

        orbit = plate.view.orbit
        slicer.lowest_surface_only.setChecked(False)
        plate.view.reset_camera()
        slicer.support_look.click()
        assert orbit.elevation == -90
        assert orbit._web_support_view()["look"]
        assert not orbit._web_support_view()["bottom"]
        slicer.lowest_surface_only.setChecked(True)
        assert orbit.lowest_surface_only
        assert orbit._web_support_view()["bottom"]
        slicer.pick_support.click()
        center = orbit.rect().center()
        QTest.mouseMove(orbit, center)
        assert slicer.support_look.isChecked()
        QTest.mousePress(orbit, Qt.MouseButton.LeftButton, pos=center)
        QTest.mouseMove(orbit, center + QPoint(12, 20))
        QTest.mouseRelease(orbit, Qt.MouseButton.LeftButton, pos=center + QPoint(12, 20))
        assert not slicer.support_look.isChecked()
        assert -90 < orbit.elevation < 0
        assert slicer.pick_support.isChecked()
        assert orbit.lowest_surface_only
        assert not orbit._web_support_view()["bands"]
        slicer.support_look.click()
        assert orbit.elevation == -90
        assert orbit._web_support_view()["bottom"]
        assert slicer.support_surface_offset.isEnabled()
        slicer.support_surface_offset.stepBy(1)
        assert orbit.support_surface_offset == pytest.approx(0.1)
        slicer.support_surface_offset.setValue(0)
        edges, _ = orbit._pick_projection(orbit.current_frame())
        assert not edges.isEmpty()
        QTest.mouseMove(orbit, orbit.rect().center())
        assert orbit._pick_pointer is not None
        support_meshes = [p.specimen.support_preview for p in plate.placements]
        assert all(mesh is not None and len(mesh.faces) for mesh in support_meshes)
        assert slicer.support_color.text() == "Color"
        settings_patch.setattr(QColorDialog, "getColor", lambda *_: QColor("#37B668"))
        slicer.support_color.click()
        assert orbit.support_color.name() == saved["support_color"] == "#37b668"
        assert [p.specimen.support_preview for p in plate.placements] == support_meshes
        part = plate.view.parts[0]
        frame_before = orbit.current_frame()
        positions_before = tuple(plate.view.positions)
        xy, _ = frame_before.project([(part.x() + 0.5, -part.y() + 0.5, 0)])
        click = QPoint(*map(round, xy[0]))
        expected = frame_before.focus + frame_before.screen_offset(
            click.x() - frame_before.center[0], click.y() - frame_before.center[1],
        ) - orbit._specimen_offset(part)
        QTest.mouseClick(orbit, Qt.MouseButton.LeftButton, pos=click)
        assert plate.view.parts[0] is part
        assert plate.view.positions == positions_before
        assert plate.placements is None
        wait_for_supports()
        assert orbit.current_frame().scale == pytest.approx(frame_before.scale)
        assert orbit.current_frame().focus == pytest.approx(frame_before.focus)
        selected = next(iter(plate._manual_contacts.values()))
        assert len(selected) == 1
        assert selected[0] == pytest.approx((expected[0], expected[1], -0.5), abs=1e-5)
        placement = editable_supports(plate.placements[0].specimen.source)
        assert any(tuple(site) == selected[0][:2] for site in placement.sites)
        _, markers = orbit._pick_projection(orbit.current_frame())
        assert markers[0][2] == selected
        assert orbit.grab().save(str(tmp_path / "sla_support_pick.png"))
        marker = QPoint(*map(round, markers[0][1][0]))
        QTest.mouseClick(orbit, Qt.MouseButton.LeftButton, pos=marker)
        wait_for_supports()
        assert not any(plate._manual_contacts.values())
        from PySide6.QtWidgets import QPushButton

        island_button = next(button for button in slicer.support_parameters.findChildren(QPushButton)
                             if button.text() == "Auto Support")
        assert island_button.isEnabled()
        assert island_button.geometry().right() < slicer.pick_support.x()
        plate.view.reset_camera()
        assert not slicer.support_look.isChecked()
        island_button.click()
        assert orbit.elevation > 0
        wait_for_supports()
        assert len(plate._manual_contacts) == 2
        assert all(len(points) == 1 for points in plate._manual_contacts.values())
        island_button.click()
        assert all(len(points) == 1 for points in plate._manual_contacts.values())
        slicer.support_look.click()
        _, island_markers = orbit._pick_projection(orbit.current_frame())
        for _, xy, _ in island_markers:
            QTest.mouseClick(orbit, Qt.MouseButton.LeftButton, pos=QPoint(*map(round, xy[0])))
            wait_for_supports()
        assert not any(plate._manual_contacts.values())
        slicer.lowest_surface_only.setChecked(False)
        assert not slicer.support_surface_offset.isEnabled()
        assert not island_button.isEnabled()
        slicer.support.setCurrentIndex(slicer.support.findData("profile"))
        assert [p.specimen.size[2] for p in plate.placements] == [1, 1]
    plate.remove.click()
    assert [p.specimen.name for p in plate.placements] == ["Imported"]
    assert len(plate.view.parcels) == 1


def test_sla_printable_group_frame_contains_parts_and_stages_mesh(window, tmp_path):
    import pyvista
    from PySide6.QtCore import QPointF

    from services.sla_plate import capture_specimen, stage_sla_plate
    from services.sla_slicer import load_sla_profile

    profile_path = tmp_path / "frame.ini"
    profile_path.write_text("printer_technology = SLA\nprinter_model = SL1S\n"
                            "bed_shape = 0x0,80x0,80x60,0x60\nmax_print_height = 100\n")
    select_mode(window, "sla", "SLA")
    plate = window.sla_slicer_controls.plate
    plate.tree.clear()
    plate._refresh()
    plate.set_profile(load_sla_profile(profile_path))
    plate.specimen_gap.setValue(2)
    group = plate._new_group()
    cube = pyvista.Cube(x_length=6, y_length=5)
    plate._append(group, [capture_specimen("A", None, cube)])
    plate.frame_toggle.click()
    plate._append(group, [capture_specimen("B", None, cube)])
    first, second, frame = plate.slice_placements
    assert frame.specimen.size == pytest.approx((19.6, 10.6, 0.6))
    assert len(plate.view.frames) == 1
    assert plate.view.frames[0].brush().color() == group.foreground(0).color()
    assert not plate.view.parcels
    assert plate.view.grab().save(str(tmp_path / "group_frame.png"))

    plate.frame_fields["width"].setValue(24)
    plate.frame_fields["depth"].setValue(18)
    plate.frame_fields["wall"].setValue(1)
    plate.frame_fields["height"].setValue(2)
    first, second, frame = plate.slice_placements
    assert frame.specimen.size == (24, 18, 2)
    assert first.x == frame.x + 3
    assert second.x == first.x + 8
    assert len(plate.view.frames) == 1
    assert stage_sla_plate(tmp_path, plate.slice_placements, None) == ["p0.stl", "p1.stl", "p2.stl"]
    mesh = pyvista.read(tmp_path / "p2.stl")
    assert mesh.n_open_edges == 0
    assert tuple(mesh.bounds) == (frame.x, frame.x + 24, frame.y, frame.y + 18, 0, 2)

    origins = {part: part.pos() for part in plate.view.parts}
    plate.view.move_parts(origins, plate.view.parts[0], QPointF(10, -8), group=frame.group)
    plate._refresh(keep_framing=True)
    moved = plate.slice_placements
    assert [(part.x, part.y) for part in moved] == [(part.x + 10, part.y + 8) for part in (first, second, frame)]

    plate.view.parts[0].setPos(50, -20)
    plate.view._refresh()
    assert plate.slice_placements is None
    assert "inside its group frame" in plate.summary.text()
    plate._auto_arrange()
    assert plate.slice_placements is not None
    plate.frame_fields["width"].setValue(4)
    assert plate.slice_placements is None
    assert "increase the frame width or depth" in plate.summary.text()


def test_number_tab_at_blocked_corner_does_not_move_to_a_different_corner():
    from services.plate_frame_number import FrameNumber
    from services.sla_plate import SlaBed, drawn_frame

    bed = SlaBed(0, 0, 60, 60, 100)
    outline = ((0, 0), (30, 0), (30, 20), (0, 20))
    with pytest.raises(ValueError, match="selected frame corner"):
        drawn_frame("Group 1", 0, outline, 0.8, 0.6, FrameNumber(1, corner="front_left"), bed.outline)
    frame, _ = drawn_frame("Group 1", 0, outline, 0.8, 0.6, FrameNumber(1), bed.outline)
    assert frame.frame_footprint.number_faces


def _wait_for_sla(window):
    deadline = monotonic() + 5
    while window.workspace_commands.busy() and monotonic() < deadline:
        QTest.qWait(25)
    assert not window.workspace_commands.busy()
