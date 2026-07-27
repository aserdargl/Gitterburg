import type { BrowserSettings } from "../../domain/BrowserSettings";
import { NumericField } from "./NumericField";

interface SettingsDialogProps {
  open: boolean;
  settings: BrowserSettings;
  onChange: (settings: BrowserSettings) => void;
  onClose: () => void;
}

/** Render browser-relevant application and interface settings. */
export function SettingsDialog(props: SettingsDialogProps) {
  if (!props.open) return null;
  const update = <K extends keyof BrowserSettings>(key: K, value: BrowserSettings[K]) =>
    props.onChange({ ...props.settings, [key]: value });
  return (
    <div className="dialog-backdrop" role="presentation" onMouseDown={props.onClose}>
      <section className="settings-dialog" role="dialog" aria-modal="true" aria-label="Settings" onMouseDown={stop}>
        <header><strong>Settings</strong><button onClick={props.onClose}>Close</button></header>
        <SettingSelect settings={props.settings} onChange={update} />
        <SettingToggles settings={props.settings} onChange={update} />
        <FontSettings settings={props.settings} onChange={update} />
      </section>
    </div>
  );
}

function SettingSelect({ settings, onChange }: SettingProps) {
  return <section><h2>Appearance</h2><label className="select-field">Theme<select value={settings.theme} onChange={event => onChange("theme", event.target.value as BrowserSettings["theme"])}><option value="dark">Dark</option><option value="light">Light</option></select></label></section>;
}

function SettingToggles({ settings, onChange }: SettingProps) {
  return <section><h2>Interface</h2><Toggle label="Compact controls" value={settings.compact} onChange={value => onChange("compact", value)} /><Toggle label="Reduced motion" value={settings.reducedMotion} onChange={value => onChange("reducedMotion", value)} /><Toggle label="Keep sub-tabs open after selection" value={settings.keepSubTabsOpen} onChange={value => onChange("keepSubTabsOpen", value)} /></section>;
}

function FontSettings({ settings, onChange }: SettingProps) {
  return <section><h2>Navigation text</h2><NumericField label="Main tabs" value={settings.mainTabFontSize} unit="px" min={10} max={18} onChange={value => onChange("mainTabFontSize", value)} /><NumericField label="Sub-tabs" value={settings.subTabFontSize} unit="px" min={9} max={18} onChange={value => onChange("subTabFontSize", value)} /></section>;
}

function Toggle({ label, value, onChange }: { label: string; value: boolean; onChange: (value: boolean) => void }) {
  return <label className="toggle-field"><span>{label}</span><input type="checkbox" checked={value} onChange={event => onChange(event.target.checked)} /></label>;
}

function stop(event: React.MouseEvent): void {
  event.stopPropagation();
}

interface SettingProps {
  settings: BrowserSettings;
  onChange: <K extends keyof BrowserSettings>(key: K, value: BrowserSettings[K]) => void;
}
