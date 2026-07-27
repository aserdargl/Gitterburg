import { useEffect } from "react";
import { createPortal } from "react-dom";

import type { SectionAxis, SectionSettings } from "../../domain/SectionSettings";
import {
  SECTION_AXES,
  SECTION_CUT_COLOR_OPTIONS,
  SECTION_POSITION_MAX,
  SECTION_POSITION_MIN,
  SECTION_POSITION_STEP,
} from "../constants/sectionSettingsOptions";
import { ensureSectionWindowRoot } from "../sectionFloatingWindow";
import { NumericField } from "./NumericField";

interface SectionSettingsWindowProps {
  popup: Window | null;
  settings: SectionSettings;
  onChange: (settings: SectionSettings) => void;
  onClose: () => void;
}

/** Render live Section controls in a separate floating browser window. */
export function SectionSettingsWindow(props: SectionSettingsWindowProps) {
  useFloatingWindowClose(props.popup, props.onClose);
  if (!props.popup || props.popup.closed) return null;
  return createPortal(<SectionSettingsPanel {...props} />, ensureSectionWindowRoot(props.popup));
}

function SectionSettingsPanel(props: SectionSettingsWindowProps) {
  const update = <K extends keyof SectionSettings>(key: K, value: SectionSettings[K]) =>
    props.onChange({ ...props.settings, [key]: value });
  return (
    <main className="section-settings-panel" aria-label="Section controls">
      <PanelHeader onClose={() => closeWindow(props.popup, props.onClose)} />
      <SectionSettingsBody settings={props.settings} onChange={update} />
      <footer>Changes are applied live to the viewport.</footer>
    </main>
  );
}

function SectionSettingsBody({ settings, onChange }: SectionSettingProps) {
  return <div className="section-settings-body">
    <VisibilitySettings settings={settings} onChange={onChange} />
    <AxisSettings axis={settings.axis} onChange={axis => onChange("axis", axis)} />
    <PositionSettings value={settings.position} onChange={value => onChange("position", value)} />
    <CutColorSettings value={settings.cutColor} onChange={value => onChange("cutColor", value)} />
  </div>;
}

function useFloatingWindowClose(popup: Window | null, onClose: () => void): void {
  useEffect(() => {
    if (!popup) return undefined;
    popup.addEventListener("pagehide", onClose);
    return () => popup.removeEventListener("pagehide", onClose);
  }, [popup, onClose]);
}

function closeWindow(popup: Window | null, onClose: () => void): void {
  if (popup && !popup.closed) popup.close();
  onClose();
}

function PanelHeader({ onClose }: { onClose: () => void }) {
  return <header><div><strong>Section</strong><small>Live clipping plane</small></div><button aria-label="Close Section controls" onClick={onClose}>Close</button></header>;
}

function VisibilitySettings({ settings, onChange }: SectionSettingProps) {
  return <section><h2>Visibility</h2><Toggle label="Cut model" value={settings.enabled} onChange={value => onChange("enabled", value)} /><Toggle label="Fill cut face" value={settings.cap} disabled={!settings.enabled} onChange={value => onChange("cap", value)} /></section>;
}

function AxisSettings({ axis, onChange }: { axis: SectionAxis; onChange: (axis: SectionAxis) => void }) {
  return <section><h2>Cut direction</h2><div className="axis-choice">{SECTION_AXES.map(value => <button key={value} className={axis === value ? "active" : ""} aria-pressed={axis === value} onClick={() => onChange(value)}>{value}</button>)}</div></section>;
}

function PositionSettings({ value, onChange }: { value: number; onChange: (value: number) => void }) {
  return <section className="section-position-settings"><h2>Plane position</h2><input className="section-position-slider" aria-label="Section position" type="range" min={SECTION_POSITION_MIN} max={SECTION_POSITION_MAX} step={SECTION_POSITION_STEP} value={value} onChange={event => onChange(Number(event.target.value))} /><div className="section-slider-scale"><span>0%</span><span>100%</span></div><NumericField label="Exact position" value={value} unit="%" min={SECTION_POSITION_MIN} max={SECTION_POSITION_MAX} step={SECTION_POSITION_STEP} onChange={onChange} /></section>;
}

function CutColorSettings({ value, onChange }: { value: string; onChange: (value: string) => void }) {
  return <section className="section-color-settings"><h2>Cut face</h2><label className="select-field">Color<select value={value} onChange={event => onChange(event.target.value)}>{SECTION_CUT_COLOR_OPTIONS.map(([label, color]) => <option key={color} value={color}>{label}</option>)}</select></label></section>;
}

function Toggle(props: { label: string; value: boolean; disabled?: boolean; onChange: (value: boolean) => void }) {
  return <label className="toggle-field"><span>{props.label}</span><input role="switch" type="checkbox" checked={props.value} disabled={props.disabled} onChange={event => props.onChange(event.target.checked)} /></label>;
}

interface SectionSettingProps {
  settings: SectionSettings;
  onChange: <K extends keyof SectionSettings>(key: K, value: SectionSettings[K]) => void;
}
