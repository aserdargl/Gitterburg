import * as THREE from "three";

const GRADIENT_COLORS = ["#3b7d23", "#d5c739", "#ef8b2c", "#c9362b"];
const FIELD_COLORS = ["#244bdb", "#21b9d4", "#3ca35c", "#e4d43c", "#ed7d25", "#c82f2f"];
const CSA_COLORS = ["#173f8f", "#2e8bc0", "#83c5be", "#f4d35e", "#ee964b"];
const THERMAL_COLORS = ["#2446a6", "#3f8fc5", "#d9d06a", "#e9862a", "#c62828"];

export type ScalarOverlayMode = "gradient" | "csa" | "field";
export type ScalarPaletteMode = "smooth" | "sharp" | "thermal";

/** Convert scalar samples to normalized per-vertex RGB values. */
export function scalarColors(values: ArrayLike<number>, mode: ScalarOverlayMode, paletteMode: ScalarPaletteMode): Float32Array {
  const [minimum, maximum] = scalarRange(values);
  const span = Math.max(maximum - minimum, Number.EPSILON);
  const result = new Float32Array(values.length * 3);
  const colors = scalarPaletteColors(mode, paletteMode);
  for (let index = 0; index < values.length; index += 1) {
    result.set(samplePalette((values[index] - minimum) / span, colors, paletteMode), index * 3);
  }
  return result;
}

function scalarRange(values: ArrayLike<number>): [number, number] {
  let minimum = Number.POSITIVE_INFINITY;
  let maximum = Number.NEGATIVE_INFINITY;
  Array.from(values).forEach(value => {
    if (Number.isFinite(value)) { minimum = Math.min(minimum, value); maximum = Math.max(maximum, value); }
  });
  return Number.isFinite(minimum) ? [minimum, maximum] : [0, 1];
}

/** Return the visible color sequence for a scalar overlay. */
export function scalarPaletteColors(mode: ScalarOverlayMode, paletteMode: ScalarPaletteMode): readonly string[] {
  if (paletteMode === "thermal" && mode !== "field") return THERMAL_COLORS;
  if (mode === "field") return FIELD_COLORS;
  return mode === "csa" ? CSA_COLORS : GRADIENT_COLORS;
}

function samplePalette(value: number, colors: readonly string[], paletteMode: ScalarPaletteMode): number[] {
  const scaled = THREE.MathUtils.clamp(value, 0, 1) * (colors.length - 1);
  const index = Math.min(Math.floor(scaled), colors.length - 2);
  const fraction = paletteMode === "sharp" ? 0 : scaled - index;
  const color = new THREE.Color(colors[index]).lerp(new THREE.Color(colors[index + 1]), fraction);
  return [color.r, color.g, color.b];
}
