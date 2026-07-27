import { useEffect, useState } from "react";

import type { NavigationTabCapability } from "../../domain/EngineCapabilities";

export interface WorkspaceNavigationState {
  activeTab: string;
  activeMode: string;
  selectTab: (tab: NavigationTabCapability) => void;
  selectMode: (mode: string) => void;
}

/** Keep browser navigation synchronized with the engine-owned desktop catalog. */
export function useWorkspaceNavigation(
  tabs: NavigationTabCapability[],
  preferredTab: string,
): WorkspaceNavigationState {
  const [activeTab, setActiveTab] = useState("");
  const [activeMode, setActiveMode] = useState("");
  useEffect(() => initialize(tabs, preferredTab, activeTab, setActiveTab, setActiveMode), [tabs, preferredTab, activeTab]);
  const selectTab = (tab: NavigationTabCapability) => {
    setActiveTab(tab.id);
    setActiveMode(tab.subTabs[0]?.id ?? "");
  };
  return { activeTab, activeMode, selectTab, selectMode: setActiveMode };
}

function initialize(
  tabs: NavigationTabCapability[],
  preferredTab: string,
  activeTab: string,
  setTab: (value: string) => void,
  setMode: (value: string) => void,
): void {
  const first = tabs.find(tab => tab.id === preferredTab) ?? tabs[0];
  if (!first || activeTab) return;
  setTab(first.id);
  setMode(first.subTabs[0]?.id ?? "");
}
