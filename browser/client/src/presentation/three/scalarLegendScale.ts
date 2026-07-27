import * as THREE from "three";

import type { PreviewMesh } from "../../domain/PreviewMesh";
import type { ScalarLegendPrecision } from "../../domain/ScalarLegendPrecision";
import { crossSectionValues } from "./crossSectionProfile";
import type { ScalarOverlayMode } from "./scalarColorMap";
import { formatScalarLabel } from "./scalarLegendLabel";

const LEGEND_TICK_COUNT = 5;
const CONSTANT_VALUE_POSITION = 50;

export interface ScalarLegendTick {
  label: string;
  position: number;
}

/** Build numeric ruler ticks from the active scalar's real data range. */
export function scalarLegendTicks(
  mesh: PreviewMesh,
  mode: ScalarOverlayMode,
  precision: ScalarLegendPrecision,
): ScalarLegendTick[] {
  const [minimum, maximum] = finiteRange(scalarValues(mesh, mode));
  if (minimum === maximum) return [{ label: formatScalarLabel(minimum, precision), position: CONSTANT_VALUE_POSITION }];
  return uniqueTicks(Array.from(
    { length: LEGEND_TICK_COUNT },
    (_, index) => tickAt(index, minimum, maximum, precision),
  ));
}

function scalarValues(mesh: PreviewMesh, mode: ScalarOverlayMode): ArrayLike<number> {
  if (mode === "gradient") return mesh.gradientValues;
  if (mode === "field") return mesh.fieldValues;
  return csaValues(mesh);
}

function csaValues(mesh: PreviewMesh): Float32Array {
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute("position", new THREE.Float32BufferAttribute(mesh.vertices, 3));
  const index = mesh.indices instanceof Uint32Array
    ? new THREE.BufferAttribute(mesh.indices, 1)
    : mesh.indices;
  geometry.setIndex(index);
  const values = crossSectionValues(geometry);
  geometry.dispose();
  return values;
}

function finiteRange(values: ArrayLike<number>): [number, number] {
  let minimum = Number.POSITIVE_INFINITY;
  let maximum = Number.NEGATIVE_INFINITY;
  for (let index = 0; index < values.length; index += 1) {
    const value = values[index];
    if (!Number.isFinite(value)) continue;
    minimum = Math.min(minimum, value);
    maximum = Math.max(maximum, value);
  }
  return Number.isFinite(minimum) ? [minimum, maximum] : [0, 0];
}

function tickAt(
  index: number,
  minimum: number,
  maximum: number,
  precision: ScalarLegendPrecision,
): ScalarLegendTick {
  const position = (index / (LEGEND_TICK_COUNT - 1)) * 100;
  const value = THREE.MathUtils.lerp(minimum, maximum, index / (LEGEND_TICK_COUNT - 1));
  return { label: formatScalarLabel(value, precision), position };
}

function uniqueTicks(ticks: ScalarLegendTick[]): ScalarLegendTick[] {
  const unique = new Map<string, ScalarLegendTick>();
  ticks.forEach(tick => unique.set(tick.label, tick));
  const result = Array.from(unique.values());
  if (result.length !== 1) return result;
  return [{ ...result[0], position: CONSTANT_VALUE_POSITION }];
}
