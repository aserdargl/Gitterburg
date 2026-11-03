"""Exercise the desktop worker-to-viewport path with fixed benchmark inputs."""

import argparse
import json
from pathlib import Path
import time

from PySide6.QtGui import QSurfaceFormat
from PySide6.QtWidgets import QApplication


def create_window():
    """Use the same application composition as desktop screenshot capture."""
    import main_ui
    from application_composition import build_default_main_window_dependencies
    from services.region_project import generate_region_model, generate_region_project, replace_region_in_project_model
    from ui_components.main_window_state import MainWindowInitialState

    main_ui.GitterburgApp.check_for_updates_silent = lambda self: None
    main_ui.GitterburgApp._schedule_left_panel_state_save = lambda self: None
    main_ui.GitterburgApp._save_left_panel_state = lambda self: None
    window = main_ui.GitterburgApp(build_default_main_window_dependencies(
        generate_region_model, generate_region_project, replace_region_in_project_model,
    ), MainWindowInitialState())
    window.show()
    window.switch_main_tab("tpms")
    window.switch_sub_tab("Normal")
    window.live_preview_timer.stop()
    return window


def wait_until(app, predicate, timeout=90.):
    deadline = time.perf_counter() + timeout
    while not predicate():
        if time.perf_counter() >= deadline:
            raise TimeoutError("Desktop generation did not complete")
        app.processEvents()
        time.sleep(.005)


def run_case(app, window, index, cache_key):
    from services.generation_request import GenerationRequest

    values = dict(length=30., width=30., height=30., mesh=.2, cell=3.,
                  boundary="Cuboid", radius=0., density=30., tpms="Gyroid", lattice_family="tpms")
    request = GenerationRequest(index, "Normal", values, False, None, None, "normal", cache_key)
    window._prepare_generation_request = lambda *_args: request
    window._last_generation_display_profile = None
    window.run_generator("Normal")
    wait_until(app, lambda: window._last_generation_display_profile is not None)
    wait_until(app, lambda: not window.generation_lifecycle.has_active_thread())
    app.processEvents()
    return window._last_generation_display_profile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    surface = QSurfaceFormat()
    surface.setDepthBufferSize(24)
    surface.setStencilBufferSize(8)
    surface.setSamples(0)
    QSurfaceFormat.setDefaultFormat(surface)
    app = QApplication.instance() or QApplication([])
    window = create_window()
    app.processEvents()
    results = [run_case(app, window, index, key) for index, key in
               ((1, "display-benchmark-a"), (2, "display-benchmark-b"), (3, "display-benchmark-b"))]
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    window.grab().save(str(args.output.with_suffix(".png")))
    window.plotter.screenshot(str(args.output.with_name(args.output.stem + "-viewport.png")))
    print(json.dumps(results), flush=True)
    window.close()
    app.processEvents()


if __name__ == "__main__":
    main()
