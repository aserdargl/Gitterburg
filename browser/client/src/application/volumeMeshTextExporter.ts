import type { PreviewMesh } from "../domain/PreviewMesh";

const VTK_TETRA_TYPE = 10;

/** Serialize browser tetrahedral cells as a standards-based VTU document. */
export function volumeMeshVtu(mesh: PreviewMesh): string {
  if (!mesh.tetrahedra.length || !mesh.volumeVertices.length) {
    throw new Error("Generate a tetrahedral volume before VTU export.");
  }
  const pointCount = mesh.volumeVertices.length / 3;
  const cellCount = mesh.tetrahedra.length / 4;
  return [
    '<?xml version="1.0"?>',
    '<VTKFile type="UnstructuredGrid" version="0.1" byte_order="LittleEndian">',
    `<UnstructuredGrid><Piece NumberOfPoints="${pointCount}" NumberOfCells="${cellCount}">`,
    `<Points>${dataArray("Float32", values(mesh.volumeVertices), 3)}</Points>`,
    `<Cells>${cellArrays(mesh.tetrahedra, cellCount)}</Cells>`,
    "</Piece></UnstructuredGrid></VTKFile>",
  ].join("");
}

function cellArrays(cells: Uint32Array, count: number): string {
  const offsets = Array.from({ length: count }, (_, index) => (index + 1) * 4);
  const types = Array.from({ length: count }, () => VTK_TETRA_TYPE);
  return [
    dataArray("Int32", values(cells), undefined, "connectivity"),
    dataArray("Int32", offsets.join(" "), undefined, "offsets"),
    dataArray("UInt8", types.join(" "), undefined, "types"),
  ].join("");
}

function dataArray(type: string, content: string, components?: number, name?: string): string {
  const component = components ? ` NumberOfComponents="${components}"` : "";
  const named = name ? ` Name="${name}"` : "";
  return `<DataArray type="${type}"${named}${component} format="ascii">${content}</DataArray>`;
}

function values(array: Float32Array | Uint32Array): string {
  return Array.from(array).join(" ");
}

