import { VIEWPORT_PNG_NAME } from "./constants/uiConstants";
import type { PreviewScene } from "./three/PreviewScene";

/** Download the current viewport as a PNG when a preview scene exists. */
export function captureViewport(scene: PreviewScene | null): void {
  if (!scene) return;
  const anchor = document.createElement("a");
  anchor.download = VIEWPORT_PNG_NAME;
  anchor.href = scene.capturePng();
  anchor.click();
}

