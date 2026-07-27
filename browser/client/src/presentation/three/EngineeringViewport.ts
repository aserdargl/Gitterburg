import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";

import type { CameraView } from "../../domain/CameraView";
import type { PreviewMesh } from "../../domain/PreviewMesh";
import type { SectionSettings } from "../../domain/SectionSettings";
import type { TextureOptions } from "../../domain/TextureOptions";
import {
  CAMERA_FRAME_SCALE,
  HIGH_QUALITY_CLEARCOAT,
  HIGH_QUALITY_EXPOSURE,
  HIGH_QUALITY_PIXEL_RATIO,
  HIGH_QUALITY_ROUGHNESS,
  MODEL_CLEARCOAT,
  MODEL_ROUGHNESS,
  RENDERER_EXPOSURE,
  STANDARD_PIXEL_RATIO,
} from "../constants/uiConstants";
import {
  DEFAULT_MESH_LINE_OPACITY,
  MAX_MESH_LINE_OPACITY,
  MIN_MESH_LINE_OPACITY,
} from "../constants/displaySettingsConstants";
import { DEFAULT_SECTION_SETTINGS, MATERIAL_CUT_COLOR } from "../constants/sectionSettingsOptions";
import { applyCameraView, rollCamera } from "./cameraViewPolicy";
import { crossSectionValues } from "./crossSectionProfile";
import { effectiveMeshLineOpacity } from "./meshLineOpacity";
import type { PreviewScene } from "./PreviewScene";
import { scalarColors, type ScalarOverlayMode, type ScalarPaletteMode } from "./scalarColorMap";
import { SectionCapController } from "./SectionCapController";
import { applyTextureDisplacement } from "./textureDisplacement";
import { type InfiniteGrid, updateInfiniteGrid } from "./createInfiniteGrid";
import { canVisuallyRefine, createVisualRefinedGeometry } from "./visualRefinedGeometry";

export interface EngineeringViewportDependencies {
  container: HTMLElement;
  renderer: THREE.WebGLRenderer;
  scene: THREE.Scene;
  camera: THREE.OrthographicCamera;
  controls: OrbitControls;
  model: THREE.Mesh<THREE.BufferGeometry, THREE.MeshPhysicalMaterial>;
  meshLines: THREE.LineSegments<THREE.BufferGeometry, THREE.LineBasicMaterial>;
  shadowFloor: THREE.Mesh<THREE.PlaneGeometry, THREE.ShadowMaterial>;
  grid: InfiniteGrid;
  axes: THREE.AxesHelper;
  radius: number;
  data: PreviewMesh;
}

export class EngineeringViewport implements PreviewScene {
  private observer: ResizeObserver | null = null;
  private readonly renderHandler = () => this.render();
  private readonly originalGeometry: THREE.BufferGeometry;
  private readonly originalBasePositions: Float32Array;
  private readonly originalBaseNormals: Float32Array;
  private readonly sectionController: SectionCapController;
  private refinedGeometry: THREE.BufferGeometry | null = null;
  private refinedBasePositions: Float32Array | null = null;
  private refinedBaseNormals: Float32Array | null = null;
  private textureOptions: TextureOptions | null = null;
  private scalarMode: ScalarOverlayMode | null = null;
  private scalarPalette: ScalarPaletteMode = "smooth";
  private sectionSettings = { ...DEFAULT_SECTION_SETTINGS };
  private meshLineOpacity = DEFAULT_MESH_LINE_OPACITY;
  private materialColor = new THREE.Color();

  public constructor(private readonly dependencies: EngineeringViewportDependencies) {
    this.dependencies.controls.addEventListener("change", this.renderHandler);
    this.originalGeometry = dependencies.model.geometry;
    this.originalBasePositions = geometryAttribute(this.originalGeometry, "position");
    this.originalBaseNormals = geometryAttribute(this.originalGeometry, "normal");
    this.materialColor.copy(dependencies.model.material.color);
    this.sectionController = new SectionCapController(
      dependencies.renderer, dependencies.scene, dependencies.model, dependencies.radius, dependencies.data,
    );
    this.applyMeshLineOpacity();
  }

  /** Observe viewport size changes without changing the surrounding layout. */
  public observeSize(): void {
    this.observer = new ResizeObserver(() => this.resize());
    this.observer.observe(this.dependencies.container);
  }

  /** Select a canonical engineering camera direction. */
  public setView(view: CameraView): void {
    const { camera, controls, radius } = this.dependencies;
    applyCameraView(camera, controls.target, view, radius * 4);
    controls.update();
    this.render();
  }

  /** Roll the current camera without rotating the generated model. */
  public roll(degrees: number): void {
    rollCamera(this.dependencies.camera, this.dependencies.controls.target, degrees);
    this.dependencies.controls.update();
    this.render();
  }

  /** Restore the desktop-compatible orthographic isometric view. */
  public resetView(): void {
    this.dependencies.camera.zoom = 1;
    this.setView("iso");
  }

  /** Show or hide the XY engineering grid. */
  public setGridVisible(visible: boolean): void {
    this.dependencies.grid.visible = visible;
    this.render();
  }

  /** Show or hide the world-axis indicator. */
  public setAxesVisible(visible: boolean): void {
    this.dependencies.axes.visible = visible;
    this.render();
  }

  /** Show or hide preview-only triangle edges. */
  public setWireframe(visible: boolean): void {
    this.dependencies.meshLines.visible = visible;
    this.render();
  }

  /** Change preview mesh-line color independently from the solid material. */
  public setMeshLineColor(color: string): void {
    this.dependencies.meshLines.material.color.set(color);
    this.render();
  }

  /** Change preview mesh-line opacity using the desktop percentage scale. */
  public setMeshLineOpacity(opacity: number): void {
    this.meshLineOpacity = THREE.MathUtils.clamp(opacity, MIN_MESH_LINE_OPACITY, MAX_MESH_LINE_OPACITY);
    this.applyMeshLineOpacity();
    this.render();
  }

  /** Change the preview material color without rebuilding geometry. */
  public setMaterialColor(color: string): void {
    this.materialColor.set(color);
    if (this.sectionSettings.cutColor === MATERIAL_CUT_COLOR) this.sectionController.setColor(color);
    if (this.scalarMode) { this.render(); return; }
    this.dependencies.model.material.color.set(color);
    this.render();
  }

  /** Show one real scalar diagnostic on the current surface. */
  public setScalarOverlay(mode: ScalarOverlayMode | null): void {
    this.scalarMode = mode;
    const geometry = this.dependencies.model.geometry;
    if (!mode) return this.clearScalarOverlay();
    const values = mode === "csa" ? crossSectionValues(geometry) : scalarAttribute(geometry, mode);
    geometry.setAttribute("color", new THREE.Float32BufferAttribute(scalarColors(values, mode, this.scalarPalette), 3));
    this.dependencies.model.material.vertexColors = true;
    this.dependencies.model.material.color.set(0xffffff);
    this.dependencies.model.material.needsUpdate = true;
    this.render();
  }

  /** Change the active scalar color mapping without rebuilding geometry. */
  public setScalarPalette(mode: ScalarPaletteMode): void {
    this.scalarPalette = mode;
    if (this.scalarMode) this.setScalarOverlay(this.scalarMode);
  }

  /** Apply the live axis, position, cap, and color section settings. */
  public setSectionSettings(settings: SectionSettings): void {
    this.sectionSettings = { ...settings };
    this.sectionController.configure(settings, this.materialColor);
    this.updateSection();
  }

  /** Toggle the browser high-quality lighting and sampling preset. */
  public setHighQuality(visible: boolean): void {
    const { renderer, model } = this.dependencies;
    const ratio = visible ? HIGH_QUALITY_PIXEL_RATIO : STANDARD_PIXEL_RATIO;
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, ratio));
    renderer.toneMappingExposure = visible ? HIGH_QUALITY_EXPOSURE : RENDERER_EXPOSURE;
    model.material.roughness = visible ? HIGH_QUALITY_ROUGHNESS : MODEL_ROUGHNESS;
    model.material.clearcoat = visible ? HIGH_QUALITY_CLEARCOAT : MODEL_CLEARCOAT;
    this.resize();
  }

  /** Swap only the rendered geometry for one bounded smoothing pass. */
  public setVisualRefinement(visible: boolean): void {
    if (visible && !canVisuallyRefine(this.dependencies.data)) return;
    const geometry = visible ? this.visualGeometry() : this.originalGeometry;
    this.dependencies.model.geometry = geometry;
    this.sectionController.setGeometry(geometry);
    this.refreshMeshLines();
    if (this.scalarMode) this.setScalarOverlay(this.scalarMode);
    else this.render();
  }

  /** Apply Texture displacement immediately to the current browser mesh. */
  public applyTexture(options: TextureOptions | null): void {
    this.textureOptions = options;
    applyTextureDisplacement(this.originalGeometry, this.originalBasePositions, this.originalBaseNormals, options);
    if (this.refinedGeometry) this.applyRefinedTexture(options);
    this.refreshMeshLines();
    this.render();
  }

  /** Capture the current WebGL viewport as a PNG data URL. */
  public capturePng(): string {
    this.render();
    return this.dependencies.renderer.domElement.toDataURL("image/png");
  }

  /** Release browser event handlers and GPU resources. */
  public dispose(): void {
    this.observer?.disconnect();
    this.dependencies.controls.removeEventListener("change", this.renderHandler);
    this.dependencies.controls.dispose();
    this.originalGeometry.dispose();
    this.refinedGeometry?.dispose();
    this.dependencies.model.material.dispose();
    this.dependencies.meshLines.geometry.dispose();
    this.dependencies.meshLines.material.dispose();
    this.dependencies.grid.geometry.dispose();
    this.dependencies.grid.material.dispose();
    this.dependencies.shadowFloor.geometry.dispose();
    this.dependencies.shadowFloor.material.dispose();
    this.sectionController.dispose();
    this.dependencies.renderer.dispose();
  }

  private resize(): void {
    const { container, renderer, camera, radius } = this.dependencies;
    renderer.setSize(container.clientWidth, container.clientHeight);
    setCameraFrame(camera, container, radius);
    this.render();
  }

  private render(): void {
    const { renderer, scene, camera, controls, grid } = this.dependencies;
    updateInfiniteGrid(grid, camera, controls.target);
    renderer.render(scene, camera);
  }

  private clearScalarOverlay(): void {
    this.dependencies.model.geometry.deleteAttribute("color");
    this.dependencies.model.material.vertexColors = false;
    this.dependencies.model.material.color.copy(this.materialColor);
    this.dependencies.model.material.needsUpdate = true;
    this.render();
  }

  private updateSection(): void {
    const material = this.dependencies.model.material;
    material.clippingPlanes = this.sectionController.clippingPlanes(this.sectionSettings.enabled);
    material.needsUpdate = true;
    this.sectionController.setVisible(this.sectionSettings.enabled, this.sectionSettings.cap);
    this.render();
  }

  private refreshMeshLines(): void {
    this.dependencies.meshLines.geometry.dispose();
    this.dependencies.meshLines.geometry = new THREE.WireframeGeometry(this.dependencies.model.geometry);
    this.applyMeshLineOpacity();
  }

  private visualGeometry(): THREE.BufferGeometry {
    if (!this.refinedGeometry) this.createRefinedGeometry();
    return this.refinedGeometry ?? this.originalGeometry;
  }

  private createRefinedGeometry(): void {
    this.refinedGeometry = createVisualRefinedGeometry(this.dependencies.data);
    this.refinedBasePositions = geometryAttribute(this.refinedGeometry, "position");
    this.refinedBaseNormals = geometryAttribute(this.refinedGeometry, "normal");
    this.applyRefinedTexture(this.textureOptions);
  }

  private applyRefinedTexture(options: TextureOptions | null): void {
    if (!this.refinedGeometry || !this.refinedBasePositions || !this.refinedBaseNormals) return;
    applyTextureDisplacement(this.refinedGeometry, this.refinedBasePositions, this.refinedBaseNormals, options);
  }

  private applyMeshLineOpacity(): void {
    this.dependencies.meshLines.material.opacity = effectiveMeshLineOpacity(
      this.meshLineOpacity,
      this.dependencies.model.geometry,
    );
  }
}

function geometryAttribute(geometry: THREE.BufferGeometry, name: string): Float32Array {
  return Float32Array.from(geometry.getAttribute(name).array);
}

function scalarAttribute(geometry: THREE.BufferGeometry, mode: "gradient" | "field"): ArrayLike<number> {
  const name = mode === "gradient" ? "gradientScalar" : "fieldScalar";
  const attribute = geometry.getAttribute(name);
  return attribute?.array ?? new Float32Array(geometry.getAttribute("position").count);
}

export function setCameraFrame(
  camera: THREE.OrthographicCamera,
  container: HTMLElement,
  radius: number,
): void {
  const aspect = container.clientWidth / Math.max(container.clientHeight, 1);
  const halfHeight = radius * CAMERA_FRAME_SCALE;
  camera.left = -halfHeight * aspect;
  camera.right = halfHeight * aspect;
  camera.top = halfHeight;
  camera.bottom = -halfHeight;
  camera.updateProjectionMatrix();
}
