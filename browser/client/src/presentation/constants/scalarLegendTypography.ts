import type { ScalarLegendTypography } from "../../domain/ScalarLegendTypography";

export const SCALAR_LEGEND_FONT_SIZE_MIN = 8;
export const SCALAR_LEGEND_FONT_SIZE_MAX = 24;

export const SCALAR_LEGEND_FONT_OPTIONS = [
  { label: "Monospace", value: "ui-monospace, monospace" },
  { label: "Segoe UI", value: "\"Segoe UI\", sans-serif" },
  { label: "Arial", value: "Arial, sans-serif" },
  { label: "Georgia", value: "Georgia, serif" },
  { label: "Verdana", value: "Verdana, sans-serif" },
] as const;

export const DEFAULT_SCALAR_LEGEND_TYPOGRAPHY: ScalarLegendTypography = {
  fontFamily: SCALAR_LEGEND_FONT_OPTIONS[0].value,
  fontSize: 9,
  color: "#111814",
  bold: false,
  italic: false,
};

