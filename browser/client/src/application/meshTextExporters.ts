import type { MeshExportFormat } from "../domain/MeshExportFormat";
import type { PreviewMesh } from "../domain/PreviewMesh";
import { activeBrand } from "../branding/brandCatalog";

/** Serialize one supported text-based triangle mesh format. */
export function meshExportText(mesh: PreviewMesh, format: Exclude<MeshExportFormat, "step" | "3mf" | "vtu">): string {
  if (format === "obj") return objText(mesh);
  if (format === "ply") return plyText(mesh);
  return stlText(mesh);
}

function objText(mesh: PreviewMesh): string {
  const vertices = rows(mesh.vertices, 3).map(row => `v ${row.join(" ")}`);
  const faces = rows(mesh.indices, 3).map(row => `f ${row.map(value => value + 1).join(" ")}`);
  return `${vertices.join("\n")}\n${faces.join("\n")}\n`;
}

function plyText(mesh: PreviewMesh): string {
  const vertices = rows(mesh.vertices, 3).map(row => row.join(" "));
  const faces = rows(mesh.indices, 3).map(row => `3 ${row.join(" ")}`);
  const header = `ply\nformat ascii 1.0\nelement vertex ${vertices.length}\nproperty float x\nproperty float y\nproperty float z\nelement face ${faces.length}\nproperty list uchar int vertex_indices\nend_header`;
  return `${header}\n${vertices.join("\n")}\n${faces.join("\n")}\n`;
}

function stlText(mesh: PreviewMesh): string {
  const facets = [];
  for (let index = 0; index < mesh.indices.length; index += 3) facets.push(facet(mesh, index));
  const solidName = activeBrand().key;
  return `solid ${solidName}\n${facets.join("\n")}\nendsolid ${solidName}\n`;
}

function facet(mesh: PreviewMesh, offset: number): string {
  const points = [0, 1, 2].map(index => vertex(mesh, mesh.indices[offset + index]));
  const normal = faceNormal(points);
  const loop = points.map(point => `   vertex ${point.join(" ")}`).join("\n");
  return ` facet normal ${normal.join(" ")}\n  outer loop\n${loop}\n  endloop\n endfacet`;
}

function vertex(mesh: PreviewMesh, index: number): number[] {
  return Array.from(mesh.vertices.slice(index * 3, index * 3 + 3));
}

function faceNormal(points: number[][]): number[] {
  const a = points[0];
  const u = points[1].map((value, index) => value - a[index]);
  const v = points[2].map((value, index) => value - a[index]);
  const normal = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]];
  const length = Math.hypot(...normal) || 1;
  return normal.map(value => value / length);
}

function rows(values: number[] | Float32Array | Uint32Array, size: number): number[][] {
  const result = [];
  for (let index = 0; index < values.length; index += size) {
    result.push(Array.from(values.slice(index, index + size)));
  }
  return result;
}
