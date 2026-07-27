import type { FusionPreviewRequest } from "../../domain/FusionPreviewRequest";
import { DEFAULT_PREVIEW_REQUEST } from "./defaultPreviewRequest";

export const DEFAULT_FUSION_REQUEST: FusionPreviewRequest = {
  ...DEFAULT_PREVIEW_REQUEST,
  structure: "Gyroid",
  secondaryFamily: "lattice",
  secondaryStructure: "BCC",
  secondaryMorphology: "Strut",
  secondaryDensity: 35,
  axis: "X",
  mergeMethod: "Hermite Interpolation / Smoothstep",
};
