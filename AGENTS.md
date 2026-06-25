# Gitterburg Agent Rules

These rules apply to this repository unless a more specific instruction is added in a subdirectory.

## Project Shape

- The main application is a PySide6 desktop app started from `main_ui.py`.
- UI code is split between `main_ui.py`, `styles.py`, `constants.py`, and `ui_components/`.
- Domain and generation logic lives under `core/` and `services/`.
- External CAD import and region-generation logic lives under `services/` and `ui_components/`.

## Editing Rules

- Keep changes scoped to the requested behavior.
- Prefer existing helpers, constants, and builders before adding new abstractions.
- Do not move UI styling into unrelated business logic.
- Preserve user files, release outputs, installer assets, and generated geometry files unless the task explicitly targets them.
- Use ASCII in new source files unless a file already uses non-ASCII text for user-facing labels.

## UI Change Rules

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
- For packaging changes, inspect `Gitterburg.spec`, `build_setup.py`, and installer scripts for path assumptions.
