import type { PreviewModeValue } from "../../domain/PreviewModeValue";

export const DEFAULT_GRADIENT_PARAMETERS: Record<string, PreviewModeValue> = {
  gradient_mode: "density",
  gradient_coord_system: "cartesian",
  gradient_helical_enabled: false,
  gradient_helical_turns: 1,
  gradient_helical_soft: false,
  gradient_helical_softness: 1.1,
  cp_density: 30,
  gradient_profile_enabled: false,
  gradient_profile_axis: "z",
  gradient_profile_points: [],
  grad_x: false, x_start: 80, x_middle: null, x_end: 15,
  grad_y: false, y_start: 80, y_middle: null, y_end: 15,
  grad_z: true, z_start: 80, z_middle: null, z_end: 15,
};
