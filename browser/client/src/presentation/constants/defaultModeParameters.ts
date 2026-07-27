import type { PreviewModeValue } from "../../domain/PreviewModeValue";
import { DEFAULT_ANISOTROPIC_PARAMETERS } from "./defaultAnisotropicParameters";
import { DEFAULT_GRADIENT_PARAMETERS } from "./defaultGradientParameters";

const MODE_DEFAULTS: Readonly<Record<string, Record<string, PreviewModeValue>>> = {
  Gradient: DEFAULT_GRADIENT_PARAMETERS,
  Anisotropic: DEFAULT_ANISOTROPIC_PARAMETERS,
};

/** Return an independent default parameter set for one browser mode. */
export function defaultModeParameters(mode: string): Record<string, PreviewModeValue> {
  return { ...(MODE_DEFAULTS[mode] ?? {}) };
}

