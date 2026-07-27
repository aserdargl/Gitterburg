import * as THREE from "three";

import type { TextureOptions } from "../../domain/TextureOptions";

type Sampler = (x: number, y: number, z: number, scale: number) => number;

const PI = Math.PI;
const TAU = PI * 2;
const HALF = 0.5;

const SAMPLERS: Readonly<Record<string, Sampler>> = {
  stripes: (x, _y, _z, scale) => wave(x * scale),
  bricks: (x, y, _z, scale) => brick(x * scale, y * scale),
  hexagons: (x, y, _z, scale) => wave((x + y * 0.58) * scale) * wave((x - y * 0.58) * scale),
  dots: (x, y, _z, scale) => radialCell(x * scale, y * scale),
  grid: (x, y, _z, scale) => Math.max(ridge(x * scale), ridge(y * scale)),
  knurling: (x, y, _z, scale) => wave((x + y) * scale) * wave((x - y) * scale),
  weave: (x, y, _z, scale) => HALF + 0.25 * Math.sin(x * scale * TAU) + 0.25 * Math.sin(y * scale * TAU),
  diamonds: (x, y, _z, scale) => 1 - Math.min(fractDistance((x + y) * scale) + fractDistance((x - y) * scale), 1),
  noise: (x, y, z, scale) => noise(x * scale, y * scale, z * scale),
  stone: (x, y, z, scale) => 0.7 * noise(x * scale, y * scale, z * scale) + 0.3 * noise(x * scale * 4, y * scale * 4, z * scale * 4),
  fur: (x, y, z, scale) => Math.pow(noise(x * scale * 5, y * scale * 5, z * scale * 5), 4),
  voronoi: (x, y, z, scale) => voronoi(x * scale, y * scale, z * scale),
  leather: (x, y, z, scale) => Math.abs(noise(x * scale, y * scale, z * scale) - HALF) * 2,
  hammered: (x, y, z, scale) => Math.pow(voronoi(x * scale, y * scale, z * scale), 0.45),
  wood: (x, y, z, scale) => wave((Math.hypot(x, y) + noise(x, y, z) * 0.18) * scale),
  carbon: (x, y, _z, scale) => HALF + 0.25 * Math.sin((x + y) * scale * TAU) + 0.25 * Math.sin((x - y) * scale * TAU),
  ripples: (x, y, _z, scale) => wave(Math.hypot(x, y) * scale),
};

/** Apply a procedural Texture preview to the existing browser geometry. */
export function applyTextureDisplacement(
  geometry: THREE.BufferGeometry,
  basePositions: Float32Array,
  baseNormals: Float32Array,
  options: TextureOptions | null,
): void {
  const positions = geometry.getAttribute("position") as THREE.BufferAttribute;
  positions.array.set(basePositions);
  if (options && options.intensity > 0) displace(positions, basePositions, baseNormals, options);
  positions.needsUpdate = true;
  geometry.computeVertexNormals();
  geometry.computeBoundingBox();
  geometry.computeBoundingSphere();
}

function displace(
  positions: THREE.BufferAttribute,
  basePositions: Float32Array,
  baseNormals: Float32Array,
  options: TextureOptions,
): void {
  const sampler = SAMPLERS[options.type] ?? SAMPLERS.stripes;
  for (let index = 0; index < positions.count; index += 1) {
    const offset = sampleOffset(sampler, basePositions, index, options);
    setOffsetPosition(positions, basePositions, baseNormals, index, offset);
  }
}

function sampleOffset(sampler: Sampler, positions: Float32Array, index: number, options: TextureOptions): number {
  const start = index * 3;
  const sampled = sampler(positions[start], positions[start + 1], positions[start + 2], options.scale);
  const centered = options.operation === "roughness" ? sampled * HALF : sampled - HALF;
  return centered * options.intensity;
}

function setOffsetPosition(
  attribute: THREE.BufferAttribute,
  positions: Float32Array,
  normals: Float32Array,
  index: number,
  offset: number,
): void {
  const start = index * 3;
  attribute.setXYZ(index, positions[start] + normals[start] * offset, positions[start + 1] + normals[start + 1] * offset, positions[start + 2] + normals[start + 2] * offset);
}

function wave(value: number): number {
  return HALF + HALF * Math.sin(value * TAU);
}

function ridge(value: number): number {
  return Math.pow(HALF + HALF * Math.cos(value * TAU), 8);
}

function fractDistance(value: number): number {
  return Math.abs(value - Math.floor(value) - HALF) * 2;
}

function radialCell(x: number, y: number): number {
  return Math.max(1 - Math.hypot(fractDistance(x), fractDistance(y)) * 1.4, 0);
}

function brick(x: number, y: number): number {
  const row = Math.floor(y);
  const localX = fractDistance(x + (row % 2 ? HALF : 0));
  const localY = fractDistance(y);
  return Math.min(Math.min(localX, localY) * 5, 1);
}

function noise(x: number, y: number, z: number): number {
  const value = Math.sin(x * 12.9898 + y * 78.233 + z * 37.719) * 43758.5453;
  return value - Math.floor(value);
}

function voronoi(x: number, y: number, z: number): number {
  const localX = fractDistance(x + noise(Math.floor(x), Math.floor(y), Math.floor(z)) * HALF);
  const localY = fractDistance(y + noise(Math.floor(y), Math.floor(z), Math.floor(x)) * HALF);
  const localZ = fractDistance(z + noise(Math.floor(z), Math.floor(x), Math.floor(y)) * HALF);
  return Math.min(Math.hypot(localX, localY, localZ), 1);
}

