"""Measure real interactive navigation through completion with isolated settings.

No geometry is generated. Use --no-viewport to exclude native VTK startup.
Profiled runs are diagnostic and must not be compared with unprofiled timings.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
from contextlib import ExitStack
import cProfile
import json
import os
from pathlib import Path
import pstats
import sys
from time import perf_counter, sleep
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.project_test_storage import verification_temporary_directory


def wait_for_navigation(app, window):
    deadline = perf_counter() + 60
    while getattr(window, "_navigation_page_building", False):
        if perf_counter() > deadline:
            raise RuntimeError(f"Navigation timed out: {window.current_mode}")
        app.processEvents()
        sleep(.001)
    # Include queued layout/paint work after completion.
    app.processEvents()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--rounds", type=int, default=3)
    parser.add_argument("--no-viewport", action="store_true")
    parser.add_argument("--profile", action="store_true")
    parser.add_argument("--screenshots", action="store_true")
    parser.add_argument("--families", help="Optional comma-separated main tab IDs.")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)

    from PySide6.QtCore import QEvent, QObject, QTimer, Qt, qVersion
    from PySide6.QtGui import QSurfaceFormat
    from PySide6.QtWidgets import QApplication, QScrollArea
    from branding import active_brand

    fmt = QSurfaceFormat()
    fmt.setDepthBufferSize(24)
    fmt.setStencilBufferSize(8)
    fmt.setSamples(0)
    QSurfaceFormat.setDefaultFormat(fmt)
    app = QApplication.instance() or QApplication([])
    with verification_temporary_directory(prefix="gitterburg-navigation-") as settings, ExitStack() as stack:
        stack.enter_context(patch.dict(os.environ, {active_brand().app_data_environment_variable: settings}))
        stack.enter_context(patch("services.app_data_paths._legacy_file_candidates", return_value=()))
        from main_ui import GitterburgApp
        from application_composition import build_default_main_window_dependencies
        from services.region_project import generate_region_model, generate_region_project, replace_region_in_project_model
        from ui_components.main_window_state import MainWindowInitialState
        from ui_components.gui_slices import GuiSlices
        stack.enter_context(patch.object(GitterburgApp, "check_for_updates_silent", lambda self: None))
        if args.no_viewport:
            stack.enter_context(patch.object(GitterburgApp, "_initialize_preview_viewport", lambda self: None))
        dependencies = build_default_main_window_dependencies(
            generate_region_model, generate_region_project, replace_region_in_project_model,
        )
        window = GitterburgApp(dependencies, MainWindowInitialState())
        window.resize(1360, 880)
        window.show()
        for _ in range(100):
            app.processEvents()
            sleep(.005)
        errors = []
        window._background_error = errors.append
        samples = []
        slices = []
        intervals = []

        class FirstPaint(QObject):
            def __init__(self):
                super().__init__()
                self.at = None

            def eventFilter(self, _widget, event):
                if self.at is None and event.type() == QEvent.Type.Paint:
                    self.at = perf_counter()
                return False

        def heartbeat():
            nonlocal last_tick
            tick = perf_counter()
            intervals.append((tick - last_tick) * 1000)
            last_tick = tick

        timer = QTimer(window)
        timer.setTimerType(Qt.TimerType.PreciseTimer)
        timer.setInterval(5)
        timer.timeout.connect(heartbeat)
        GuiSlices.step_observer = lambda ms, before, after: slices.append((ms, before))
        profile = cProfile.Profile() if args.profile else None
        if profile:
            profile.enable()
        try:
            for cycle in range(args.rounds + 1):
                for family, modes in window.sub_tabs_by_main.items():
                    if args.families and family not in args.families.split(","):
                        continue
                    for index, mode in enumerate(modes):
                        slices.clear()
                        created = mode in window._created_mode_pages
                        intervals.clear()
                        paint = FirstPaint()
                        page = window.stacked_widget.widget(window.page_index_by_mode[mode])
                        paint_target = page.viewport() if isinstance(page, QScrollArea) else page
                        paint_target.installEventFilter(paint)
                        start = perf_counter()
                        last_tick = start
                        timer.start()
                        if index == 0:
                            window.request_main_tab_switch(family)
                            wait_for_navigation(app, window)
                        if window.current_mode != mode or index != 0:
                            window.request_sub_tab_switch(mode)
                            wait_for_navigation(app, window)
                        elapsed = (perf_counter() - start) * 1000
                        timer.stop()
                        heartbeat()
                        if errors:
                            raise RuntimeError(f"{family}/{mode}: {errors}")
                        steps = defaultdict(float)
                        for ms, location in slices:
                            steps[location] += ms
                        longest = sorted(slices, reverse=True)[:5]
                        row = dict(cycle=cycle, family=family, mode=mode, reused=created,
                                   elapsed_ms=elapsed, slice_work_ms=sum(steps.values()),
                                   heartbeat_max_ms=max(intervals),
                                   first_paint_ms=(paint.at - start) * 1000 if paint.at is not None else None,
                                   longest_steps_ms=longest,
                                   steps_ms=dict(steps))
                        samples.append(row)
                        print(f"{cycle} {family}/{mode}: {elapsed:.1f} ms, max heartbeat {max(intervals):.1f} ms",
                              flush=True)
                        if cycle == 0 and args.screenshots:
                            from tools.capture_ui_screenshots import _grab_component, _slug
                            name = _slug(f"{family}_{mode}") + ".png"
                            _grab_component(window, "full").save(str(args.output / name))
        finally:
            timer.stop()
            GuiSlices.step_observer = None
            if profile:
                profile.disable()
                profile.dump_stats(str(args.output / "navigation.pstats"))
                with (args.output / "profile.txt").open("w", encoding="utf-8") as stream:
                    pstats.Stats(profile, stream=stream).strip_dirs().sort_stats("cumulative").print_stats(80)
            (args.output / "timings.json").write_text(json.dumps(
                dict(qt=qVersion(), no_viewport=args.no_viewport, profiled=args.profile, samples=samples),
                indent=2), encoding="utf-8")
            window.close()
            app.processEvents()


if __name__ == "__main__":
    main()
