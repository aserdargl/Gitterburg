import type { PreviewMesh } from "../../domain/PreviewMesh";
import { MAX_VISUAL_REFINEMENT_TRIANGLES } from "../constants/visualRefinementConstants";
import { createPreviewGeometry } from "./createPreviewGeometry";

interface Edge {
  start: number;
  end: number;
  opposites: number[];
  refinedIndex?: number;
}

interface Topology {
  edges: Map<string, Edge>;
  neighbors: Array<Set<number>>;
  boundaries: Array<Set<number>>;
}

interface RefinedMeshData {
  vertices: number[];
  indices: number[];
  gradientValues: number[];
  fieldValues: number[];
}

/** Return whether one display-only subdivision pass stays within the GPU budget. */
export function canVisuallyRefine(data: PreviewMesh | null): boolean {
  return Boolean(data && data.indices.length / 3 <= MAX_VISUAL_REFINEMENT_TRIANGLES);
}

/** Create one Loop-subdivided display geometry without mutating the source mesh. */
export function createVisualRefinedGeometry(data: PreviewMesh) {
  const sourceIndices = Array.from(data.indices);
  const topology = buildTopology(sourceIndices, data.vertices.length / 3);
  const refined = refineMesh(data, sourceIndices, topology);
  return createPreviewGeometry({ ...data, ...refined });
}

function refineMesh(data: PreviewMesh, indices: number[], topology: Topology): RefinedMeshData {
  const vertices = repositionVertices(Array.from(data.vertices), topology);
  const gradientValues = repositionScalars(Array.from(data.gradientValues), topology);
  const fieldValues = repositionScalars(Array.from(data.fieldValues), topology);
  appendEdgeVertices(vertices, Array.from(data.vertices), topology);
  appendEdgeScalars(gradientValues, Array.from(data.gradientValues), topology);
  appendEdgeScalars(fieldValues, Array.from(data.fieldValues), topology);
  return { vertices, indices: refinedIndices(indices, topology), gradientValues, fieldValues };
}

function buildTopology(indices: number[], vertexCount: number): Topology {
  const topology = { edges: new Map<string, Edge>(), neighbors: neighborSets(vertexCount), boundaries: neighborSets(vertexCount) };
  for (let offset = 0; offset < indices.length; offset += 3) {
    addTriangle(topology, indices[offset], indices[offset + 1], indices[offset + 2]);
  }
  markBoundaries(topology);
  return topology;
}

function markBoundaries(topology: Topology): void {
  for (const edge of topology.edges.values()) {
    if (edge.opposites.length !== 1) continue;
    topology.boundaries[edge.start].add(edge.end);
    topology.boundaries[edge.end].add(edge.start);
  }
}

function neighborSets(count: number): Array<Set<number>> {
  return Array.from({ length: count }, () => new Set<number>());
}

function addTriangle(topology: Topology, a: number, b: number, c: number): void {
  addEdge(topology, a, b, c);
  addEdge(topology, b, c, a);
  addEdge(topology, c, a, b);
}

function addEdge(topology: Topology, start: number, end: number, opposite: number): void {
  topology.neighbors[start].add(end);
  topology.neighbors[end].add(start);
  const key = edgeKey(start, end);
  const edge = topology.edges.get(key);
  if (edge) edge.opposites.push(opposite);
  else topology.edges.set(key, { start: Math.min(start, end), end: Math.max(start, end), opposites: [opposite] });
}

function repositionVertices(source: number[], topology: Topology): number[] {
  const result: number[] = [];
  for (let vertex = 0; vertex < topology.neighbors.length; vertex += 1) {
    result.push(...repositionVector(source, vertex, topology));
  }
  return result;
}

function repositionVector(source: number[], vertex: number, topology: Topology): number[] {
  const boundary = boundaryNeighbors(vertex, topology);
  if (boundary.length === 2) return weightedVector(source, [vertex, ...boundary], [0.75, 0.125, 0.125]);
  const neighbors = Array.from(topology.neighbors[vertex]);
  const beta = neighbors.length > 3 ? 3 / (8 * neighbors.length) : 3 / 16;
  return weightedVector(source, [vertex, ...neighbors], [1 - neighbors.length * beta, ...neighbors.map(() => beta)]);
}

function repositionScalars(source: number[], topology: Topology): number[] {
  if (source.length !== topology.neighbors.length) return [];
  return topology.neighbors.map((_neighbors, vertex) => repositionScalar(source, vertex, topology));
}

function repositionScalar(source: number[], vertex: number, topology: Topology): number {
  const boundary = boundaryNeighbors(vertex, topology);
  if (boundary.length === 2) return weightedScalar(source, [vertex, ...boundary], [0.75, 0.125, 0.125]);
  const neighbors = Array.from(topology.neighbors[vertex]);
  const beta = neighbors.length > 3 ? 3 / (8 * neighbors.length) : 3 / 16;
  return weightedScalar(source, [vertex, ...neighbors], [1 - neighbors.length * beta, ...neighbors.map(() => beta)]);
}

function appendEdgeVertices(target: number[], source: number[], topology: Topology): void {
  for (const edge of topology.edges.values()) {
    edge.refinedIndex = target.length / 3;
    target.push(...edgeVector(source, edge));
  }
}

function appendEdgeScalars(target: number[], source: number[], topology: Topology): void {
  if (source.length !== topology.neighbors.length) return;
  for (const edge of topology.edges.values()) target.push(edgeScalar(source, edge));
}

function edgeVector(source: number[], edge: Edge): number[] {
  if (edge.opposites.length !== 2) return weightedVector(source, [edge.start, edge.end], [0.5, 0.5]);
  return weightedVector(source, [edge.start, edge.end, ...edge.opposites], [0.375, 0.375, 0.125, 0.125]);
}

function edgeScalar(source: number[], edge: Edge): number {
  if (edge.opposites.length !== 2) return weightedScalar(source, [edge.start, edge.end], [0.5, 0.5]);
  return weightedScalar(source, [edge.start, edge.end, ...edge.opposites], [0.375, 0.375, 0.125, 0.125]);
}

function weightedVector(source: number[], vertices: number[], weights: number[]): number[] {
  return [0, 1, 2].map(axis => vertices.reduce((sum, vertex, index) =>
    sum + source[vertex * 3 + axis] * weights[index], 0));
}

function weightedScalar(source: number[], vertices: number[], weights: number[]): number {
  return vertices.reduce((sum, vertex, index) => sum + source[vertex] * weights[index], 0);
}

function boundaryNeighbors(vertex: number, topology: Topology): number[] {
  return Array.from(topology.boundaries[vertex]);
}

function refinedIndices(indices: number[], topology: Topology): number[] {
  const result: number[] = [];
  for (let offset = 0; offset < indices.length; offset += 3) {
    result.push(...refinedTriangle(indices.slice(offset, offset + 3), topology));
  }
  return result;
}

function refinedTriangle(vertices: number[], topology: Topology): number[] {
  const [a, b, c] = vertices;
  const ab = edgeIndex(a, b, topology);
  const bc = edgeIndex(b, c, topology);
  const ca = edgeIndex(c, a, topology);
  return [a, ab, ca, b, bc, ab, c, ca, bc, ab, bc, ca];
}

function edgeIndex(start: number, end: number, topology: Topology): number {
  return topology.edges.get(edgeKey(start, end))?.refinedIndex ?? start;
}

function edgeKey(start: number, end: number): string {
  return `${Math.min(start, end)}:${Math.max(start, end)}`;
}
