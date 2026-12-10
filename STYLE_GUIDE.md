# Gitterburg Style Guide

This guide keeps the desktop UI visually stable across incremental changes.

## Visual Direction

- The app is a technical CAD/lattice tool. Prioritize dense, readable controls over decorative layout.
- Screens should feel like an engineering workstation: clear sections, predictable controls, restrained color.
- Avoid marketing-style hero layouts, oversized text, decorative cards, or background effects inside the app.

## Color System

Primary shared colors live in `constants.py`:

- Main background: `C_BG_MAIN`
- Soft background: `C_BG_SOFT`
- Panel background: `C_BG_PANEL`
- Borders: `C_BORDER`
- Action colors: `C_BTN_GREEN`, `C_BTN_BEIGE`, `C_BTN_RED`, `C_BTN_BLUE`
- Model color: `MODEL_COLOR`

Use these first. Add new colors only when the existing palette cannot express a clear state.

## Layout

- Use a two-pane workbench: inspector at the left edge, preview on the right.
- Keep feature, mesh, and generation actions in the shared bottom command bar.
- Place Auto Mesh and its settings immediately after Format in the bottom command bar.
- Start the bottom bar at the left with the primary action, Export, Format, and Auto Mesh.
- Keep each command in the same slot when switching workspaces. Hidden controls leave their slots open. Put the CAD Mesh button after the shared controls.
- Keep the resource readout and Chunked Mode together at the right edge.
- Keep Send to RustMech in the Export menu.
- Place the orientation cube above the View, Display, and Render groups in the shared right column. Keep the framed column available in every workspace.
- Use the shared inspector width (385 px default); group detailed fields in collapsible sections.

- Main window default: `1360 x 880`.
- Minimum window: `1120 x 700`.
- Main margins are compact: 8-10 px is the normal outer rhythm.
- Panel spacing is compact: 6-8 px for related controls.
- Repeated controls should keep fixed heights where the app already does so.
- Do not nest visual cards inside other visual cards.

## Panels

- `QFrame#PanelFrame` and `QGroupBox` are the default framed containers.
- Use panels for meaningful groups, not for every row.
- Default panel border should remain subtle and tied to `C_BORDER`.
- Keep panel radius consistent with the surrounding component. Existing major panels use larger radius; navigation bars use smaller radius.

## Navigation

- Main tabs use fixed dimensions from `ui_components/navigation.py`.
- Sub-tabs may use content-based minimum width, but must not resize during hover or active states.
- Long labels should be shortened through display labels, not by making the whole bar unstable.
- Navigation colors should remain defined in `DEFAULT_MAIN_TAB_COLORS` or theme values.

## Forms

- Form fields should use the global control styles in `main_ui.py` and `styles.py`.
- Comboboxes are fixed-size in the current app. New comboboxes should match that behavior unless the screen explicitly needs a wider selector.
- Numeric inputs should align with nearby unit labels and sliders.
- Disable mouse-wheel value changes on scrollable forms by using existing no-scroll widgets where appropriate.

## Buttons

- Use fixed heights for normal buttons, matching current app behavior.
- Primary actions use green/blue. Destructive or reset actions use red only when the action is clearly destructive or clearing state.
- Hover and pressed states must not change size, padding, or layout.

## Text

- Keep all left-inspector text at a minimum of 10 pt, including labels, fields, buttons, popup lists, and section headers. Preserve larger sizes and size compact rows to avoid clipping.
- Use concise labels.
- Prefer section headings over explanatory paragraphs inside the app.
- Text must not overlap neighboring controls at the minimum window size.
- For long scientific names, prefer abbreviated display names plus tooltips.

## Viewport

- The right-side preview is the primary visual workspace.
- Keep camera controls, scale indicators, and preview hints visible without covering form controls.
- Empty preview states should remain calm and informative, without changing the right panel size.

