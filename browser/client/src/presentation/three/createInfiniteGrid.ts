import * as THREE from "three";

import {
  GRID_CELL_SIZE_FACTOR,
  GRID_MAJOR_COLOR,
  GRID_MAJOR_INTERVAL,
  GRID_MAJOR_OPACITY,
  GRID_MINOR_COLOR,
  GRID_MINOR_OPACITY,
  GRID_VIEW_COVERAGE_FACTOR,
} from "../constants/uiConstants";
import { DEFAULT_GRID_VISIBLE } from "../constants/displaySettingsConstants";

export type InfiniteGrid = THREE.Mesh<THREE.PlaneGeometry, THREE.ShaderMaterial>;

/** Create a GPU-rendered engineering grid that follows the visible world plane. */
export function createInfiniteGrid(radius: number, floor: number): InfiniteGrid {
  const grid = new THREE.Mesh(new THREE.PlaneGeometry(1, 1), createGridMaterial(radius));
  grid.visible = DEFAULT_GRID_VISIBLE;
  grid.position.z = floor;
  grid.frustumCulled = false;
  grid.renderOrder = -1;
  return grid;
}

/** Keep the grid plane beneath the camera target and large enough for any zoom. */
export function updateInfiniteGrid(
  grid: InfiniteGrid,
  camera: THREE.OrthographicCamera,
  target: THREE.Vector3,
): void {
  const width = Math.abs(camera.right - camera.left) / camera.zoom;
  const height = Math.abs(camera.top - camera.bottom) / camera.zoom;
  const size = Math.max(width, height) * GRID_VIEW_COVERAGE_FACTOR;
  grid.position.set(target.x, target.y, grid.position.z);
  grid.scale.set(size, size, 1);
}

function createGridMaterial(radius: number): THREE.ShaderMaterial {
  return new THREE.ShaderMaterial({
    depthTest: true,
    depthWrite: false,
    transparent: true,
    uniforms: gridUniforms(radius),
    vertexShader: GRID_VERTEX_SHADER,
    fragmentShader: GRID_FRAGMENT_SHADER,
  });
}

function gridUniforms(radius: number): Record<string, THREE.IUniform> {
  return {
    cellSize: { value: radius * GRID_CELL_SIZE_FACTOR },
    majorInterval: { value: GRID_MAJOR_INTERVAL },
    minorColor: { value: new THREE.Color(GRID_MINOR_COLOR) },
    majorColor: { value: new THREE.Color(GRID_MAJOR_COLOR) },
    minorOpacity: { value: GRID_MINOR_OPACITY },
    majorOpacity: { value: GRID_MAJOR_OPACITY },
  };
}

const GRID_VERTEX_SHADER = `
  varying vec3 worldPosition;
  void main() {
    vec4 world = modelMatrix * vec4(position, 1.0);
    worldPosition = world.xyz;
    gl_Position = projectionMatrix * viewMatrix * world;
  }
`;

const GRID_FRAGMENT_SHADER = `
  varying vec3 worldPosition;
  uniform float cellSize;
  uniform float majorInterval;
  uniform vec3 minorColor;
  uniform vec3 majorColor;
  uniform float minorOpacity;
  uniform float majorOpacity;

  float gridLine(vec2 coordinate) {
    vec2 width = max(fwidth(coordinate), vec2(0.0001));
    vec2 distanceToLine = abs(fract(coordinate - 0.5) - 0.5) / width;
    return 1.0 - min(min(distanceToLine.x, distanceToLine.y), 1.0);
  }

  void main() {
    float minorLine = gridLine(worldPosition.xy / cellSize);
    float majorLine = gridLine(worldPosition.xy / (cellSize * majorInterval));
    float strength = max(minorLine * minorOpacity, majorLine * majorOpacity);
    vec3 color = mix(minorColor, majorColor, majorLine);
    gl_FragColor = vec4(color, strength);
  }
`;
