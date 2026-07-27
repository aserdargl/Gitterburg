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
from services.tpms_morphology import TPMS_PHASE_A, TPMS_SOLID


@dataclass(frozen=True)
class Scenario:
    name: str
    main_tab: str
    mode: str
    texture_operation: str | None = None
    tpms_morphology: str | None = None
    scroll_y: int = 0


SCENARIOS = [
    Scenario("lattice_normal", "lattice", "Normal"),
    Scenario("lattice_hybrid", "lattice", "Hybrid"),
    Scenario("tpms_custom_field", "tpms", "Custom Field"),
    Scenario("tpms_wall_layers", "tpms", "Wall Layers"),
    Scenario("tpms_solid_phase", "tpms", "Normal", tpms_morphology=TPMS_SOLID),
    Scenario("auxetic", "auxetic", "Auxetic"),
    Scenario("porous_stochastic_foam", "porous", "Stochastic Foam"),
    Scenario("porous_spinodal_ch", "porous", "Spinodal / Cahn-Hilliard"),
    Scenario("multiple", "multiple", "Multiple"),
    Scenario("pattern", "texture", "Pattern"),
    Scenario("texture_relief", "texture", "Texture Studio", "relief"),
    Scenario("texture_roughness", "texture", "Texture Studio", "roughness"),
    Scenario("texture_equation", "texture", "Texture Studio", "equation"),
    Scenario("fusion", "fusion", FUSION_STANDARD_MODE),
    Scenario("fusion_stack", "fusion", FUSION_STANDARD_MODE, scroll_y=280),
    Scenario("fusion_nested", "fusion", FUSION_NESTED_MODE),
    Scenario("advanced_equation", "advanced", "Equation"),
    Scenario("cad_region_studio", "regions", "Region Studio"),
    Scenario("cad_contacts", "regions", "Contacts"),
    Scenario("printing_fdm", "printing", "FDM"),
]

DEFAULT_COMPONENTS = ("full", "navigation", "left_panel", "right_panel")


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


def _grab_component(window, component: str):
    component = component.strip().lower()
    if component == "full":
        return window.grab()
    if component == "navigation":
        rect = _union_rect_for_widgets(
            window,
            [
                getattr(window, "header_frame", None),
                getattr(window, "main_tabs_frame", None),
                getattr(window, "sub_tabs_frame", None),
            ],
        )
        return window.grab(rect) if not rect.isNull() else None
    target = {
        "left_panel": getattr(window, "left_panel", None),
        "right_panel": getattr(window, "right_panel", None),
        "sticky_actions": getattr(window, "sticky_actions_group", None),
        "main_tabs": getattr(window, "main_tabs_frame", None),
        "sub_tabs": getattr(window, "sub_tabs_frame", None),
    }.get(component)
    if target is None or not target.isVisible():
        return None
    return target.grab()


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
    args = parser.parse_args(argv)

    output_dir = (ROOT / args.output).resolve() if not Path(args.output).is_absolute() else Path(args.output)
    output_dir.mkdir(parents=True, exist_ok=True)

    scenarios = _parse_scenarios(args.scenarios)
    components = _parse_components(args.components)

    from PySide6.QtGui import QSurfaceFormat
    from PySide6.QtWidgets import QApplication, QScrollArea

    fmt = QSurfaceFormat()
    fmt.setDepthBufferSize(24)
    fmt.setStencilBufferSize(8)
    fmt.setSamples(0)
    QSurfaceFormat.setDefaultFormat(fmt)

    os.environ.setdefault("QT_ENABLE_HIGHDPI_SCALING", "0")
    os.environ.setdefault("QT_SCALE_FACTOR", "1")

    app = QApplication.instance() or QApplication([sys.argv[0], "--ui-screenshot"])

    import main_ui
    from application_composition import build_default_main_window_dependencies
    from services.region_project import (
        generate_region_model,
        generate_region_project,
        replace_region_in_project_model,
    )
    from ui_components.main_window_state import MainWindowInitialState

    main_ui.GitterburgApp.check_for_updates_silent = lambda self: None
    window = main_ui.GitterburgApp(
        build_default_main_window_dependencies(
            generate_region_model,
            generate_region_project,
            replace_region_in_project_model,
        ),
        MainWindowInitialState(),
    )
    if args.minimum_size:
        window.resize(window.minimumSize())
    else:
        window.resize(args.width, args.height)
    window.show()
    window.raise_()
    window.activateWindow()
    _settle(app, args.delay)

    written: list[str] = []
    skipped: list[str] = []

    for scenario in scenarios:
        window.switch_main_tab(scenario.main_tab)
        window.switch_sub_tab(scenario.mode)
        if scenario.tpms_morphology:
            window._set_tpms_morphology(scenario.tpms_morphology, TPMS_PHASE_A)
        if scenario.texture_operation:
            window.page_builder._activate_texture_operation(
                scenario.texture_operation,
                window.texture_operation_buttons,
                window.texture_operation_groups,
            )
        if scenario.scroll_y:
            for area in window.left_panel.findChildren(QScrollArea):
                if area.isVisible():
                    area.verticalScrollBar().setValue(scenario.scroll_y)
        _settle(app, args.delay)
        for component in components:
            pixmap = _grab_component(window, component)
            name = f"{scenario.name}__{component}.png"
            path = output_dir / name
            if pixmap is None or pixmap.isNull():
                skipped.append(name)
                continue
            if not pixmap.save(str(path), "PNG"):
                raise SystemExit(f"Failed to write {path}")
            written.append(name)

    manifest = {
        "window_size": [window.width(), window.height()],
        "minimum_size": [window.minimumWidth(), window.minimumHeight()],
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
