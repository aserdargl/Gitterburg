# Design QA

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
