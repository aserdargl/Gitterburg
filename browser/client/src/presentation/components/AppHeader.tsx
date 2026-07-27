import type { EngineCapabilities } from "../../domain/EngineCapabilities";

interface AppHeaderProps {
  capabilities: EngineCapabilities | null;
  onSettings?: () => void;
}

/** Render the stable application identity and engine state. */
export function AppHeader({ capabilities, onSettings }: AppHeaderProps) {
  return (
    <header className="app-header">
      <div className="brand-mark">G</div>
      <div className="brand-copy"><strong>Gitterburg</strong><span>Web workspace</span></div>
      <span className="build-badge">Viewport V2</span>
      <button className="settings-button" disabled={!onSettings} onClick={onSettings}>Settings</button>
      <div className="engine-badge"><i className={capabilities ? "online" : "offline"} />{capabilities?.engine ?? "engine offline"}</div>
    </header>
  );
}
