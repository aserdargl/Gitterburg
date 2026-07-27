import * as THREE from "three";

const PROFILE_SAMPLES = 32;
const POINT_TOLERANCE_FACTOR = 1e-5;

/** Estimate enclosed XY cross-sectional area and map it to every mesh vertex. */
export function crossSectionValues(geometry: THREE.BufferGeometry): Float32Array {
  const source = geometry.index ? geometry.toNonIndexed() : geometry;
  const sourcePosition = source.getAttribute("position");
  const targetPosition = geometry.getAttribute("position");
  const bounds = boundsOf(sourcePosition);
  const levels = sampleLevels(bounds.min, bounds.max);
  const areas = levels.map(level => sectionArea(sourcePosition, level, bounds.span));
  const values = Float32Array.from({ length: targetPosition.count }, (_, index) =>
    interpolate(targetPosition.getZ(index), levels, areas),
  );
  if (source !== geometry) source.dispose();
  return values;
}

function boundsOf(position: THREE.BufferAttribute | THREE.InterleavedBufferAttribute) {
  let min = Number.POSITIVE_INFINITY;
  let max = Number.NEGATIVE_INFINITY;
  for (let index = 0; index < position.count; index += 1) {
    min = Math.min(min, position.getZ(index));
    max = Math.max(max, position.getZ(index));
  }
  return { min, max, span: Math.max(max - min, Number.EPSILON) };
}

function sampleLevels(minimum: number, maximum: number): number[] {
  return Array.from({ length: PROFILE_SAMPLES }, (_, index) =>
    THREE.MathUtils.lerp(minimum, maximum, (index + 0.5) / PROFILE_SAMPLES),
  );
}

function sectionArea(position: THREE.BufferAttribute | THREE.InterleavedBufferAttribute, level: number, span: number): number {
  const segments = triangleSegments(position, level);
  const loops = connectSegments(segments, span * POINT_TOLERANCE_FACTOR);
  return loops.reduce((total, loop) => total + Math.abs(shoelace(loop)), 0);
}

function triangleSegments(position: THREE.BufferAttribute | THREE.InterleavedBufferAttribute, level: number): THREE.Vector2[][] {
  const segments: THREE.Vector2[][] = [];
  for (let offset = 0; offset < position.count; offset += 3) {
    const points = [0, 1, 2].map(index => new THREE.Vector3().fromBufferAttribute(position, offset + index));
    const hits = triangleIntersections(points, level);
    if (hits.length === 2) segments.push(hits);
  }
  return segments;
}

function triangleIntersections(points: THREE.Vector3[], level: number): THREE.Vector2[] {
  const hits: THREE.Vector2[] = [];
  for (let index = 0; index < 3; index += 1) {
    const hit = edgeIntersection(points[index], points[(index + 1) % 3], level);
    if (hit && !hits.some(value => value.distanceToSquared(hit) < Number.EPSILON)) hits.push(hit);
  }
  return hits;
}

function edgeIntersection(a: THREE.Vector3, b: THREE.Vector3, level: number): THREE.Vector2 | null {
  if ((a.z < level) === (b.z < level) || a.z === b.z) return null;
  const ratio = (level - a.z) / (b.z - a.z);
  return new THREE.Vector2(THREE.MathUtils.lerp(a.x, b.x, ratio), THREE.MathUtils.lerp(a.y, b.y, ratio));
}

function connectSegments(segments: THREE.Vector2[][], tolerance: number): THREE.Vector2[][] {
  const pending = segments.map(segment => [...segment]);
  const loops: THREE.Vector2[][] = [];
  while (pending.length) loops.push(walkLoop(pending, tolerance));
  return loops.filter(loop => loop.length > 2);
}

function walkLoop(pending: THREE.Vector2[][], tolerance: number): THREE.Vector2[] {
  const loop = pending.pop() ?? [];
  while (pending.length && loop.length) {
    const match = findMatch(pending, loop[loop.length - 1], tolerance);
    if (!match) break;
    const [segment] = pending.splice(match.index, 1);
    loop.push(segment[match.reverse ? 0 : 1]);
  }
  return loop;
}

function findMatch(segments: THREE.Vector2[][], point: THREE.Vector2, tolerance: number) {
  for (let index = 0; index < segments.length; index += 1) {
    if (segments[index][0].distanceTo(point) <= tolerance) return { index, reverse: false };
    if (segments[index][1].distanceTo(point) <= tolerance) return { index, reverse: true };
  }
  return null;
}

function shoelace(points: THREE.Vector2[]): number {
  return points.reduce((sum, point, index) => {
    const next = points[(index + 1) % points.length];
    return sum + point.x * next.y - next.x * point.y;
  }, 0) * 0.5;
}

function interpolate(value: number, levels: number[], areas: number[]): number {
  const index = levels.findIndex(level => level >= value);
  if (index <= 0) return areas[Math.max(index, 0)] ?? 0;
  if (index < 0) return areas[areas.length - 1] ?? 0;
  const ratio = (value - levels[index - 1]) / (levels[index] - levels[index - 1]);
  return THREE.MathUtils.lerp(areas[index - 1], areas[index], ratio);
}
