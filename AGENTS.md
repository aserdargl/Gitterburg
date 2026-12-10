# Gitterburg Agent Rules

These rules apply to this repository unless a more specific instruction is added in a subdirectory.

## Project Shape

- The main application is a PySide6 desktop app launched through `application_bootstrap.py`; `main_ui.py` defines `GitterburgApp` and delegates process startup there.
- UI code is split between `main_ui.py`, `styles.py`, `constants.py`, and `ui_components/`, with most feature logic organized into mixin-style modules such as `main_window_*`, `region_studio_*`, `render_*`, and `mode_*` files.
- Domain and generation logic lives under `core/` and `services/`.
- External CAD import and region-generation logic lives under `services/` and `ui_components/`.
- Setup-builder and release packaging live in `setup_builder_ui.py`, `build_setup.py`, `build_setup_builder.ps1`, `SetupBuilder.spec`, and `publish_github_release.ps1`. SetupMaker's Drive destination is `publish_dir`.
- Test coverage lives under `tests/`, including startup/bootstrap checks, UI layout regressions, and build/release script assertions.

## Editing Rules

- Chunked generation in every tab must follow the shared Chunked Mode button. Never enable it automatically because of grid size, preview mode, or a progress reporter. Propagate the selected state to nested generators and worker processes.
- Keep changes scoped to the requested behavior.
- Prefer existing helpers, constants, and builders before adding new abstractions.
- Do not move UI styling into unrelated business logic.
- Keep the `application_bootstrap.py` / `main_ui.py` split intact: splash-screen setup, worker-flag parsing, and region-designer process startup belong in `application_bootstrap.py`, while `main_ui.py` should keep the lazy imports used for Region Studio generation helpers.
- When touching release tooling, update the paired Python and PowerShell setup/release scripts together instead of introducing a separate path.
- Preserve user files, release outputs, installer assets, and generated geometry files unless the task explicitly targets them.
- Use ASCII in new source files unless a file already uses non-ASCII text for user-facing labels.

## UI Change Rules

- Use Gitterburg's shared caption and geometry persistence at each Qt entry point.
- Keep import and export file pickers free of a left shortcuts sidebar, splitter gutter, or reserved column. Use the application-owned Qt pickers and preserve the full-width file list.
- Consult the relevant local rules in `STYLE_GUIDE.md` and `UI_RULES.md` for visual changes.
- Prefer shared colors in `constants.py` and shared stylesheet rules in `styles.py`.
- Use inline `setStyleSheet()` only for component-local state or when the existing component already owns its styling locally.
- Keep navigation and form controls stable: avoid layout shifts caused by dynamic text, hover state, or generated content.
- After UI changes, capture screenshots with:

```powershell
.\.venv\Scripts\python.exe tools\capture_ui_screenshots.py --output D:/Temp_Test/Gitterburg_test/temp_test/test_x/gitterburg_x/ui_screenshots_x/current_x
```

- If a baseline exists, compare it with:

```powershell
.\.venv\Scripts\python.exe tools\compare_ui_screenshots.py tests\ui_baselines D:/Temp_Test/Gitterburg_test/temp_test/test_x/gitterburg_x/ui_screenshots_x/current_x
```

## Verification

- On Windows, write disposable Gitterburg test results, logs, screenshots and caches under `D:/Temp_Test/Gitterburg_test/temp_test/test_x/gitterburg_x`. Use the `_x` suffix for disposable directories.
- Keep reusable inputs, archived references and the daily `full-suite-last-Gitterburg.txt` marker in `D:/Temp_Test/Gitterburg_test/temp_test/test_files/gitterburg/test_assets`. `D:/Temp_Test/Gitterburg_test/temp_test/test_files/gitterburg/tests` provides access to the Git-tracked `tests` directory. Keep worktrees and tracked tests outside `test_x`.
- Run local tests and UI verification with `QT_QPA_PLATFORM=offscreen`. This includes screenshot captures, benchmarks, and manual smoke checks.
- Only open visible windows on the user's desktop with their explicit permission. If a check requires native windows or OpenGL, use an isolated graphical sandbox or VM. If neither is available and the user has not given permission, report the check as skipped.
- For UI-only changes, run the screenshot capture script and manually inspect changed screens.
- For behavior changes, run the smallest relevant app or service path and include the result in the final note.
- For startup or worker-flag changes, check `tests/test_application_bootstrap.py`.
- For packaging changes, inspect `Gitterburg.spec`, `SetupBuilder.spec`, `build_setup.py`, `setup_builder_ui.py`, and installer/publish scripts for path assumptions.
