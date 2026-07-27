export type SectionAxis = "X" | "Y" | "Z";

/** Live section-plane settings supported by the browser viewport. */
export interface SectionSettings {
  enabled: boolean;
  cap: boolean;
  axis: SectionAxis;
  position: number;
  cutColor: string;
}

