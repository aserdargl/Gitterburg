export type ScalarLegendPrecision = 0 | 1 | 2 | 3 | 4;

/** A selectable decimal precision for scalar-ruler labels. */
export interface ScalarLegendPrecisionOption {
  value: ScalarLegendPrecision;
  label: string;
}

