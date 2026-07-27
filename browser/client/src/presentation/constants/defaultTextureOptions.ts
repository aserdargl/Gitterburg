import type { TextureOptions } from "../../domain/TextureOptions";
import { DEFAULT_TEXTURE_INTENSITY_MM } from "./texturePreviewLimits";

export const DEFAULT_TEXTURE_OPTIONS: TextureOptions = {
  operation: "relief",
  type: "stripes",
  intensity: DEFAULT_TEXTURE_INTENSITY_MM,
  scale: 3,
};
