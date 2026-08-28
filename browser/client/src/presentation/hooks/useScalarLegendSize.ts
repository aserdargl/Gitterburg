import { useEffect, useState } from "react";

import { storageKey } from "../../branding/brandCatalog";
import type { ScalarLegendSizeKey } from "../../domain/ScalarLegendSize";
import {
  DEFAULT_SCALAR_LEGEND_SIZE,
  SCALAR_LEGEND_SIZE_OPTIONS,
} from "../constants/scalarLegendSizes";

const STORAGE_KEY = storageKey("scalar.legend.size.v1");

/** Persist the selected scalar-ruler size across browser sessions. */
export function useScalarLegendSize() {
  const [sizeKey, setSizeKey] = useState<ScalarLegendSizeKey>(loadSize);
  useEffect(() => localStorage.setItem(STORAGE_KEY, sizeKey), [sizeKey]);
  const size = SCALAR_LEGEND_SIZE_OPTIONS.find(option => option.key === sizeKey)
    ?? SCALAR_LEGEND_SIZE_OPTIONS[1];
  return { size, sizeKey, setSizeKey };
}

function loadSize(): ScalarLegendSizeKey {
  const stored = localStorage.getItem(STORAGE_KEY);
  const available = SCALAR_LEGEND_SIZE_OPTIONS.some(option => option.key === stored);
  return available ? stored as ScalarLegendSizeKey : DEFAULT_SCALAR_LEGEND_SIZE;
}
