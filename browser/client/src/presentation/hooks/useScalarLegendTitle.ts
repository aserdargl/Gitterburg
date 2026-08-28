import { useEffect, useState } from "react";

import { storageKey } from "../../branding/brandCatalog";
import type { ScalarOverlayMode } from "../three/scalarColorMap";
import { readStoredJson } from "../storage/readStoredJson";

const STORAGE_KEY = storageKey("scalar.legend.titles.v1");
type ScalarLegendTitles = Partial<Record<ScalarOverlayMode, string>>;

/** Persist a separate scalar-ruler title for every overlay mode. */
export function useScalarLegendTitle(mode: ScalarOverlayMode, fallback: string) {
  const [titles, setTitles] = useState<ScalarLegendTitles>(loadTitles);
  useEffect(() => localStorage.setItem(STORAGE_KEY, JSON.stringify(titles)), [titles]);
  const title = titles[mode] || fallback;
  const setTitle = (value: string) => setTitles(current => ({
    ...current,
    [mode]: value.trim() || fallback,
  }));
  return { title, setTitle };
}

function loadTitles(): ScalarLegendTitles {
  const parsed = readStoredJson<ScalarLegendTitles>(STORAGE_KEY, {});
  return parsed && typeof parsed === "object" ? parsed : {};
}
