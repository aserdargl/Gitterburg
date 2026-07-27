import type { MeshRepresentation } from "./MeshRepresentation";

/** Surface display mesh with optional tetrahedral material-volume cells. */
export interface PreviewMesh {
  vertices: number[] | Float32Array;
  indices: number[] | Uint32Array;
  metrics: PreviewMetrics;
  title: string;
  computeBackend: string;
  isSolid: boolean;
  geometryKind: "solid" | "surface";
  isWatertight: boolean;
  isManifold: boolean;
  bodyCount: number;
  gradientValues: number[] | Float32Array;
  gradientLabel: string;
  fieldValues: number[] | Float32Array;
  fieldLabel: string;
  volumeVertices: Float32Array;
  tetrahedra: Uint32Array;
  meshRepresentation: MeshRepresentation;
}

export interface PreviewMetrics {
  relativeDensity: number;
  porosity: number;
  solidVolume: number;
  surfaceArea: number;
  requestedMeshSize: number;
  appliedMeshSize: number;
  resolutionLimited: number;
  tetrahedronCount: number;
}
