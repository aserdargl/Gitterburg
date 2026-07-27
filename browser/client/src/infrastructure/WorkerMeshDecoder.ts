import type { MeshDecoder } from "../application/MeshDecoder";
import type { PreviewMesh } from "../domain/PreviewMesh";

interface WorkerResult {
  mesh?: PreviewMesh;
  error?: string;
}

export class WorkerMeshDecoder implements MeshDecoder {
  public constructor(private readonly workerFactory: () => Worker) {}

  /** Decode one binary mesh away from the browser UI thread. */
  public decode(payload: ArrayBuffer): Promise<PreviewMesh> {
    const worker = this.workerFactory();
    return new Promise((resolve, reject) => {
      worker.onmessage = event => finishWorker(worker, event.data, resolve, reject);
      worker.onerror = event => failWorker(worker, event.message, reject);
      worker.postMessage(payload, [payload]);
    });
  }
}

function finishWorker(
  worker: Worker,
  result: WorkerResult,
  resolve: (mesh: PreviewMesh) => void,
  reject: (error: Error) => void,
): void {
  worker.terminate();
  if (result.mesh) resolve(result.mesh);
  else reject(new Error(result.error ?? "Binary mesh decoding failed."));
}

function failWorker(worker: Worker, message: string, reject: (error: Error) => void): void {
  worker.terminate();
  reject(new Error(message || "Binary mesh worker failed."));
}
