import type { SectionAxis, SectionSettings } from "../../domain/SectionSettings";

export const SECTION_POSITION_MIN = 0;
export const SECTION_POSITION_MAX = 100;
export const SECTION_POSITION_STEP = 1;
export const SECTION_AXES: readonly SectionAxis[] = ["X", "Y", "Z"];
export const MATERIAL_CUT_COLOR = "material";
export const TETRA_SECTION_LINE_COLOR = 0x183b56;
export const TETRA_SECTION_LINE_OPACITY = 0.9;

export const DEFAULT_SECTION_SETTINGS: SectionSettings = {
  enabled: false,
  cap: false,
  axis: "Z",
  position: 50,
  cutColor: MATERIAL_CUT_COLOR,
};

export const SECTION_CUT_COLOR_OPTIONS = [
  ["Material", MATERIAL_CUT_COLOR],
  ["Gold", "#F2C94C"],
  ["Blue", "#2A4D78"],
  ["Green", "#47622C"],
  ["Red", "#9E3828"],
] as const;
