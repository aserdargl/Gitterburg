import type { SectionSettings } from "../../domain/SectionSettings";
import type { ScalarOverlayMode, ScalarPaletteMode } from "../three/scalarColorMap";

export interface PreviewDisplayState {
  grid: boolean;
  axes: boolean;
  wireframe: boolean;
  meshLineColor: string;
  meshLineOpacity: number;
  materialColor: string;
  scalarMode: ScalarOverlayMode | null;
  scalarPalette: ScalarPaletteMode;
  section: SectionSettings;
  highQuality: boolean;
  visualRefinement: boolean;
}
