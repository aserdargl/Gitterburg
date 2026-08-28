import type { MeshExportFormat } from "../domain/MeshExportFormat";
import type { OperationResult } from "../domain/OperationResult";
import type { PreviewMesh } from "../domain/PreviewMesh";
import type { PreviewRequest } from "../domain/PreviewRequest";
import { activeBrand } from "../branding/brandCatalog";
import { downloadFile } from "./fileDownload";
import { meshExportText } from "./meshTextExporters";
import { volumeMeshVtu } from "./volumeMeshTextExporter";

const EXPORTS_PATH = "/api/v1/exports";
const HIGH_RESOLUTION_EXPORTS_PATH = "/api/v1/high-resolution-exports";
const FILE_BASE = `${activeBrand().key}-model`;
const CONTENT_TYPES = { stl: "model/stl", obj: "model/obj", ply: "application/octet-stream", vtu: "application/vnd.vtk" };

/** Export a browser mesh through its format-specific adapter. */
export async function exportMesh(
  mesh: PreviewMesh,
  format: MeshExportFormat,
  request: typeof fetch,
  sourceRequest?: PreviewRequest,
): Promise<OperationResult> {
  if (format === "stl") {
    if (!sourceRequest) {
      return { success: false, error: "RAM-bounded high-resolution STL export is unavailable for Fusion." };
    }
    return exportHighResolutionStl(sourceRequest, request);
  }
  if (format === "vtu") {
    downloadFile(`${FILE_BASE}.vtu`, volumeMeshVtu(mesh), CONTENT_TYPES.vtu);
    return { success: true };
  }
  if (format === "step" || format === "3mf") return exportServerFormat(mesh, format, request);
  const content = meshExportText(mesh, format);
  downloadFile(`${FILE_BASE}.${format}`, content, CONTENT_TYPES[format]);
  return { success: true };
}

async function exportHighResolutionStl(
  sourceRequest: PreviewRequest,
  request: typeof fetch,
): Promise<OperationResult> {
  try {
    const response = await request(
      HIGH_RESOLUTION_EXPORTS_PATH,
      highResolutionRequest(sourceRequest),
    );
    if (!response.ok) return { success: false, error: await responseError(response) };
    const payload = await response.json() as { downloadUrl?: string };
    if (!payload.downloadUrl) return { success: false, error: "STL download was not prepared." };
    startNativeDownload(payload.downloadUrl);
    return { success: true };
  } catch (error) {
    return { success: false, error: error instanceof Error ? error.message : "STL export failed." };
  }
}

function startNativeDownload(url: string): void {
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = "";
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
}

async function exportServerFormat(mesh: PreviewMesh, format: "step" | "3mf", request: typeof fetch): Promise<OperationResult> {
  try {
    const response = await request(EXPORTS_PATH, exportRequest(mesh, format));
    if (!response.ok) return { success: false, error: await responseError(response) };
    downloadFile(`${FILE_BASE}.${format}`, await response.blob(), format === "step" ? "model/step" : "model/3mf");
    return { success: true };
  } catch (error) {
    return { success: false, error: error instanceof Error ? error.message : "Export failed." };
  }
}

function exportRequest(mesh: PreviewMesh, format: "step" | "3mf"): RequestInit {
  return {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      format,
      vertices: Array.from(mesh.vertices),
      indices: Array.from(mesh.indices),
    }),
  };
}

function highResolutionRequest(request: PreviewRequest): RequestInit {
  return {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ format: "stl", request }),
  };
}

async function responseError(response: Response): Promise<string> {
  try {
    const payload = await response.json();
    return payload.error ?? "Export failed.";
  } catch {
    return "Export failed.";
  }
}
