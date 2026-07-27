import type { PreviewModeValue } from "./PreviewModeValue";
import type { MeshRepresentation } from "./MeshRepresentation";

/** Parameters supported by the family-aware shared-engine preview use case. */
export interface PreviewRequest {
  family: string;
  structure: string;
  morphology: string;
  mode: string;
  modeParameters: Record<string, PreviewModeValue>;
  length: number;
  width: number;
  height: number;
  cellSize: number;
  density: number;
  meshSize: number;
  meshRepresentation: MeshRepresentation;
  adaptiveTetraInterior: boolean;
}
