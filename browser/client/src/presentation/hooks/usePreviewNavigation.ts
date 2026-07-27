import { useMemo } from "react";

import type { NavigationTabCapability } from "../../domain/EngineCapabilities";
import type { EngineWorkspace } from "./useEngineWorkspace";
import {
  isPreviewModeAvailable,
  previewNavigationTabs,
  requestForFamily,
  requestForMode,
} from "../structureNavigationPolicy";
import { useWorkspaceNavigation } from "./useWorkspaceNavigation";

export interface PreviewNavigation {
  tabs: NavigationTabCapability[];
  activeTab: string;
  activeMode: string;
  selectTab: (tab: NavigationTabCapability) => void;
  selectMode: (mode: string) => void;
  isModeAvailable: (tab: string, mode: string) => boolean;
}

/** Synchronize visible structure tabs with the active preview request. */
export function usePreviewNavigation(workspace: EngineWorkspace): PreviewNavigation {
  const tabs = useMemo(() => previewNavigationTabs(workspace.capabilities), [workspace.capabilities]);
  const state = useWorkspaceNavigation(tabs, workspace.request.family);
  const selectTab = (tab: NavigationTabCapability) => selectFamilyTab(workspace, state, tab);
  const selectMode = (mode: string) => selectFamilyMode(workspace, state, mode);
  const isModeAvailable = (tab: string, mode: string) => isPreviewModeAvailable(workspace.capabilities, tab, mode);
  return { tabs, activeTab: state.activeTab, activeMode: state.activeMode, selectTab, selectMode, isModeAvailable };
}

function selectFamilyTab(
  workspace: EngineWorkspace,
  state: ReturnType<typeof useWorkspaceNavigation>,
  tab: NavigationTabCapability,
): void {
  state.selectTab(tab);
  workspace.updateRequest(requestForFamily(workspace.request, workspace.capabilities, tab.id));
}

function selectFamilyMode(
  workspace: EngineWorkspace,
  state: ReturnType<typeof useWorkspaceNavigation>,
  mode: string,
): void {
  state.selectMode(mode);
  workspace.updateRequest(requestForMode(workspace.request, workspace.capabilities, state.activeTab, mode));
}

