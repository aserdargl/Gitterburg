/// <reference lib="webworker" />

import type { PreviewMesh } from "../domain/PreviewMesh";

const HEADER_PREFIX_SIZE = 12;
const ARRAY_ALIGNMENT = 4;
const FLOAT_BYTES = 4;
const EXPECTED_MAGIC = "GTBMSH01";
const textDecoder = new TextDecoder();
const workerScope = self as DedicatedWorkerGlobalScope;

interface BinaryMeshMetadata extends Omit<PreviewMesh, "vertices" | "indices" | "gradientValues" | "fieldValues" | "volumeVertices" | "tetrahedra"> {
  version: number;
  vertexValueCount: number;
  indexCount: number;
  gradientValueCount: number;
  fieldValueCount: number;
  volumeVertexValueCount: number;
  tetrahedronIndexCount: number;
}

workerScope.onmessage = (event: MessageEvent<ArrayBuffer>) => {
  try {
    const mesh = decodeBinaryMesh(event.data);
    workerScope.postMessage({ mesh }, [event.data]);
  } catch (error) {
    workerScope.postMessage({ error: error instanceof Error ? error.message : "Invalid binary mesh." });
  }
};

function decodeBinaryMesh(payload: ArrayBuffer): PreviewMesh {
  validateMagic(payload);
  const view = new DataView(payload);
  const headerLength = view.getUint32(8, true);
  const metadata = readMetadata(payload, headerLength);
  const arrays = readArrays(payload, alignedOffset(HEADER_PREFIX_SIZE + headerLength), metadata);
  return { ...metadata, ...arrays };
}

function validateMagic(payload: ArrayBuffer): void {
  const magic = textDecoder.decode(new Uint8Array(payload, 0, EXPECTED_MAGIC.length));
  if (magic !== EXPECTED_MAGIC) throw new Error("Unsupported binary mesh format.");
}

function readMetadata(payload: ArrayBuffer, length: number): BinaryMeshMetadata {
  const bytes = new Uint8Array(payload, HEADER_PREFIX_SIZE, length);
  return JSON.parse(textDecoder.decode(bytes)) as BinaryMeshMetadata;
}

function readArrays(payload: ArrayBuffer, offset: number, metadata: BinaryMeshMetadata) {
  const vertices = new Float32Array(payload, offset, metadata.vertexValueCount);
  offset += vertices.byteLength;
  const indices = new Uint32Array(payload, offset, metadata.indexCount);
  offset += indices.byteLength;
  const gradientValues = new Float32Array(payload, offset, metadata.gradientValueCount);
  offset += gradientValues.byteLength;
  const fieldValues = new Float32Array(payload, offset, metadata.fieldValueCount);
  offset += fieldValues.byteLength;
  const volumeVertices = new Float32Array(payload, offset, metadata.volumeVertexValueCount);
  offset += volumeVertices.byteLength;
  const tetrahedra = new Uint32Array(payload, offset, metadata.tetrahedronIndexCount);
  return { vertices, indices, gradientValues, fieldValues, volumeVertices, tetrahedra };
}

function alignedOffset(offset: number): number {
  return Math.ceil(offset / ARRAY_ALIGNMENT) * ARRAY_ALIGNMENT;
}
