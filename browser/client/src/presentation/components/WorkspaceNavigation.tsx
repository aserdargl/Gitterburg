import { useState, type ReactNode } from "react";

import type { NavigationTabCapability } from "../../domain/EngineCapabilities";

interface WorkspaceNavigationProps {
  tabs: NavigationTabCapability[];
  activeTab: string;
  activeMode: string;
  onTabChange: (tab: NavigationTabCapability) => void;
  onModeChange: (mode: string) => void;
  isModeAvailable: (tabId: string, modeId: string) => boolean;
  keepSubTabsOpen: boolean;
  children?: ReactNode;
  endActions?: ReactNode;
}

/** Render desktop-sourced main tabs and their complete sub-tab catalog. */
export function WorkspaceNavigation(props: WorkspaceNavigationProps) {
  const [expandedTab, setExpandedTab] = useState<string | null>(null);
  const visibleTab = expandedTab ?? (props.keepSubTabsOpen ? props.activeTab : null);
  const active = props.tabs.find(tab => tab.id === visibleTab);
  return (
    <div className="workspace-navigation-shell">
      <div className="workspace-navigation">{props.children}<TabRow {...props} onExpand={setExpandedTab} /></div>
      {active && <SubTabStrip {...props} tab={active} onSelect={() => closeAfterSelection(props, setExpandedTab)} />}
    </div>
  );
}

function TabRow(props: WorkspaceNavigationProps & { onExpand: (tabId: string) => void }) {
  return <nav className="main-tab-row" aria-label="Main modes">{props.tabs.map(tab =>
    <button className={`tab-${tab.id} ${tab.id === props.activeTab ? "active" : ""}`} key={tab.id} onClick={() => selectTab(props, tab)}>{tab.label}</button>,
  )}</nav>;
}

function SubTabStrip(props: WorkspaceNavigationProps & { tab: NavigationTabCapability; onSelect: () => void }) {
  return (
    <nav className="sub-tab-strip" aria-label={`${props.tab.label} options`}>
      <div className="sub-tab-list">{props.tab.subTabs.map(mode => {
        const available = props.isModeAvailable(props.tab.id, mode.id);
        return <button className={mode.id === props.activeMode ? "active" : ""} disabled={!available} title={available ? mode.label : `${mode.label} - Desktop only`} key={mode.id} onClick={() => selectMode(props, mode.id)}>{mode.label}</button>;
      })}</div>
      {props.endActions}
    </nav>
  );
}

function selectTab(props: WorkspaceNavigationProps & { onExpand: (tabId: string) => void }, tab: NavigationTabCapability): void {
  props.onTabChange(tab);
  props.onExpand(tab.id);
}

function selectMode(props: WorkspaceNavigationProps & { onSelect: () => void }, mode: string): void {
  props.onModeChange(mode);
  props.onSelect();
}

function closeAfterSelection(
  props: WorkspaceNavigationProps,
  setExpandedTab: (tabId: string | null) => void,
): void {
  if (!props.keepSubTabsOpen) setExpandedTab(null);
}
