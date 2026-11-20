# Gitterburg Agent Rules

These rules apply to this repository unless a more specific instruction is added in a subdirectory.

## Project Shape

- The main application is a PySide6 desktop app launched through `application_bootstrap.py`; `main_ui.py` defines `GitterburgApp` and delegates process startup there.
- UI code is split between `main_ui.py`, `styles.py`, `constants.py`, and `ui_components/`, with most feature logic organized into mixin-style modules such as `main_window_*`, `region_studio_*`, `render_*`, and `mode_*` files.
- Domain and generation logic lives under `core/` and `services/`.
- External CAD import and region-generation logic lives under `services/` and `ui_components/`.
- Setup-builder and release packaging live in `setup_builder_ui.py`, `build_setup.py`, `build_setup_builder.ps1`, `SetupBuilder.spec`, and `publish_github_release.ps1`. SetupMaker leaves only the installer EXE in the Drive folder configured as `publish_dir`. Use temporary space for packaging and a checked-by-default GitHub option that users can clear.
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

- Use the application-wide Datenburg-style window caption for regular desktop windows and dialogs. Install it at each Qt entry point and use the shared geometry persistence for resizable windows.
- Keep import and export file pickers free of a left shortcuts sidebar, splitter gutter, or reserved column. Use the application-owned Qt pickers and preserve the full-width file list.
- Read `STYLE_GUIDE.md` and `UI_RULES.md` before changing layout, spacing, colors, widgets, or screenshots.
- Prefer shared colors in `constants.py` and shared stylesheet rules in `styles.py`.
- Use inline `setStyleSheet()` only for component-local state or when the existing component already owns its styling locally.
- Keep navigation and form controls stable: avoid layout shifts caused by dynamic text, hover state, or generated content.
- After UI changes, capture screenshots with:

```powershell
.\.venv\Scripts\python.exe tools\capture_ui_screenshots.py --output artifacts\ui_screenshots\current
```

- If a baseline exists, compare it with:

```powershell
.\.venv\Scripts\python.exe tools\compare_ui_screenshots.py tests\ui_baselines artifacts\ui_screenshots\current
```

## Verification

- For UI-only changes, run the screenshot capture script and manually inspect changed screens.
- For behavior changes, run the smallest relevant app or service path and include the result in the final note.
- For startup or worker-flag changes, check `tests/test_application_bootstrap.py`.
- For packaging changes, inspect `Gitterburg.spec`, `SetupBuilder.spec`, `build_setup.py`, `setup_builder_ui.py`, and installer/publish scripts for path assumptions.
