export type GradientAxis = "x" | "y" | "z";
export type GradientCoordinateSystem = "cartesian" | "cylindrical" | "spherical";

export const GRADIENT_AXES: readonly GradientAxis[] = ["x", "y", "z"];

const AXIS_LABELS: Record<GradientCoordinateSystem, Record<GradientAxis, string>> = {
  cartesian: { x: "X Axis", y: "Y Axis", z: "Z Axis" },
  cylindrical: { x: "Radial", y: "Axial", z: "Angular" },
  spherical: { x: "Radial", y: "Polar", z: "Azimuth" },
};

/** Normalize a browser Gradient coordinate-system value. */
export function gradientCoordinateSystem(value: string): GradientCoordinateSystem {
  if (value === "cylindrical" || value === "spherical") return value;
  return "cartesian";
}

/** Return the scientific axis label used by the selected coordinates. */
export function gradientAxisLabel(system: GradientCoordinateSystem, axis: GradientAxis): string {
  return AXIS_LABELS[system][axis];
}

/** Return control modes that the generation engine accepts for these coordinates. */
export function gradientControlModes(system: GradientCoordinateSystem): string[] {
  return system === "cartesian" ? ["density", "cell_pitch"] : ["density"];
}

