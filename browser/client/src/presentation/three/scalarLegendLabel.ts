import type { ScalarLegendPrecision } from "../../domain/ScalarLegendPrecision";

/** Format one scalar-ruler label with the selected decimal precision. */
export function formatScalarLabel(
  value: number,
  precision: ScalarLegendPrecision,
): string {
  return value.toFixed(precision);
}

