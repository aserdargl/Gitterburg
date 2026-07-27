import * as THREE from "three";

import type { PreviewMesh } from "../../domain/PreviewMesh";
import type { SectionAxis } from "../../domain/SectionSettings";

const TETRA_EDGES = [[0, 1], [0, 2], [0, 3], [1, 2], [1, 3], [2, 3]] as const;
const INTERSECTION_EPSILON = 1e-6;
type Point = [number, number, number];

/** Build line segments showing tetrahedral cells intersected by an axis-aligned section. */
export function createTetrahedralSectionLines(
  data: PreviewMesh,
  axis: SectionAxis,
  coordinate: number,
): THREE.BufferGeometry {
  const positions: number[] = [];
  const axisIndex = "XYZ".indexOf(axis);
  for (let offset = 0; offset < data.tetrahedra.length; offset += 4) {
    appendPolygonEdges(positions, sectionPolygon(data, offset, axisIndex, coordinate));
  }
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute("position", new THREE.Float32BufferAttribute(positions, 3));
  return geometry;
}

function sectionPolygon(data: PreviewMesh, offset: number, axis: number, coordinate: number): Point[] {
  const points: Point[] = [];
  for (const edge of TETRA_EDGES) {
    const first = data.tetrahedra[offset + edge[0]];
    const second = data.tetrahedra[offset + edge[1]];
    for (const point of edgeIntersections(data.volumeVertices, first, second, axis, coordinate)) {
      appendUnique(points, point);
    }
  }
  return orderPolygon(points, axis);
}

function edgeIntersections(
  vertices: Float32Array, first: number, second: number, axis: number, coordinate: number,
): Point[] {
  const start = pointAt(vertices, first);
  const end = pointAt(vertices, second);
  const startDistance = start[axis] - coordinate;
  const endDistance = end[axis] - coordinate;
  if (sameSide(startDistance, endDistance)) return [];
  if (nearPlane(startDistance) && nearPlane(endDistance)) return [start, end];
  if (nearPlane(startDistance)) return [start];
  if (nearPlane(endDistance)) return [end];
  return [interpolate(start, end, startDistance / (startDistance - endDistance))];
}

function pointAt(vertices: Float32Array, index: number): Point {
  const offset = index * 3;
  return [vertices[offset], vertices[offset + 1], vertices[offset + 2]];
}

function sameSide(first: number, second: number): boolean {
  return first > INTERSECTION_EPSILON && second > INTERSECTION_EPSILON
    || first < -INTERSECTION_EPSILON && second < -INTERSECTION_EPSILON;
}

function nearPlane(distance: number): boolean {
  return Math.abs(distance) <= INTERSECTION_EPSILON;
}

function interpolate(start: Point, end: Point, ratio: number): Point {
  return [
    THREE.MathUtils.lerp(start[0], end[0], ratio),
    THREE.MathUtils.lerp(start[1], end[1], ratio),
    THREE.MathUtils.lerp(start[2], end[2], ratio),
  ];
}

function appendUnique(points: Point[], candidate: Point): void {
  const exists = points.some(point => point.every(
    (value, index) => Math.abs(value - candidate[index]) <= INTERSECTION_EPSILON,
  ));
  if (!exists) points.push(candidate);
}

function orderPolygon(points: Point[], axis: number): Point[] {
  if (points.length < 3) return [];
  const dimensions = [0, 1, 2].filter(index => index !== axis);
  const center = centroid(points);
  return points.sort((left, right) => angle(left, center, dimensions) - angle(right, center, dimensions));
}

function centroid(points: Point[]): Point {
  const sums = points.reduce<Point>(
    (total, point) => [total[0] + point[0], total[1] + point[1], total[2] + point[2]],
    [0, 0, 0],
  );
  return sums.map(value => value / points.length) as Point;
}

function angle(point: Point, center: Point, dimensions: number[]): number {
  return Math.atan2(
    point[dimensions[1]] - center[dimensions[1]],
    point[dimensions[0]] - center[dimensions[0]],
  );
}

function appendPolygonEdges(positions: number[], points: Point[]): void {
  points.forEach((point, index) => {
    positions.push(...point, ...points[(index + 1) % points.length]);
  });
}
