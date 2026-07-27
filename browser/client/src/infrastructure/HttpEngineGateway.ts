import type { EngineGateway } from "../application/EngineGateway";
import type { MeshDecoder } from "../application/MeshDecoder";
import type { EngineCapabilities } from "../domain/EngineCapabilities";
import type { FusionPreviewRequest } from "../domain/FusionPreviewRequest";
import type { OperationProgress } from "../domain/OperationProgress";
import type { PreviewMesh } from "../domain/PreviewMesh";
import type { PreviewRequest } from "../domain/PreviewRequest";

const CAPABILITIES_PATH = "/api/v1/capabilities";
const PREVIEWS_PATH = "/api/v1/previews";
const MODELS_PATH = "/api/v1/models";
const FUSION_PREVIEWS_PATH = "/api/v1/fusion-previews";
const FUSION_MODELS_PATH = "/api/v1/fusion-models";
const PROGRESS_PATH = "/api/v1/progress";
const JSON_HEADERS = { "Content-Type": "application/json" };

export class HttpEngineGateway implements EngineGateway {
  public constructor(
    private readonly request: typeof fetch,
    private readonly meshDecoder: MeshDecoder,
  ) {}

  /** Load the versioned capabilities exposed by the engine. */
  public async getCapabilities(): Promise<EngineCapabilities> {
    return this.readJson<EngineCapabilities>(await this.request(CAPABILITIES_PATH));
  }

  /** Read the current production-engine generation stage. */
  public async getGenerationProgress(): Promise<OperationProgress> {
    return this.readJson<OperationProgress>(await this.request(PROGRESS_PATH));
  }

  /** Generate a Rust-accelerated preview as worker-decoded binary arrays. */
  public async generatePreview(request: PreviewRequest): Promise<PreviewMesh> {
    return this.generateBinary(PREVIEWS_PATH, request);
  }

  /** Generate a full-resolution model using the requested mesh spacing. */
  public async generateModel(request: PreviewRequest): Promise<PreviewMesh> {
    return this.generateBinary(MODELS_PATH, request);
  }

  /** Generate a real two-structure Fusion preview. */
  public async generateFusionPreview(request: FusionPreviewRequest): Promise<PreviewMesh> {
    return this.generateBinary(FUSION_PREVIEWS_PATH, request);
  }

  /** Generate a full-resolution Fusion model. */
  public async generateFusionModel(request: FusionPreviewRequest): Promise<PreviewMesh> {
    return this.generateBinary(FUSION_MODELS_PATH, request);
  }

  private async generateBinary(path: string, request: PreviewRequest): Promise<PreviewMesh> {
    const response = await this.request(path, postRequest(request));
    if (!response.ok) throw new Error(await responseError(response));
    return this.meshDecoder.decode(await response.arrayBuffer());
  }

  private async readJson<T>(response: Response): Promise<T> {
    const payload = await response.json();
    if (!response.ok) throw new Error(payload.error ?? "Engine request failed.");
    return payload as T;
  }
}

function postRequest(request: PreviewRequest): RequestInit {
  return { method: "POST", headers: JSON_HEADERS, body: JSON.stringify(request) };
}

async function responseError(response: Response): Promise<string> {
  const payload = await response.json();
  return payload.error ?? "Engine request failed.";
}
