import type { PreviewMesh } from "../domain/PreviewMesh";

/** Decode a transported full-resolution mesh without coupling the gateway to a worker. */
export interface MeshDecoder {
  decode(payload: ArrayBuffer): Promise<PreviewMesh>;
}
