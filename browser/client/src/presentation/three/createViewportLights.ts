import * as THREE from "three";

import {
  AMBIENT_LIGHT_INTENSITY,
  FILL_LIGHT_COLOR,
  FILL_LIGHT_INTENSITY,
  HEMISPHERE_GROUND_COLOR,
  HEMISPHERE_SKY_COLOR,
  KEY_LIGHT_COLOR,
  KEY_LIGHT_INTENSITY,
  RIM_LIGHT_COLOR,
  RIM_LIGHT_INTENSITY,
  SHADOW_MAP_SIZE,
} from "../constants/uiConstants";

/** Create balanced engineering lights that reveal solid depth and cavities. */
export function createViewportLights(): THREE.Light[] {
  const ambient = new THREE.HemisphereLight(
    HEMISPHERE_SKY_COLOR,
    HEMISPHERE_GROUND_COLOR,
    AMBIENT_LIGHT_INTENSITY,
  );
  const key = directionalLight(KEY_LIGHT_COLOR, KEY_LIGHT_INTENSITY, [6, 8, 10], true);
  const fill = directionalLight(FILL_LIGHT_COLOR, FILL_LIGHT_INTENSITY, [-8, -4, 5]);
  const rim = directionalLight(RIM_LIGHT_COLOR, RIM_LIGHT_INTENSITY, [2, -7, 8]);
  return [ambient, key, fill, rim];
}

function directionalLight(
  color: THREE.ColorRepresentation,
  intensity: number,
  position: [number, number, number],
  castsShadow = false,
): THREE.DirectionalLight {
  const light = new THREE.DirectionalLight(color, intensity);
  light.position.set(...position);
  light.castShadow = castsShadow;
  light.shadow.mapSize.set(SHADOW_MAP_SIZE, SHADOW_MAP_SIZE);
  return light;
}
