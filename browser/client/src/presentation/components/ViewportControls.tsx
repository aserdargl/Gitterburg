import { useRef, useState } from "react";

import type { CameraView } from "../../domain/CameraView";
import type { ScalarOverlayMode, ScalarPaletteMode } from "../three/scalarColorMap";
import { VIEWPORT_COLOR_TITLE, VIEWPORT_RENDER_LABEL, VIEWPORT_RENDER_TOOLTIP } from "../constants/uiConstants";
import { DisplaySettingsMenu } from "./DisplaySettingsMenu";
import { ViewportActionIcon, type ViewportActionIconName } from "./ViewportActionIcon";
import { ViewportRollIcon, type ViewportRollDirection } from "./ViewportRollIcon";

interface ViewportControlsProps {
  disabled: boolean;
  gridVisible: boolean;
  axesVisible: boolean;
  meshLineColor: string;
  meshLineOpacity: number;
  materialColor: string;
  scalarMode: ScalarOverlayMode | null;
  scalarPalette: ScalarPaletteMode;
  sectionVisible: boolean;
  highQuality: boolean;
  onView: (view: CameraView) => void;
  onRoll: (degrees: number) => void;
  onReset: () => void;
  onGrid: () => void;
  onAxes: () => void;
  onMeshLineColor: (color: string) => void;
  onMeshLineOpacity: (opacity: number) => void;
  onMaterialColor: (color: string) => void;
  onScalar: (mode: ScalarOverlayMode) => void;
  onScalarPalette: (mode: ScalarPaletteMode) => void;
  onSectionSettings: () => void;
  onHighQuality: () => void;
}

const NAMED_VIEWS: Array<[string, CameraView, string]> = [
  ["F", "front", "Front view"],
  ["B", "back", "Back view"],
  ["R", "right", "Right-side view"],
  ["L", "left", "Left-side view"],
  ["T", "top", "Top view"],
  ["D", "bottom", "Bottom view"],
  ["ISO", "iso", "Isometric view"],
];

const AXIS_VIEWS: Array<[string, CameraView]> = [
  ["X", "right"], ["X′", "left"], ["Y", "front"],
  ["Y′", "back"], ["Z", "top"], ["Z′", "bottom"],
];

const SCALAR_CONTROLS: Array<[ScalarOverlayMode, string, string]> = [
  ["gradient", "Gradient", "Show the generated diagnostic scalar"],
  ["csa", "CSA", "Show cross-sectional area variation along Z"],
  ["field", "Field", "Show the generating implicit field"],
];

/** Render desktop-compatible camera and display controls over the viewport. */
export function ViewportControls(props: ViewportControlsProps) {
  return (
    <aside className="viewport-controls" aria-label="Viewport controls">
      <ColorControl {...props} />
      <ControlGroup label="View">
        <RollControls {...props} /><NamedViewControls {...props} />
      </ControlGroup>
      <ControlGroup label="Axes"><AxisViewControls {...props} /></ControlGroup>
      <DisplayControlGroup {...props} />
    </aside>
  );
}

function DisplayControlGroup(props: ViewportControlsProps) {
  const [menuOpen, setMenuOpen] = useState(false);
  const titleRef = useRef<HTMLButtonElement>(null);
  return (
    <section className="viewport-control-group">
      <button ref={titleRef} className={menuOpen ? "viewport-group-title active" : "viewport-group-title"} title="Open display settings" aria-pressed={menuOpen} onClick={() => setMenuOpen(open => !open)}>Display &gt;</button>
      <DesktopDisplayControls {...props} />
      {menuOpen && <DisplaySettingsMenu {...props} anchorRef={titleRef} onClose={() => setMenuOpen(false)} />}
    </section>
  );
}

function ControlGroup(props: { label: string; children: React.ReactNode }) {
  return <section className="viewport-control-group"><strong>{props.label}</strong>{props.children}</section>;
}

function RollControls(props: ViewportControlsProps) {
  return <div className="control-pair"><RollButton direction="left" disabled={props.disabled} onClick={() => props.onRoll(90)} /><RollButton direction="right" disabled={props.disabled} onClick={() => props.onRoll(-90)} /></div>;
}

function NamedViewControls(props: ViewportControlsProps) {
  return <div className="view-grid">{NAMED_VIEWS.map(([label, view, title]) => <ControlButton key={label} label={label} title={title} wide={view === "iso"} disabled={props.disabled} onClick={() => props.onView(view)} />)}<ToggleButton label={VIEWPORT_RENDER_LABEL} title={VIEWPORT_RENDER_TOOLTIP} wide active={props.highQuality} disabled={props.disabled} onClick={props.onHighQuality} /></div>;
}

function AxisViewControls(props: ViewportControlsProps) {
  return <div className="view-grid">{AXIS_VIEWS.map(([label, view]) => <ControlButton key={label} label={label} title={`${label} axis view`} disabled={props.disabled} onClick={() => props.onView(view)} />)}</div>;
}

function DesktopDisplayControls(props: ViewportControlsProps) {
  return <div className="display-controls"><DisplaySceneActions {...props} /><ScalarControls {...props} /><ToggleButton label="Section" title="Open section plane controls" active={props.sectionVisible} disabled={props.disabled} onClick={props.onSectionSettings} /></div>;
}

function DisplaySceneActions(props: ViewportControlsProps) {
  return <div className="display-action-grid"><IconButton icon="grid" title="Show engineering grid" active={props.gridVisible} disabled={props.disabled} onClick={props.onGrid} /><IconButton icon="axes" title="Show world axes" active={props.axesVisible} disabled={props.disabled} onClick={props.onAxes} /><IconButton icon="fit" title="Fit model to view" disabled={props.disabled} onClick={props.onReset} /></div>;
}

function ScalarControls(props: ViewportControlsProps) {
  return <>{SCALAR_CONTROLS.map(([mode, label, title]) => <ToggleButton key={mode} label={label} title={title} active={props.scalarMode === mode} disabled={props.disabled} onClick={() => props.onScalar(mode)} />)}</>;
}

function ColorControl(props: ViewportControlsProps) {
  return <label className="viewport-color-action" title={VIEWPORT_COLOR_TITLE}><ViewportActionIcon name="color" /><input aria-label={VIEWPORT_COLOR_TITLE} type="color" value={props.materialColor} disabled={props.disabled} onChange={event => props.onMaterialColor(event.target.value)} /></label>;
}

function ToggleButton(props: { label: string; title?: string; wide?: boolean; active: boolean; disabled: boolean; onClick: () => void }) {
  const className = ["control-toggle", props.wide ? "wide" : "", props.active ? "active" : ""].filter(Boolean).join(" ");
  return <button className={className} title={props.title} disabled={props.disabled} aria-pressed={props.active} onClick={props.onClick}>{props.label}</button>;
}

function IconButton(props: { icon: ViewportActionIconName; title: string; active?: boolean; disabled: boolean; onClick: () => void }) {
  const className = props.active ? "control-button icon active" : "control-button icon";
  return <button className={className} title={props.title} aria-label={props.title} aria-pressed={props.active} disabled={props.disabled} onClick={props.onClick}><ViewportActionIcon name={props.icon} /></button>;
}

function RollButton(props: { direction: ViewportRollDirection; disabled: boolean; onClick: () => void }) {
  const title = `Roll view ${props.direction}`;
  return <button className="control-button roll" title={title} aria-label={title} disabled={props.disabled} onClick={props.onClick}><ViewportRollIcon direction={props.direction} /></button>;
}

function ControlButton(props: { label: string; title: string; disabled: boolean; onClick: () => void; wide?: boolean }) {
  return <button className={props.wide ? "control-button wide" : "control-button"} title={props.title} aria-label={props.title} disabled={props.disabled} onClick={props.onClick}>{props.label}</button>;
}
