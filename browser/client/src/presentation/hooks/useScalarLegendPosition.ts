import { useEffect, useState } from "react";

import type { ScalarLegendPosition } from "../../domain/ScalarLegendPosition";
import { readStoredJson } from "../storage/readStoredJson";

const STORAGE_KEY = "gitterburg.scalar.legend.position.v1";

/** Persist the dragged scalar-ruler position across browser sessions. */
export function useScalarLegendPosition() {
  const [position, setPosition] = useState<ScalarLegendPosition | null>(loadPosition);
  useEffect(() => {
    if (position) localStorage.setItem(STORAGE_KEY, JSON.stringify(position));
  }, [position]);
  return { position, setPosition };
}

function loadPosition(): ScalarLegendPosition | null {
  const parsed = readStoredJson<Partial<ScalarLegendPosition>>(STORAGE_KEY, {});
  return isNormalized(parsed.x) && isNormalized(parsed.y)
    ? { x: parsed.x, y: parsed.y } as ScalarLegendPosition : null;
}

function isNormalized(value: unknown): value is number {
  return typeof value === "number" && Number.isFinite(value) && value >= 0 && value <= 1;
}
