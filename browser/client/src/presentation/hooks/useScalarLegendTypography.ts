import { useEffect, useState } from "react";

import { storageKey } from "../../branding/brandCatalog";
import type { ScalarLegendTypography } from "../../domain/ScalarLegendTypography";
import {
  DEFAULT_SCALAR_LEGEND_TYPOGRAPHY,
  SCALAR_LEGEND_FONT_OPTIONS,
  SCALAR_LEGEND_FONT_SIZE_MAX,
  SCALAR_LEGEND_FONT_SIZE_MIN,
} from "../constants/scalarLegendTypography";
import { readStoredJson } from "../storage/readStoredJson";

const STORAGE_KEY = storageKey("scalar.legend.typography.v1");
const HEX_COLOR_PATTERN = /^#[0-9a-f]{6}$/i;

/** Persist typography shared by Gradient, Field, and CSA rulers. */
export function useScalarLegendTypography() {
  const [typography, setTypography] = useState(loadTypography);
  useEffect(() => localStorage.setItem(STORAGE_KEY, JSON.stringify(typography)), [typography]);
  const updateTypography = (changes: Partial<ScalarLegendTypography>) =>
    setTypography(current => normalizeTypography({ ...current, ...changes }));
  return { typography, updateTypography };
}

function loadTypography(): ScalarLegendTypography {
  const stored = readStoredJson<Partial<ScalarLegendTypography>>(STORAGE_KEY, {});
  return normalizeTypography({ ...DEFAULT_SCALAR_LEGEND_TYPOGRAPHY, ...stored });
}

function normalizeTypography(value: ScalarLegendTypography): ScalarLegendTypography {
  return {
    fontFamily: validFontFamily(value.fontFamily),
    fontSize: validFontSize(value.fontSize),
    color: HEX_COLOR_PATTERN.test(value.color) ? value.color : DEFAULT_SCALAR_LEGEND_TYPOGRAPHY.color,
    bold: value.bold === true,
    italic: value.italic === true,
  };
}

function validFontFamily(value: string): string {
  return SCALAR_LEGEND_FONT_OPTIONS.some(option => option.value === value)
    ? value : DEFAULT_SCALAR_LEGEND_TYPOGRAPHY.fontFamily;
}

function validFontSize(value: number): number {
  if (!Number.isFinite(value)) return DEFAULT_SCALAR_LEGEND_TYPOGRAPHY.fontSize;
  return Math.min(SCALAR_LEGEND_FONT_SIZE_MAX, Math.max(SCALAR_LEGEND_FONT_SIZE_MIN, value));
}
