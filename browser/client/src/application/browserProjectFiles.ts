import type { BrowserProject } from "../domain/BrowserProject";
import type { PreviewRequest } from "../domain/PreviewRequest";
import { activeBrand } from "../branding/brandCatalog";
import {
  BROWSER_PROJECT_VERSION,
  SUPPORTED_BROWSER_PROJECT_VERSIONS,
} from "../domain/browserProjectConstants";

const PROJECT_FILE_NAME = `${activeBrand().key}-project.json`;

/** Download a browser workspace without changing desktop project files. */
export function saveBrowserProject(request: PreviewRequest): void {
  const project: BrowserProject = { version: BROWSER_PROJECT_VERSION, request };
  download(PROJECT_FILE_NAME, JSON.stringify(project, null, 2), "application/json");
}

/** Read and validate a browser workspace selected by the user. */
export async function openBrowserProject(file: File): Promise<BrowserProject> {
  const value = JSON.parse(await file.text()) as Partial<BrowserProject>;
  if (!isSupportedVersion(value.version) || !value.request) {
    throw new Error(`Unsupported ${activeBrand().displayName} project file.`);
  }
  return { version: BROWSER_PROJECT_VERSION, request: value.request };
}

function isSupportedVersion(version: unknown): boolean {
  return SUPPORTED_BROWSER_PROJECT_VERSIONS.some(candidate => candidate === version);
}

function download(name: string, content: string, type: string): void {
  const url = URL.createObjectURL(new Blob([content], { type }));
  const anchor = Object.assign(document.createElement("a"), { download: name, href: url });
  anchor.click();
  URL.revokeObjectURL(url);
}
