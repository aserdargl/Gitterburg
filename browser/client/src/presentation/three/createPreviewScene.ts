import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";

import type { PreviewMesh } from "../../domain/PreviewMesh";
import {
  AXES_POSITION_FACTOR,
  AXES_SIZE_FACTOR,
  CAMERA_FAR,
  CAMERA_NEAR,
  GRID_FLOOR_OFFSET,
  RENDERER_EXPOSURE,
  STANDARD_PIXEL_RATIO,
  VIEWPORT_BACKGROUND,
} from "../constants/uiConstants";
import { createShadowFloor } from "./createShadowFloor";
import { createInfiniteGrid } from "./createInfiniteGrid";
import { createMeshLineOverlay } from "./createMeshLineOverlay";
import { createPreviewGeometry } from "./createPreviewGeometry";
import { createSolidMaterial } from "./createSolidMaterial";
import { createViewportLights } from "./createViewportLights";
import { EngineeringViewport, setCameraFrame } from "./EngineeringViewport";
import type { PreviewScene } from "./PreviewScene";

/** Mount an interactive Three.js mesh scene into a viewport element. */
export function createPreviewScene(container: HTMLElement, data: PreviewMesh): PreviewScene {
  const renderer = createRenderer(container);
  const model = createModel(data);
  const meshLines = createMeshLineOverlay(model.geometry);
  model.add(meshLines);
  const bounds = centerModel(model);
  const scene = createScene();
  const camera = createCamera(container, bounds.radius);
  const controls = createControls(camera, renderer);
  const grid = createInfiniteGrid(bounds.radius, bounds.floor - bounds.radius * GRID_FLOOR_OFFSET);
  const axes = createAxes(bounds.radius, bounds.floor);
  const shadowFloor = createShadowFloor(bounds.radius, bounds.floor);
  scene.add(model, shadowFloor, grid, axes, ...createViewportLights());
  const viewport = new EngineeringViewport({ container, renderer, scene, camera, controls, model, meshLines, shadowFloor, grid, axes, radius: bounds.radius, data });
  viewport.observeSize();
  viewport.resetView();
  return viewport;
}

function createRenderer(container: HTMLElement): THREE.WebGLRenderer {
  const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: false, stencil: true });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, STANDARD_PIXEL_RATIO));
  renderer.setSize(container.clientWidth, container.clientHeight);
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = RENDERER_EXPOSURE;
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFShadowMap;
  container.replaceChildren(renderer.domElement);
  return renderer;
}

function createScene(): THREE.Scene {
  const scene = new THREE.Scene();
  scene.background = new THREE.Color(VIEWPORT_BACKGROUND);
  return scene;
}

function createCamera(container: HTMLElement, radius: number): THREE.OrthographicCamera {
  const camera = new THREE.OrthographicCamera(-1, 1, 1, -1, CAMERA_NEAR, CAMERA_FAR);
  camera.up.set(0, 0, 1);
  setCameraFrame(camera, container, radius);
  return camera;
}

function createModel(data: PreviewMesh): THREE.Mesh<THREE.BufferGeometry, THREE.MeshPhysicalMaterial> {
  const geometry = createPreviewGeometry(data);
  const model = new THREE.Mesh(geometry, createSolidMaterial());
  model.castShadow = true;
  return model;
}

function createAxes(radius: number, floor: number): THREE.AxesHelper {
  const axes = new THREE.AxesHelper(radius * AXES_SIZE_FACTOR);
  axes.position.set(-radius * AXES_POSITION_FACTOR, -radius * AXES_POSITION_FACTOR, floor);
  return axes;
}

function centerModel(model: THREE.Mesh<THREE.BufferGeometry, THREE.MeshPhysicalMaterial>): { radius: number; floor: number } {
  model.geometry.computeBoundingBox();
  model.geometry.computeBoundingSphere();
  const sphere = model.geometry.boundingSphere;
  const box = model.geometry.boundingBox;
  if (!sphere || !box) return { radius: 1, floor: -1 };
  model.position.sub(sphere.center);
  return { radius: Math.max(sphere.radius, 1), floor: box.min.z - sphere.center.z };
}

function createControls(camera: THREE.OrthographicCamera, renderer: THREE.WebGLRenderer): OrbitControls {
  const controls = new OrbitControls(camera, renderer.domElement);
  controls.enableDamping = false;
  controls.enablePan = true;
  controls.enableRotate = true;
  controls.enableZoom = true;
  controls.screenSpacePanning = true;
  controls.target.set(0, 0, 0);
  return controls;
}
