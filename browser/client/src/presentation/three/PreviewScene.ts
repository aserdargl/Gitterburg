import type { CameraView } from "../../domain/CameraView";
import type { SectionSettings } from "../../domain/SectionSettings";
import type { TextureOptions } from "../../domain/TextureOptions";
import type { ScalarOverlayMode, ScalarPaletteMode } from "./scalarColorMap";

/** Commands exposed by an interactive engineering preview scene. */
export interface PreviewScene {
  setView(view: CameraView): void;
  roll(degrees: number): void;
  resetView(): void;
  setGridVisible(visible: boolean): void;
  setAxesVisible(visible: boolean): void;
  setWireframe(visible: boolean): void;
  setMeshLineColor(color: string): void;
  setMeshLineOpacity(opacity: number): void;
  setMaterialColor(color: string): void;
  setScalarOverlay(mode: ScalarOverlayMode | null): void;
  setScalarPalette(mode: ScalarPaletteMode): void;
  setSectionSettings(settings: SectionSettings): void;
  setHighQuality(visible: boolean): void;
  setVisualRefinement(visible: boolean): void;
  applyTexture(options: TextureOptions | null): void;
  capturePng(): string;
  dispose(): void;
}
