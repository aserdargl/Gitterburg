# UI Regression Rules

Use this checklist before and after changing the interface.

## Before Editing

- Identify whether the change belongs in `styles.py`, `constants.py`, `main_ui.py`, or a focused module under `ui_components/`.
- Check the minimum window size: `1120 x 700`.
- Check whether the target screen is a normal mode, CAD mode, porous mode, fusion mode, or dialog. These have different density and width constraints.

## Layout Safety

- Standard desktop captions use a 35 px row with an `#EFEFEF` background, regular Segoe UI 9.5 pt, a 20 px icon, and contiguous 25 px wide actions. Use the opening button's icon when the button has one. Center artwork on square, DPI-specific canvases for both the caption and the Windows taskbar. Keep the explicitly compact DoE caption heights and each window's saved placement.

- Do not restore a separate vertical command column or its reserved splitter space.
- Persist the shared `inspector_width`; ignore legacy per-mode width settings.
- Verify bottom commands and form contents fit at 1360 x 880 and 1120 x 700.

- Do not let hover, active, checked, disabled, or loading states change widget dimensions.
- Do not depend on a single viewport size. Verify at the default size and minimum size when changing layout.
- Avoid fixed widths for text-heavy labels unless the text is guaranteed short.
- Use scroll areas for long forms instead of expanding the window.
- Keep splitter defaults stable unless the task is specifically about resizing panels.
- Keep right-side preview controls independent from left form layout.

## Styling Safety

- Prefer centralized stylesheet rules for repeated widget classes.
- Avoid duplicating a stylesheet block in multiple modules.
- If a widget needs inline styling, keep it local to that component and document why in code only when the reason is not obvious.
- Use existing palette colors unless adding a clear new semantic state.
- Do not introduce a one-color theme across the whole UI.

## Text Safety

- Verify English and Turkish labels if the changed text uses localization.
- Use shortened tab labels when a full label would force navigation overflow.
- Use tooltips for technical detail instead of long visible instructions.
- Avoid UI text that describes keyboard shortcuts or implementation details unless it is part of a real command surface.

## Screenshot Coverage

Capture screenshots after UI changes:

```powershell
.\.venv\Scripts\python.exe tools\capture_ui_screenshots.py
```

The default capture set includes:

- Full main window
- Navigation/header area
- Left input panel
- Right preview panel

Across these scenarios:

- Lattice / Normal
- Lattice / Hybrid
- TPMS / Custom Field
- Porous / Stochastic Foam
- Fusion / Linear
- CAD / Region Studio
- CAD / Contacts

## Baseline Comparison

Create or update a reviewed baseline only after manually approving the screenshots:

```powershell
.\.venv\Scripts\python.exe tools\capture_ui_screenshots.py --output tests\ui_baselines
```

Compare a later run against the baseline:

```powershell
.\.venv\Scripts\python.exe tools\compare_ui_screenshots.py tests\ui_baselines D:/Temp_Test/Gitterburg_test/temp_test/test_x/gitterburg_x/ui_screenshots_x/current_x
```

Expected intentional visual changes should be reviewed by eye before updating `tests/ui_baselines`.

## Manual Review Checklist

- No clipped labels or buttons.
- No overlapping controls.
- No invisible text on colored backgrounds.
- No unexpected horizontal scrolling in forms.
- No tab row overflow at minimum size.
- Preview area still renders or shows the intended empty state.
- Dialogs open at usable sizes and do not extend off screen.
