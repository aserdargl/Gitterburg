import type { PreviewRequest } from "./PreviewRequest";

/** Parameters for one browser two-structure Fusion preview. */
export interface FusionPreviewRequest extends PreviewRequest {
  secondaryFamily: string;
  secondaryStructure: string;
  secondaryMorphology: string;
  secondaryDensity: number;
  axis: string;
  mergeMethod: string;
}
