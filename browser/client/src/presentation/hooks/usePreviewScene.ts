import { useEffect, useRef, useState } from "react";

import type { PreviewMesh } from "../../domain/PreviewMesh";
import type { SectionSettings } from "../../domain/SectionSettings";
import type { TextureOptions } from "../../domain/TextureOptions";
import { DEFAULT_SECTION_SETTINGS } from "../constants/sectionSettingsOptions";
import { MODEL_COLOR } from "../constants/uiConstants";
import {
  DEFAULT_AXES_VISIBLE,
  DEFAULT_GRID_VISIBLE,
  DEFAULT_MESH_LINE_COLOR,
  DEFAULT_MESH_LINE_OPACITY,
} from "../constants/displaySettingsConstants";
import type { PreviewScene } from "../three/PreviewScene";
import type { ScalarOverlayMode, ScalarPaletteMode } from "../three/scalarColorMap";
import type { PreviewDisplayState } from "./PreviewDisplayState";
import { previewDisplayActions } from "./previewDisplayActions";

export interface PreviewSceneState {
  containerRef: React.MutableRefObject<HTMLDivElement | null>;
  sceneRef: React.MutableRefObject<PreviewScene | null>;
  display: PreviewDisplayState;
  isSceneLoading: boolean;
  renderError: string | null;
  toggle: (key: "grid" | "axes" | "wireframe", action: (visible: boolean) => void) => void;
  toggleScalar: (mode: ScalarOverlayMode) => void;
  setSectionSettings: (settings: SectionSettings) => void;
  toggleHighQuality: () => void;
  toggleVisualRefinement: () => void;
  setMaterialColor: (color: string) => void;
  setMeshLineColor: (color: string) => void;
  setMeshLineOpacity: (opacity: number) => void;
  setScalarPalette: (mode: ScalarPaletteMode) => void;
}

/** Own the lifecycle and display state of one generated preview scene. */
export function usePreviewScene(mesh: PreviewMesh | null, texture: TextureOptions | null): PreviewSceneState {
  const containerRef = useRef<HTMLDivElement>(null);
  const sceneRef = useRef<PreviewScene | null>(null);
  const [display, setDisplay] = useState<PreviewDisplayState>(initialDisplayState());
  const [isSceneLoading, setSceneLoading] = useState(false);
  const [renderError, setRenderError] = useState<string | null>(null);
  const displayRef = useRef(display);
  const textureRef = useRef<TextureOptions | null>(texture);
  const colorRef = useRef(MODEL_COLOR);
  displayRef.current = display;
  textureRef.current = texture;
  useEffect(() => mountPreview(
    containerRef.current, mesh, sceneRef, textureRef, colorRef, displayRef,
    setSceneLoading, setRenderError,
  ), [mesh]);
  useEffect(() => sceneRef.current?.applyTexture(texture), [texture]);
  const actions = previewDisplayActions({ display, setDisplay, sceneRef, colorRef });
  return { containerRef, sceneRef, display, isSceneLoading, renderError, ...actions };
}

function initialDisplayState(): PreviewDisplayState {
  return {
    grid: DEFAULT_GRID_VISIBLE, axes: DEFAULT_AXES_VISIBLE, wireframe: false, meshLineColor: DEFAULT_MESH_LINE_COLOR,
    meshLineOpacity: DEFAULT_MESH_LINE_OPACITY, materialColor: MODEL_COLOR,
    scalarMode: null, scalarPalette: "smooth",
    section: { ...DEFAULT_SECTION_SETTINGS }, highQuality: false, visualRefinement: false,
  };
}

function mountPreview(
  container: HTMLDivElement | null,
  mesh: PreviewMesh | null,
  sceneRef: React.MutableRefObject<PreviewScene | null>,
  textureRef: React.MutableRefObject<TextureOptions | null>,
  colorRef: React.MutableRefObject<string>,
  displayRef: React.MutableRefObject<PreviewDisplayState>,
  setLoading: (loading: boolean) => void,
  setError: (error: string | null) => void,
): (() => void) | undefined {
  setError(null);
  setLoading(Boolean(mesh));
  if (!container || !mesh) return undefined;
  let dispose: () => void = () => {};
  let isActive = true;
  void loadScene(container, mesh).then(scene => {
    if (isActive) { sceneRef.current = scene; scene.applyTexture(textureRef.current); restoreDisplay(scene, colorRef.current, displayRef.current); setLoading(false); dispose = () => scene.dispose(); }
    else scene.dispose();
  }).catch(error => reportRenderError(error, isActive, setLoading, setError));
  return () => { isActive = false; sceneRef.current = null; dispose(); };
}

function reportRenderError(
  error: unknown,
  isActive: boolean,
  setLoading: (loading: boolean) => void,
  setError: (error: string | null) => void,
): void {
  if (!isActive) return;
  setLoading(false);
  setError(error instanceof Error ? error.message : "WebGL preview rendering failed.");
}

function restoreDisplay(scene: PreviewScene, color: string, display: PreviewDisplayState): void {
  scene.setMaterialColor(color);
  scene.setGridVisible(display.grid);
  scene.setAxesVisible(display.axes);
  scene.setWireframe(display.wireframe);
  scene.setMeshLineColor(display.meshLineColor);
  scene.setMeshLineOpacity(display.meshLineOpacity);
  scene.setScalarPalette(display.scalarPalette);
  scene.setScalarOverlay(display.scalarMode);
  scene.setSectionSettings(display.section);
  scene.setHighQuality(display.highQuality);
  scene.setVisualRefinement(display.visualRefinement);
}

async function loadScene(container: HTMLElement, mesh: PreviewMesh): Promise<PreviewScene> {
  const module = await import("../three/createPreviewScene");
  return module.createPreviewScene(container, mesh);
}
