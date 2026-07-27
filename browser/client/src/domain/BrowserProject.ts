import type { PreviewRequest } from "./PreviewRequest";
import { BROWSER_PROJECT_VERSION } from "./browserProjectConstants";

/** Browser-saveable Gitterburg workspace state. */
export interface BrowserProject {
  version: typeof BROWSER_PROJECT_VERSION;
  request: PreviewRequest;
}
