import * as THREE from "three";

import type { PreviewMesh } from "../../domain/PreviewMesh";
import { BOUNDARY_FACE_TOLERANCE_FACTOR } from "../constants/uiConstants";

/** Build render geometry and mark closed-volume boundary cuts. */
export function createPreviewGeometry(data: PreviewMesh): THREE.BufferGeometry {
  const indexed = new THREE.BufferGeometry();
  indexed.setAttribute("position", new THREE.Float32BufferAttribute(data.vertices, 3));
  setScalarAttributes(indexed, data);
  indexed.setIndex(indexAttribute(data.indices));
  if (!data.isSolid) return withNormals(indexed);
  indexed.computeVertexNormals();
  const geometry = indexed.toNonIndexed();
  indexed.dispose();
  applyBoundaryNormals(geometry);
  return geometry;
}

function setScalarAttributes(geometry: THREE.BufferGeometry, data: PreviewMesh): void {
  setScalarAttribute(geometry, "gradientScalar", data.gradientValues);
  setScalarAttribute(geometry, "fieldScalar", data.fieldValues);
}

function setScalarAttribute(
  geometry: THREE.BufferGeometry,
  name: string,
  values?: number[] | Float32Array,
): void {
  if (!values) return;
  const vertexCount = dataVertexCount(geometry);
  if (values.length === vertexCount) geometry.setAttribute(name, new THREE.Float32BufferAttribute(values, 1));
}

function indexAttribute(values: number[] | Uint32Array): number[] | THREE.BufferAttribute {
  return values instanceof Uint32Array ? new THREE.BufferAttribute(values, 1) : values;
}

function dataVertexCount(geometry: THREE.BufferGeometry): number {
  return geometry.getAttribute("position").count;
}

function withNormals(geometry: THREE.BufferGeometry): THREE.BufferGeometry {
  geometry.computeVertexNormals();
  return geometry;
}

function applyBoundaryNormals(geometry: THREE.BufferGeometry): void {
  geometry.computeBoundingBox();
  const box = geometry.boundingBox;
  const position = geometry.getAttribute("position");
  const normals = geometry.getAttribute("normal");
  if (!box) return;
  const tolerance = box.getSize(new THREE.Vector3()).length() * BOUNDARY_FACE_TOLERANCE_FACTOR;
  for (let offset = 0; offset < position.count; offset += 3) {
    if (boundaryFace(position, offset, box, tolerance)) {
      writeFlatFaceNormal(normals, position, offset);
    }
  }
}

function writeFlatFaceNormal(
  normals: THREE.BufferAttribute | THREE.InterleavedBufferAttribute,
  position: THREE.BufferAttribute | THREE.InterleavedBufferAttribute,
  offset: number,
): void {
  const origin = new THREE.Vector3().fromBufferAttribute(position, offset);
  const edgeA = new THREE.Vector3().fromBufferAttribute(position, offset + 1).sub(origin);
  const edgeB = new THREE.Vector3().fromBufferAttribute(position, offset + 2).sub(origin);
  const normal = edgeA.cross(edgeB).normalize();
  for (let vertex = offset; vertex < offset + 3; vertex += 1) {
    normals.setXYZ(vertex, normal.x, normal.y, normal.z);
  }
}

function boundaryFace(
  position: THREE.BufferAttribute | THREE.InterleavedBufferAttribute,
  offset: number,
  box: THREE.Box3,
  tolerance: number,
): boolean {
  const readers = [position.getX.bind(position), position.getY.bind(position), position.getZ.bind(position)];
  const limits = [[box.min.x, box.max.x], [box.min.y, box.max.y], [box.min.z, box.max.z]];
  return readers.some((read, axis) => limits[axis].some(limit =>
    [offset, offset + 1, offset + 2].every(vertex => Math.abs(read(vertex) - limit) <= tolerance),
  ));
}
