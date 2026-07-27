import * as THREE from "three";

import type { CameraView } from "../../domain/CameraView";

const VIEW_DIRECTIONS: Record<CameraView, THREE.Vector3> = {
  front: new THREE.Vector3(0, 1, 0),
  back: new THREE.Vector3(0, -1, 0),
  right: new THREE.Vector3(1, 0, 0),
  left: new THREE.Vector3(-1, 0, 0),
  top: new THREE.Vector3(0, 0, 1),
  bottom: new THREE.Vector3(0, 0, -1),
  iso: new THREE.Vector3(1, 1, 1),
};

/** Position an orthographic camera using the desktop application's view policy. */
export function applyCameraView(
  camera: THREE.OrthographicCamera,
  target: THREE.Vector3,
  view: CameraView,
  distance: number,
): void {
  const direction = VIEW_DIRECTIONS[view].clone().normalize();
  camera.position.copy(target).addScaledVector(direction, distance);
  camera.up.copy(viewUp(view));
  camera.lookAt(target);
  camera.updateProjectionMatrix();
}

/** Roll the current view around its line of sight. */
export function rollCamera(camera: THREE.OrthographicCamera, target: THREE.Vector3, degrees: number): void {
  const axis = target.clone().sub(camera.position).normalize();
  camera.up.applyAxisAngle(axis, THREE.MathUtils.degToRad(degrees));
  camera.lookAt(target);
  camera.updateProjectionMatrix();
}

function viewUp(view: CameraView): THREE.Vector3 {
  if (view === "top") return new THREE.Vector3(0, -1, 0);
  if (view === "bottom") return new THREE.Vector3(0, 1, 0);
  return new THREE.Vector3(0, 0, 1);
}
