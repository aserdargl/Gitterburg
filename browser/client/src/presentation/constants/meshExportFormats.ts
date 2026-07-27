import type { MeshExportFormat } from "../../domain/MeshExportFormat";

export interface MeshExportOption {
  key: MeshExportFormat;
  label: string;
  extension: string;
  description: string;
  group: "3D CAD" | "Mesh" | "Volume Mesh";
  solidOnly?: boolean;
  volumeOnly?: boolean;
}

export const MESH_EXPORT_OPTIONS: MeshExportOption[] = [
  { key: "step", label: "STEP Solid", extension: ".step", description: "Closed Open CASCADE B-Rep solid", group: "3D CAD", solidOnly: true },
  { key: "stl", label: "STL High Resolution", extension: ".stl", description: "RAM-bounded streamed manufacturing mesh", group: "Mesh" },
  { key: "obj", label: "OBJ Mesh", extension: ".obj", description: "Interchange triangle mesh", group: "Mesh" },
  { key: "ply", label: "PLY Mesh", extension: ".ply", description: "Engineering polygon mesh", group: "Mesh" },
  { key: "3mf", label: "3MF Mesh", extension: ".3mf", description: "Packaged manufacturing mesh", group: "Mesh" },
  { key: "vtu", label: "VTU Volume", extension: ".vtu", description: "Tetrahedral finite-element volume mesh", group: "Volume Mesh", volumeOnly: true },
];
