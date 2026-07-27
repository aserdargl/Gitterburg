import type { ScalarLegendSize, ScalarLegendSizeKey } from "../../domain/ScalarLegendSize";

export const DEFAULT_SCALAR_LEGEND_SIZE: ScalarLegendSizeKey = "standard";

export const SCALAR_LEGEND_SIZE_OPTIONS: readonly ScalarLegendSize[] = [
  { key: "small", label: "Small", height: 120, barWidth: 14 },
  { key: "standard", label: "Standard", height: 152, barWidth: 18 },
  { key: "large", label: "Large", height: 200, barWidth: 24 },
];
