"""Capture stable UI screenshots for Gitterburg.

The script opens the PySide6 main window, switches through representative
screens, and writes PNG files for full-window and key component regions.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from dataclasses import dataclass
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from services.application_edition_policy import is_main_tab_available
from services.fusion_mode_constants import FUSION_NESTED_MODE, FUSION_STANDARD_MODE
from services.mesh_workbench_constants import MESH_MAIN_TAB, MESH_MODE
from services.tpms_morphology import TPMS_PHASE_A, TPMS_SOLID


@dataclass(frozen=True)
class Scenario:
    name: str
    main_tab: str
    mode: str
    texture_operation: str | None = None
    tpms_morphology: str | None = None
    scroll_y: int = 0
    solid_kind: str | None = None
    gradient_mode: str | None = None


SCENARIOS = [
    Scenario("topology", "topology", "Topology Optimization"),
    Scenario("lattice_normal", "lattice", "Normal"),
    Scenario("lattice_morph", "lattice", "Gyroid-Diamond Morphing"),
    Scenario("lattice_morph_transition", "lattice", "Gyroid-Diamond Morphing", scroll_y=420),
    Scenario("lattice_gradient", "lattice", "Gradient", scroll_y=120),
    Scenario("cell_pitch_gradient", "lattice", "Gradient", scroll_y=280, gradient_mode="cell_pitch"),
    Scenario("solid_properties", "lattice", "Normal", solid_kind="box"),
    Scenario("lattice_hybrid", "lattice", "Hybrid"),
    Scenario("lattice_advanced", "lattice", "Advanced"),
    Scenario("tpms_custom_field", "tpms", "Custom Field"),
    Scenario("tpms_morph", "tpms", "Gyroid-Diamond Morphing"),
    Scenario("tpms_periodic", "tpms", "Normal"),
    Scenario("tpms_wall_layers", "tpms", "Wall Layers"),
    Scenario("tpms_solid_phase", "tpms", "Normal", tpms_morphology=TPMS_SOLID),
    Scenario("porous_stochastic_foam", "porous", "Stochastic Foam"),
    Scenario("porous_spinodal_ch", "porous", "Spinodal / Cahn-Hilliard"),
    Scenario("multiple", "multiple", "Multiple"),
    Scenario("pattern", "texture", "Pattern"),
    Scenario("texture_relief", "texture", "Texture Studio", "relief"),
    Scenario("texture_roughness", "texture", "Texture Studio", "roughness"),
    Scenario("texture_equation", "texture", "Texture Studio", "equation"),
    Scenario("texture_coating", "texture", "Texture Studio", "coating"),
    Scenario("fusion", "fusion", FUSION_STANDARD_MODE),
    Scenario("fusion_stack", "fusion", FUSION_STANDARD_MODE, scroll_y=280),
    Scenario("fusion_nested", "fusion", FUSION_NESTED_MODE),
    Scenario("advanced_equation", "advanced", "Equation"),
    Scenario("cad_region_studio", "regions", "Region Studio"),
    Scenario("cad_contacts", "regions", "Contacts"),
    Scenario("mesh", MESH_MAIN_TAB, MESH_MODE),
    Scenario("mesh_specimen", MESH_MAIN_TAB, MESH_MODE),
    Scenario("printing_fdm", "printing", "FDM"),
]

DEFAULT_COMPONENTS = ("full", "navigation", "left_panel", "right_panel")
MATERIAL_RENDER_SETTLE_SECONDS = 1.5


def _slug(value: str) -> str:
    value = value.lower().replace("/", " ")
    return re.sub(r"[^a-z0-9]+", "_", value).strip("_")


def _settle(app, seconds: float) -> None:
    from PySide6.QtCore import QEventLoop

    deadline = time.monotonic() + max(0.0, seconds)
    while time.monotonic() < deadline:
        app.processEvents(QEventLoop.ProcessEventsFlag.AllEvents, 50)
        time.sleep(0.01)
    app.processEvents(QEventLoop.ProcessEventsFlag.AllEvents, 100)


def _wait_for_generation(app, window, timeout_seconds: float = 30.0) -> None:
    deadline = time.monotonic() + timeout_seconds
    while window.generation_lifecycle.has_active_thread() and time.monotonic() < deadline:
        _settle(app, 0.05)
    if window.generation_lifecycle.has_active_thread():
        raise SystemExit("Generation did not finish before the screenshot timeout.")


def _generate_for_capture(app, window, mode: str, delay: float, full_model: bool = False) -> None:
    if mode == MESH_MODE:
        page = window.mesh_workbench
        page.source.setCurrentIndex(page.source.findData("specimen"))
        page.element.setCurrentIndex(page.element.findData("HEX20"))
        page.size.setValue(1)
        page.period.setValue(1)
        page.global_size.setValue(0.1)
        window.mesh_generate_button.click()
        deadline = time.monotonic() + 30.0
        while page.result is None and time.monotonic() < deadline:
            _settle(app, 0.05)
        if page.result is None:
            raise SystemExit(f"Volume mesh capture failed: {page.summary.text()}")
        window.on_surface_mesh_edges_toggled(True)
        _settle(app, delay)
        return
    if full_model:
        window.sticky_generate_btn.click()
    else:
        window.sticky_preview_btn.click()
    _wait_for_generation(app, window)
    _settle(app, max(delay, MATERIAL_RENDER_SETTLE_SECONDS))
    window.workbench_toolbar._fit_view()
    _settle(app, max(delay, MATERIAL_RENDER_SETTLE_SECONDS))


def _set_capture_density(window, value: int) -> None:
    if window.current_mode != "Normal":
        return
    density_mode = window.inputs.get("Normal_thickness_control_mode")
    if density_mode is not None:
        density_mode.setChecked(True)
    density = window.inputs.get("Normal_dens")
    if density is not None:
        density.setText(str(value))


def _union_rect_for_widgets(window, widgets):
    from PySide6.QtCore import QRect

    rect = QRect()
    for widget in widgets:
        if widget is None or not widget.isVisible():
            continue
        top_left = widget.mapTo(window, widget.rect().topLeft())
        widget_rect = QRect(top_left, widget.rect().size())
        rect = widget_rect if rect.isNull() else rect.united(widget_rect)
    return rect


def _grab_component(window, component: str, include_popups: bool = False):
    component = component.strip().lower()
    if component == "full":
        return _grab_window_with_popups(window, include_popups)
    if component == "feature_tree":
        dialog = window.feature_workbench.history_dialog
        dialog.open_window()
        from PySide6.QtWidgets import QApplication
        QApplication.processEvents()
        pixmap = dialog.grab()
        dialog.close()
        return pixmap
    if component == "navigation":
        rect = _union_rect_for_widgets(
            window,
            [
                getattr(window, "header_frame", None),
                getattr(window, "mode_navigation_frame", None),
            ],
        )
        return window.grab(rect) if not rect.isNull() else None
    target = {
        "left_panel": getattr(window, "workbench_panel", getattr(window, "left_panel", None)),
        "right_panel": getattr(window, "right_panel", None),
        "sticky_actions": getattr(window, "sticky_actions_group", None),
    }.get(component)
    if target is None or not target.isVisible():
        return None
    if component == "right_panel":
        return _grab_application_widget(window, target)
    return target.grab()


def _grab_application_widget(window, widget):
    from PySide6.QtCore import QPoint
    from PySide6.QtGui import QImage, QPainter
    pixmap = widget.grab()
    if window.plotter is None or window.preview_image_label.isVisible():
        return pixmap
    if widget is not window and not widget.isAncestorOf(window.preview_vtk_widget):
        return pixmap
    pixels = window.plotter.screenshot(asarray=True).copy(order="C")
    height, width, channels = pixels.shape
    image_format = QImage.Format.Format_RGBA8888 if channels == 4 else QImage.Format.Format_RGB888
    rendered = QImage(pixels.data, width, height, pixels.strides[0], image_format).copy()
    painter = QPainter(pixmap)
    origin = window.preview_vtk_widget.mapTo(widget, QPoint())
    painter.drawImage(origin.x(), origin.y(), rendered.scaled(window.preview_vtk_widget.size()))
    overlay = getattr(getattr(window, "chunked_generation", None), "panel", None)
    if overlay is not None and overlay.isVisible():
        painter.drawPixmap(overlay.mapTo(widget, QPoint()), overlay.grab())
    painter.end()
    return pixmap


def _grab_window_with_popups(window, include_popups=False):
    from PySide6.QtWidgets import QApplication
    from PySide6.QtGui import QPainter
    pixmap = _grab_application_widget(window, window)
    popup = QApplication.activePopupWidget() if include_popups else None
    if popup is not None:
        painter = QPainter(pixmap)
        painter.drawPixmap(window.mapFromGlobal(popup.pos()), popup.grab())
        painter.end()
    return pixmap


def _disable_capture_live_updates(window) -> None:
    for timer_name in ("live_preview_timer", "slider_preview_timer"):
        timer = getattr(window, timer_name, None)
        if timer is not None:
            timer.stop()
    toggle = window.page_meta.get(window.current_mode, {}).get("live_toggle")
    if toggle is not None:
        toggle.setChecked(False)


def _reset_feature_tree(window) -> None:
    workbench = getattr(window, "feature_workbench", None)
    if workbench is None:
        return
    workbench.reset_to_current_route()


def _open_feature_menu(window) -> None:
    from PySide6.QtCore import QPoint
    from PySide6.QtGui import QCursor

    button = window.feature_workbench.add_button
    QCursor.setPos(button.mapToGlobal(button.rect().center()))
    button.menu().popup(button.mapToGlobal(QPoint(0, button.height())))


def _position_on_largest_screen(app, window) -> None:
    screen = max(app.screens(), key=lambda item: item.availableGeometry().width())
    handle = window.windowHandle()
    if handle is not None:
        handle.setScreen(screen)
    window.move(screen.availableGeometry().topLeft())


def _parse_scenarios(value: str) -> list[Scenario]:
    available_scenarios = [scenario for scenario in SCENARIOS if is_main_tab_available(scenario.main_tab)]
    if value == "all":
        return available_scenarios
    wanted = {_slug(item) for item in value.split(",") if item.strip()}
    selected = [scenario for scenario in available_scenarios if scenario.name in wanted]
    missing = sorted(wanted - {scenario.name for scenario in selected})
    if missing:
        names = ", ".join(scenario.name for scenario in available_scenarios)
        raise SystemExit(f"Unknown scenario(s): {', '.join(missing)}. Available: {names}")
    return selected


def _parse_components(value: str) -> list[str]:
    if value == "default":
        return list(DEFAULT_COMPONENTS)
    valid = {
        "full",
        "navigation",
        "left_panel",
        "right_panel",
        "sticky_actions",
        "feature_tree",
        "main_tabs",
        "sub_tabs",
    }
    components = [_slug(item) for item in value.split(",") if item.strip()]
    missing = sorted(set(components) - valid)
    if missing:
        raise SystemExit(f"Unknown component(s): {', '.join(missing)}. Available: {', '.join(sorted(valid))}")
    return components


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", default="artifacts/ui_screenshots/current", help="Directory for PNG output.")
    parser.add_argument("--width", type=int, default=1360, help="Window width for captures.")
    parser.add_argument("--height", type=int, default=880, help="Window height for captures.")
    parser.add_argument("--delay", type=float, default=0.35, help="Settle time after each screen switch.")
    parser.add_argument("--scenarios", default="all", help="Comma-separated scenario names, or 'all'.")
    parser.add_argument("--components", default="default", help="Comma-separated component names, or 'default'.")
    parser.add_argument("--minimum-size", action="store_true", help="Capture at the app minimum size instead.")
    parser.add_argument("--language", choices=("EN", "TR"), default="EN")
    parser.add_argument("--open-feature-menu", action="store_true", help="Show Add Feature during full capture.")
    parser.add_argument("--expand-advanced", action="store_true", help="Expand the selected mode's Advanced section.")
    parser.add_argument("--generate-model", action="store_true", help="Generate a full model before capture.")
    parser.add_argument("--generate-preview", action="store_true", help="Generate the selected scenario before capture.")
    parser.add_argument("--parcali-mode", action="store_true", help="Capture with Parcali Mod enabled.")
    parser.add_argument("--settings", action="store_true", help="Also capture the Settings dialog.")
    parser.add_argument("--sample-naming", action="store_true", help="Also capture the sample naming dialog for each scenario.")
    parser.add_argument("--sample-batch", action="store_true", help="Also capture the combination matrix dialog.")
    parser.add_argument("--sample-table", action="store_true", help="Also capture the explicit sample table.")
    parser.add_argument("--naming-fields", default="", help="Comma-separated naming keys to preview without saving preferences.")
    parser.add_argument("--no-viewport", action="store_true", help="Capture Qt controls without a native VTK window.")
    args = parser.parse_args(argv)

    output_dir = (ROOT / args.output).resolve() if not Path(args.output).is_absolute() else Path(args.output)
    output_dir.mkdir(parents=True, exist_ok=True)

    scenarios = _parse_scenarios(args.scenarios)
    components = _parse_components(args.components)

    from PySide6.QtCore import Qt
    from PySide6.QtGui import QFontDatabase, QSurfaceFormat
    from PySide6.QtWidgets import QApplication, QScrollArea

    fmt = QSurfaceFormat()
    fmt.setDepthBufferSize(24)
    fmt.setStencilBufferSize(8)
    fmt.setSamples(0)
    QSurfaceFormat.setDefaultFormat(fmt)

    os.environ.setdefault("QT_ENABLE_HIGHDPI_SCALING", "0")
    os.environ.setdefault("QT_SCALE_FACTOR", "1")

    app = QApplication.instance() or QApplication([sys.argv[0], "--ui-screenshot"])
    from ui_components.window_caption_service import install_window_captions
    install_window_captions(app)
    if os.name == "nt" and not QFontDatabase.families():
        QFontDatabase.addApplicationFont(str(Path(os.environ["WINDIR"]) / "Fonts" / "segoeui.ttf"))

    import main_ui
    from application_composition import build_default_main_window_dependencies
    from services.region_project import (
        generate_region_model,
        generate_region_project,
        replace_region_in_project_model,
    )
    from ui_components.main_window_state import MainWindowInitialState

    main_ui.GitterburgApp.check_for_updates_silent = lambda self: None
    if args.no_viewport:
        from ui_components.topology_viewport import TopologyViewport

        main_ui.GitterburgApp._initialize_preview_viewport = lambda self: None
        TopologyViewport.enter = lambda self: None
    main_ui.GitterburgApp._schedule_left_panel_state_save = lambda self: None
    main_ui.GitterburgApp._save_left_panel_state = lambda self: None
    window = main_ui.GitterburgApp(
        build_default_main_window_dependencies(
            generate_region_model,
            generate_region_project,
            replace_region_in_project_model,
        ),
        MainWindowInitialState(),
    )
    window.chunked_generation.button.setChecked(args.parcali_mode)
    window.current_language = args.language
    window.apply_language()
    if args.minimum_size:
        window.resize(window.minimumSize())
    else:
        window.resize(args.width, args.height)
    window.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
    window.show()
    _position_on_largest_screen(app, window)
    window.raise_()
    window.activateWindow()
    _settle(app, args.delay)
    window._schedule_left_panel_state_save = lambda: None

    written: list[str] = []
    skipped: list[str] = []

    for scenario in scenarios:
        window.switch_main_tab(scenario.main_tab)
        window.switch_sub_tab(scenario.mode)
        if scenario.main_tab not in {"topology", MESH_MAIN_TAB}:
            _reset_feature_tree(window)
        _disable_capture_live_updates(window)
        if scenario.name == "mesh_specimen":
            page = window.mesh_workbench
            page.source.setCurrentIndex(page.source.findData("specimen"))
            page.element.setCurrentIndex(page.element.findData("TET10"))
        if scenario.gradient_mode:
            window._set_gradient_mode(scenario.gradient_mode)
            window.inputs["g_z_m"].setText("6")
        if scenario.solid_kind:
            window.feature_workbench.begin_solid(scenario.solid_kind)
        _set_capture_density(window, 30)
        if scenario.name == "tpms_periodic":
            window.sticky_mesh_auto_btn.setChecked(False)
            for suffix in ("sandwich_en", "boundary_layers_en"):
                toggle = window.inputs.get(f"Normal_{suffix}")
                if toggle is not None:
                    toggle.setChecked(False)
            window.inputs["Normal_z_origin"].setCurrentText("0 to +Z")
            for key, value in {"lx": 16, "ly": 16, "lz": 16, "cell": 2, "mesh": .1}.items():
                window.inputs[f"Normal_{key}"].setText(str(value))
            window.inputs["Normal_type"].setCurrentText("Gyroid")
            window._set_tpms_morphology("Sheet", TPMS_PHASE_A)
        if scenario.tpms_morphology:
            window._set_tpms_morphology(scenario.tpms_morphology, TPMS_PHASE_A)
        if scenario.texture_operation:
            window.page_builder._activate_texture_operation(
                scenario.texture_operation,
                window.texture_operation_buttons,
                window.texture_operation_groups,
            )
        if args.expand_advanced:
            advanced = window.page_meta.get(scenario.mode, {}).get("advanced_group")
            if advanced is not None:
                advanced.setChecked(True)
        if scenario.scroll_y:
            for area in window.left_panel.findChildren(QScrollArea):
                if area.isVisible():
                    area.verticalScrollBar().setValue(scenario.scroll_y)
        _settle(app, args.delay)
        if args.generate_preview or args.generate_model:
            _generate_for_capture(app, window, scenario.mode, args.delay, args.generate_model)
            if scenario.name == "tpms_periodic" and args.parcali_mode:
                display = getattr(window.current_model, "periodic_display", None)
                if display is None:
                    raise SystemExit("Periodic capture did not use instancing.")
                print(f"Periodic display verified: {display.uploaded_triangles} uploaded triangles", flush=True)
        if args.open_feature_menu:
            _open_feature_menu(window)
            _settle(app, args.delay)
        for component in components:
            include_popups = bool(args.open_feature_menu) and component == "full"
            pixmap = _grab_component(window, component, include_popups)
            name = f"{scenario.name}__{component}.png"
            path = output_dir / name
            if pixmap is None or pixmap.isNull():
                skipped.append(name)
                continue
            if not pixmap.save(str(path), "PNG"):
                raise SystemExit(f"Failed to write {path}")
            written.append(name)
        if args.open_feature_menu:
            window.feature_workbench.add_button.menu().close()
        if args.sample_naming or args.sample_batch or args.sample_table:
            from ui_components.sample_naming import SampleNamingDialog

            dialog = SampleNamingDialog(window)
            for key in args.naming_fields.split(","):
                if key.strip():
                    dialog.add_field(key.strip())
            dialog.show()
            _settle(app, args.delay)
            name = f"{scenario.name}__sample_naming.png"
            if not dialog.grab().save(str(output_dir / name), "PNG"):
                raise SystemExit(f"Failed to capture {name}")
            written.append(name)
            if args.sample_batch:
                dialog.open_batch()
                batch = dialog.batch
                batch.build_matrix()
                _settle(app, args.delay)
                name = f"{scenario.name}__sample_batch.png"
                if not dialog.grab().save(str(output_dir / name), "PNG"):
                    raise SystemExit(f"Failed to capture {name}")
                written.append(name)
            if args.sample_table:
                dialog.tabs.setCurrentIndex(2)
                sample = dialog.sample_table
                editor = sample.parameter_editor
                for row, (key, *_) in enumerate(sample.fields):
                    if key in {"Normal_cell", "Normal_dens"}:
                        editor.fixed.item(row, 2).setCheckState(Qt.CheckState.Checked)
                editor.add_row()
                if editor.table.columnCount():
                    editor.table.item(1, 0).setText("2")
                sample.build_matrix()
                _settle(app, args.delay)
                name = f"{scenario.name}__sample_table.png"
                if not dialog.grab().save(str(output_dir / name), "PNG"):
                    raise SystemExit(f"Failed to capture {name}")
                written.append(name)
            dialog.reject()

    if args.settings:
        window.open_theme_dialog()
        _settle(app, args.delay)
        name = "settings__full.png"
        if not window.theme_dialog.grab().save(str(output_dir / name), "PNG"):
            raise SystemExit("Failed to capture Settings")
        written.append(name)
        window.theme_dialog.close()

    manifest = {
        "window_size": [window.width(), window.height()],
        "minimum_size": [window.minimumWidth(), window.minimumHeight()],
        "native_viewport": not args.no_viewport,
        "scenarios": [scenario.__dict__ for scenario in scenarios],
        "components": components,
        "written": written,
        "skipped": skipped,
    }
    (output_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    window.close()
    app.processEvents()

    print(f"Wrote {len(written)} screenshot(s) to {output_dir}")
    if skipped:
        print(f"Skipped {len(skipped)} empty component(s): {', '.join(skipped)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
