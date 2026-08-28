import type { EngineCapabilities } from "../../domain/EngineCapabilities";
import { activeBrand } from "../../branding/brandCatalog";

interface AppHeaderProps {
  capabilities: EngineCapabilities | null;
  onSettings?: () => void;
}

/** Render the stable application identity and engine state. */
export function AppHeader({ capabilities, onSettings }: AppHeaderProps) {
  const brand = activeBrand();
  return (
    <header className="app-header">
      <div className="brand-mark">{brand.displayName[0]}</div>
      <div className="brand-copy"><strong>{brand.displayName}</strong><span>Web workspace</span></div>
      <span className="build-badge">Viewport V2</span>
      <button className="settings-button" disabled={!onSettings} onClick={onSettings}>Settings</button>
      <div className="engine-badge"><i className={capabilities ? "online" : "offline"} />{capabilities?.engine ?? "engine offline"}</div>
    </header>
  );
}
