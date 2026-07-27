import * as THREE from "three";

import {
  GRID_FLOOR_OFFSET,
  SHADOW_FLOOR_SIZE_FACTOR,
  SHADOW_OPACITY,
} from "../constants/uiConstants";

/** Create a transparent receiver that anchors the solid model to the grid. */
export function createShadowFloor(
  radius: number,
  floor: number,
): THREE.Mesh<THREE.PlaneGeometry, THREE.ShadowMaterial> {
  const size = radius * SHADOW_FLOOR_SIZE_FACTOR;
  const geometry = new THREE.PlaneGeometry(size, size);
  const material = new THREE.ShadowMaterial({ opacity: SHADOW_OPACITY });
  const shadowFloor = new THREE.Mesh(geometry, material);
  shadowFloor.position.z = floor - radius * GRID_FLOOR_OFFSET;
  shadowFloor.receiveShadow = true;
  return shadowFloor;
}
