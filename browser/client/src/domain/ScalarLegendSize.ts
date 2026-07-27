export type ScalarLegendSizeKey = "small" | "standard" | "large";

/** Dimensions controlled by the scalar-ruler right-click menu. */
export interface ScalarLegendSize {
  key: ScalarLegendSizeKey;
  label: string;
  height: number;
  barWidth: number;
}
