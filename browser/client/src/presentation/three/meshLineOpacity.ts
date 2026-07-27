import * as THREE from "three";

import {
  MAX_MESH_LINE_OPACITY,
  MESH_LINE_REFERENCE_TRIANGLE_COUNT,
  MIN_MESH_LINE_OPACITY,
} from "../constants/displaySettingsConstants";

/** Return a face-density-aware opacity that preserves solid surface shading. */
export function effectiveMeshLineOpacity(
  requestedPercent: number,
  geometry: THREE.BufferGeometry,
): number {
  const bounded = THREE.MathUtils.clamp(
    requestedPercent,
    MIN_MESH_LINE_OPACITY,
    MAX_MESH_LINE_OPACITY,
  );
  const densityFactor = THREE.MathUtils.clamp(
    MESH_LINE_REFERENCE_TRIANGLE_COUNT / triangleCount(geometry),
    0,
    1,
  );
  return (bounded / MAX_MESH_LINE_OPACITY) * densityFactor;
}

function triangleCount(geometry: THREE.BufferGeometry): number {
  const elementCount = geometry.index?.count ?? geometry.getAttribute("position").count;
  return Math.max(elementCount / 3, 1);
}
