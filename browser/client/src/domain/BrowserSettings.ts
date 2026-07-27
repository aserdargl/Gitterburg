/** Browser-owned appearance and interaction preferences. */
export interface BrowserSettings {
  theme: "dark" | "light";
  compact: boolean;
  reducedMotion: boolean;
  keepSubTabsOpen: boolean;
  mainTabFontSize: number;
  subTabFontSize: number;
}
