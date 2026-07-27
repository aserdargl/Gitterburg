import * as THREE from "three";

import { DEFAULT_MESH_LINE_COLOR, DEFAULT_MESH_LINE_OPACITY } from "../constants/displaySettingsConstants";

/** Create independently styled triangle lines without hiding solid faces. */
export function createMeshLineOverlay(
  geometry: THREE.BufferGeometry,
): THREE.LineSegments<THREE.BufferGeometry, THREE.LineBasicMaterial> {
  const material = new THREE.LineBasicMaterial({
    color: DEFAULT_MESH_LINE_COLOR,
    opacity: DEFAULT_MESH_LINE_OPACITY / 100,
    transparent: true,
  });
  const overlay = new THREE.LineSegments(new THREE.WireframeGeometry(geometry), material);
  overlay.renderOrder = 1;
  overlay.visible = false;
  return overlay;
}
