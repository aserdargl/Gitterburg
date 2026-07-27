import * as THREE from "three";

import {
  MODEL_CLEARCOAT,
  MODEL_CLEARCOAT_ROUGHNESS,
  MODEL_COLOR,
  MODEL_METALNESS,
  MODEL_ROUGHNESS,
} from "../constants/uiConstants";

/** Create the shared opaque material used for closed solid previews. */
export function createSolidMaterial(): THREE.MeshPhysicalMaterial {
  return new THREE.MeshPhysicalMaterial({
    clearcoat: MODEL_CLEARCOAT,
    clearcoatRoughness: MODEL_CLEARCOAT_ROUGHNESS,
    color: MODEL_COLOR,
    depthTest: true,
    depthWrite: true,
    metalness: MODEL_METALNESS,
    opacity: 1,
    roughness: MODEL_ROUGHNESS,
    side: THREE.FrontSide,
    transparent: false,
  });
}
