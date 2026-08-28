import { useEffect, useState } from "react";

import { storageKey } from "../../branding/brandCatalog";
import type { ScalarLegendPrecision } from "../../domain/ScalarLegendPrecision";
import {
  DEFAULT_SCALAR_LEGEND_PRECISION,
  SCALAR_LEGEND_PRECISION_OPTIONS,
} from "../constants/scalarLegendPrecisions";

const STORAGE_KEY = storageKey("scalar.legend.precision.v1");

/** Persist the selected scalar-ruler precision across browser sessions. */
export function useScalarLegendPrecision() {
  const [precision, setPrecision] = useState<ScalarLegendPrecision>(loadPrecision);
  useEffect(() => localStorage.setItem(STORAGE_KEY, precision.toString()), [precision]);
  return { precision, setPrecision };
}

function loadPrecision(): ScalarLegendPrecision {
  const saved = localStorage.getItem(STORAGE_KEY);
  if (saved === null) return DEFAULT_SCALAR_LEGEND_PRECISION;
  const stored = Number(saved);
  const option = SCALAR_LEGEND_PRECISION_OPTIONS.find(item => item.value === stored);
  return option?.value ?? DEFAULT_SCALAR_LEGEND_PRECISION;
}
