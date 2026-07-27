import type { EngineCapabilities } from "../domain/EngineCapabilities";
import type { FusionPreviewRequest } from "../domain/FusionPreviewRequest";
import type { OperationProgress } from "../domain/OperationProgress";
import type { PreviewMesh } from "../domain/PreviewMesh";
import type { PreviewRequest } from "../domain/PreviewRequest";

/** Port used by the presentation layer to access a Gitterburg engine. */
export interface EngineGateway {
  getCapabilities(): Promise<EngineCapabilities>;
  getGenerationProgress(): Promise<OperationProgress>;
  generatePreview(request: PreviewRequest): Promise<PreviewMesh>;
  generateModel(request: PreviewRequest): Promise<PreviewMesh>;
  generateFusionPreview(request: FusionPreviewRequest): Promise<PreviewMesh>;
  generateFusionModel(request: FusionPreviewRequest): Promise<PreviewMesh>;
}
