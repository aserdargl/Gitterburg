import type {
  ScalarLegendPrecision,
  ScalarLegendPrecisionOption,
} from "../../domain/ScalarLegendPrecision";

export const DEFAULT_SCALAR_LEGEND_PRECISION: ScalarLegendPrecision = 2;

export const SCALAR_LEGEND_PRECISION_OPTIONS: readonly ScalarLegendPrecisionOption[] = [
  { value: 0, label: "Integer" },
  { value: 1, label: "1 decimal" },
  { value: 2, label: "2 decimals" },
  { value: 3, label: "3 decimals" },
  { value: 4, label: "4 decimals" },
];

