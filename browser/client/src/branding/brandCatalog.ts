import type { BrandProfile } from "./BrandProfile";

const BRANDS: Record<BrandProfile["key"], BrandProfile> = {
  gitterburg: { key: "gitterburg", displayName: "Gitterburg" },
  kafes: { key: "kafes", displayName: "Kafes" },
};

/** Return the browser brand selected at build time. */
export function activeBrand(): BrandProfile {
  const key = String(import.meta.env.VITE_APP_BRAND ?? "gitterburg").toLowerCase();
  return BRANDS[key as BrandProfile["key"]] ?? BRANDS.gitterburg;
}

/** Return a brand-isolated browser storage key. */
export function storageKey(suffix: string): string {
  return `${activeBrand().key}.${suffix}`;
}

