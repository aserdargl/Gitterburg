# Design QA

## Right-side controls restored at user request

- Supersedes the popup-camera arrangement in the review below. View, Axes, and Display use the previous vertical group construction, paired camera buttons, rotation arrows, camera icons, and direct display controls.
- Bottom command bar and simplified inspector remain in place.
- Removed the replacement viewport-toolbar module, popup constants, translation path, and screenshot-only popup option.
- Evidence: `artifacts/ui_screenshots/right_restored/lattice_normal__full.png` (1360 x 880, real BCC generation) and `artifacts/ui_screenshots/right_restored_minimum` (1120 x 700, Normal and FDM).
- Verification: 73 focused tests passed; default and minimum Normal screenshots inspected; the right controls scroll vertically when the minimum height requires it. No screenshot baseline exists.
- Current result: passed.

## Approved bottom-command workbench - 2026-09-14

This review supersedes the earlier layout review preserved below.

- Approved source: `artifacts/ui_design/approved_mockup.png` (1559 x 1009).
- Native implementation: `artifacts/ui_screenshots/approved_model_live/lattice_normal__full.png` (1360 x 880), with a real generated BCC model.
- Default-size coverage: `C:/test/test_gitterburg/test_assets/legacy_validation_archives/repository_ui_captures/current` (20 scenarios, 80 component captures).
- Minimum-size coverage: `artifacts/ui_screenshots/current_minimum` (20 scenarios at 1120 x 700).
- Popup checks: `artifacts/ui_screenshots/display_menu` and `artifacts/ui_screenshots/turkish_minimum`.
- Structure and spacing: passed. Two content panes, inspector at the left edge, shared bottom command row, and compact camera controls above the preview.
- Visual review: generated Normal, default Nested, minimum Normal/Nested/FDM, Display popup, and Turkish Axes popup inspected directly.
- Expected differences: native scientific fields and edition-specific routes remain available; the model is actual generated geometry rather than the illustration. Additional camera options live in View. This is not a pixel-identical raster recreation.
- Interaction checks: actual Qt connections for preview/generation, camera, feature history, output controls, conditional mesh options, translations, keyboard section toggles, and mode changes passed.
- Regression fixes: removed the vertical column construction and old per-mode width restoration; fixed Fusion/Nested horizontal overflow through shared form builders. Collapsing groups preserves conditional field visibility.
- Evidence correction: screen-coordinate desktop captures were rejected after capturing another foreground application. The harness now captures the application widget and its actual VTK framebuffer directly, plus application popup widgets.
- Verification: 381 tests passed (`artifacts/workbench_regression.txt`); Python compilation and `git diff --check` passed. One environment warning reports CUDA_PATH detection; no test failed.
- Final popup refinement: viewport menus stay inside the window's right edge. The Turkish minimum-size capture was inspected again and 35 workbench tests passed after this change (`artifacts/popup_regression.txt`).
- No `tests/ui_baselines` directory exists, so no baseline pixel-diff result is claimed. Scientific correctness across every generation mode was not retested by this UI task.

Current design review final result: passed.

## Historical review

## Reference and implementation

- Source: `C:\Users\Ahmet Serdar\.codex\generated_images\01a04394-6d91-7673-ad18-b87793de59b4\exec-784607b2-0ee9-445c-9fd4-0fb45d8dbf27.png`
- Implementation: `D:\MySoftware\Gitterburg\artifacts\ui_screenshots\design_qa_generated\lattice_normal__full.png`
- Full comparison: `D:\MySoftware\Gitterburg\artifacts\ui_screenshots\design_qa_generated\comparison_full.png`
- Focused left-workbench comparison: `D:\MySoftware\Gitterburg\artifacts\ui_screenshots\design_qa_generated\comparison_focus_left.png`
- Material folders and moved controls: `D:\MySoftware\Gitterburg\artifacts\ui_screenshots\material_tabs_roundtrip\lattice_normal__left_panel.png`
- Minimum-size workbench: `D:\MySoftware\Gitterburg\artifacts\ui_screenshots\material_tabs_minimum\lattice_normal__full.png`
- State: Lattice / Normal, generated BCC direct representation, Add Feature menu open.
- Viewport: implementation 1440 x 1024 physical pixels at Qt scale factor 1. The 1487 x 1058 source was normalized to 1440 x 1024 for comparison.

## Fidelity surfaces

1. Content structure: passed. Feature Tree, contextual Properties, wide 3D viewport, right-side view controls, and persistent actions match the selected workbench structure.
2. Geometry and spacing: passed. The left workbench is approximately 550 px, the Add Feature control sits directly below the bounded tree, and the viewport keeps the dominant width at both reference and minimum window sizes.
3. Typography and visual language: passed. Controls use compact Windows-like borders, low radius, restrained color, and stable button geometry.
4. Content fidelity: passed. All edition-available feature routes are exposed through Add Feature groups and retain the existing property pages.
5. States and interactions: passed. Add, select, remove, persistence restore, Generate, Fit, camera directions, Export, and two independent Material tabs were exercised. Model, input, material, and camera state survive the tab round trip.

## Comparison history

- P1: the first comparison had an empty viewport. Fixed by adding real generation support to the screenshot harness and capturing a generated BCC model.
- P2: Add Feature was anchored at the bottom of the pane and opened upward. Fixed by bounding the tree and placing the command immediately under it.
- P2: the generated model filled and clipped the viewport. Fixed through the shared Fit command with a defined framing margin.
- P2: popup capture could include another Windows application on multi-monitor desktops. Fixed in the screenshot harness by selecting the largest screen and keeping the capture window above other applications.
- P1: the Properties footer produced a visibility/size-hint feedback loop. Mesh controls now belong to Feature Tree, status actions have fixed geometry, and the Properties stack no longer depends on the mesh dock size hint.
- P1: decorative document tabs were replaced by real Material workspaces with independent model, form, appearance, and camera snapshots.

## Verification

- Focused UI and startup suite: 123 passed.
- Live stability verifier: passed with one idle geometry state, one generation geometry state, two distinct models, and a successful first-material round trip.
- Python compile check: passed.
- `git diff --check`: passed; only existing CRLF normalization warnings were reported.
- Minimum-size screenshots: passed manual inspection.

final result: passed
