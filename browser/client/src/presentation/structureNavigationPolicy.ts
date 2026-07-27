import type {
  EngineCapabilities,
  NavigationTabCapability,
  PreviewFamilyCapabilities,
} from "../domain/EngineCapabilities";
import type { PreviewRequest } from "../domain/PreviewRequest";
import { POROUS_FAMILY } from "./constants/previewFamilies";
import { defaultModeParameters } from "./constants/defaultModeParameters";

const BROWSER_WORKSPACE_KEYS = new Set(["fusion", "texture"]);
const BROWSER_WORKSPACE_MODES: Readonly<Record<string, readonly string[]>> = {
  fusion: ["Fusion"],
  texture: ["Texture Studio", "Pattern"],
};

/** Return every desktop navigation tab while capabilities govern mode actions. */
export function previewNavigationTabs(
  capabilities: EngineCapabilities | null,
): NavigationTabCapability[] {
  return capabilities?.navigation?.tabs ?? [];
}

/** Return whether a family sub-tab has a real browser generation path. */
export function isPreviewModeAvailable(
  capabilities: EngineCapabilities | null,
  tabId: string,
  modeId: string,
): boolean {
  if (BROWSER_WORKSPACE_KEYS.has(tabId)) {
    return BROWSER_WORKSPACE_MODES[tabId]?.includes(modeId) ?? false;
  }
  const family = findFamily(capabilities, tabId);
  if (!family) return false;
  if (tabId === POROUS_FAMILY) return family.structures.includes(modeId);
  return family.modes?.includes(modeId) ?? modeId === family.mode;
}

/** Switch the preview request to the selected family tab. */
export function requestForFamily(
  request: PreviewRequest,
  capabilities: EngineCapabilities | null,
  familyKey: string,
): PreviewRequest {
  const family = findFamily(capabilities, familyKey);
  if (!family) return request;
  return {
    ...request,
    family: family.family,
    structure: family.structures[0] ?? request.structure,
    morphology: family.morphologies[0] ?? "",
    mode: family.mode,
    modeParameters: defaultModeParameters(family.mode),
  };
}

/** Apply a sub-tab when it maps to a real family generation mode. */
export function requestForMode(
  request: PreviewRequest,
  capabilities: EngineCapabilities | null,
  tabId: string,
  modeId: string,
): PreviewRequest {
  if (!isPreviewModeAvailable(capabilities, tabId, modeId)) return request;
  if (tabId === POROUS_FAMILY) return { ...request, structure: modeId };
  return { ...request, mode: modeId, modeParameters: defaultModeParameters(modeId) };
}

function findFamily(
  capabilities: EngineCapabilities | null,
  familyKey: string,
): PreviewFamilyCapabilities | undefined {
  return capabilities?.preview.families.find(item => item.family === familyKey);
}
