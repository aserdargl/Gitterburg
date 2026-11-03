/** One physical control point in an Advanced Gradient profile. */
export interface GradientProfilePoint {
  position: number;
  density: number;
}

/** Values accepted by a shared-engine preview mode. */
export type PreviewModeValue = number | string | boolean | null | GradientProfilePoint[];
