import type { PreviewRequest } from "../../domain/PreviewRequest";
import {
  DEFAULT_LATTICE_MORPHOLOGY,
  DEFAULT_LATTICE_STRUCTURE,
  LATTICE_FAMILY,
} from "./previewFamilies";

export const DEFAULT_PREVIEW_REQUEST: PreviewRequest = {
  family: LATTICE_FAMILY,
  structure: DEFAULT_LATTICE_STRUCTURE,
  morphology: DEFAULT_LATTICE_MORPHOLOGY,
  mode: "Normal",
  modeParameters: {},
  length: 4,
  width: 4,
  height: 4,
  cellSize: 2,
  density: 30,
  meshSize: 0.07,
  meshRepresentation: "surface",
  adaptiveTetraInterior: true,
};
