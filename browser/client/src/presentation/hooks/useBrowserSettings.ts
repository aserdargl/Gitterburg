import { useEffect, useState } from "react";

import { storageKey } from "../../branding/brandCatalog";
import type { BrowserSettings } from "../../domain/BrowserSettings";
import { DEFAULT_BROWSER_SETTINGS } from "../constants/defaultBrowserSettings";

const STORAGE_KEY = storageKey("browser.settings.v2");
const LEGACY_STORAGE_KEY = storageKey("browser.settings.v1");

/** Persist browser appearance settings and apply them from one source. */
export function useBrowserSettings() {
  const [settings, setSettings] = useState(loadSettings);
  useEffect(() => applySettings(settings), [settings]);
  useEffect(() => localStorage.setItem(STORAGE_KEY, JSON.stringify(settings)), [settings]);
  return { settings, updateSettings: setSettings };
}

function loadSettings(): BrowserSettings {
  const current = readSettings(STORAGE_KEY);
  if (current) return { ...DEFAULT_BROWSER_SETTINGS, ...current };
  const legacy = readSettings(LEGACY_STORAGE_KEY);
  if (!legacy) return DEFAULT_BROWSER_SETTINGS;
  return { ...DEFAULT_BROWSER_SETTINGS, ...legacy, theme: "light" };
}

function readSettings(key: string): Partial<BrowserSettings> | null {
  const stored = localStorage.getItem(key);
  if (!stored) return null;
  try { return JSON.parse(stored); }
  catch { return null; }
}

function applySettings(settings: BrowserSettings): void {
  const root = document.documentElement;
  root.dataset.theme = settings.theme;
  root.classList.toggle("compact", settings.compact);
  root.classList.toggle("reduced-motion", settings.reducedMotion);
  root.style.setProperty("--main-tab-font", `${settings.mainTabFontSize}px`);
  root.style.setProperty("--sub-tab-font", `${settings.subTabFontSize}px`);
}
