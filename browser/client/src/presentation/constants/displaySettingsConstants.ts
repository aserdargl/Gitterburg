import type { ScalarPaletteMode } from "../three/scalarColorMap";

export const DEFAULT_MESH_LINE_COLOR = "#263238";
export const DEFAULT_MESH_LINE_OPACITY = 72;
export const DEFAULT_GRID_VISIBLE = false;
export const DEFAULT_AXES_VISIBLE = false;
export const MIN_MESH_LINE_OPACITY = 0;
export const MAX_MESH_LINE_OPACITY = 100;
export const MESH_LINE_REFERENCE_TRIANGLE_COUNT = 12_000;
export const DISPLAY_MENU_GAP = 8;
export const DISPLAY_MENU_HEIGHT = 190;
export const DISPLAY_MENU_VIEWPORT_MARGIN = 8;

export const SCALAR_PALETTE_OPTIONS: ReadonlyArray<{
  value: ScalarPaletteMode;
  label: string;
}> = [
  { value: "smooth", label: "Smooth" },
  { value: "sharp", label: "Stepped" },
  { value: "thermal", label: "Thermal" },
];
