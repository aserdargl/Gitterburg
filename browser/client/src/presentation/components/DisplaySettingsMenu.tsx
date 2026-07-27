import { useEffect, useRef } from "react";
import { createPortal } from "react-dom";

import {
  DISPLAY_MENU_GAP,
  DISPLAY_MENU_HEIGHT,
  DISPLAY_MENU_VIEWPORT_MARGIN,
  MAX_MESH_LINE_OPACITY,
  MIN_MESH_LINE_OPACITY,
  SCALAR_PALETTE_OPTIONS,
} from "../constants/displaySettingsConstants";
import type { ScalarPaletteMode } from "../three/scalarColorMap";

interface DisplaySettingsMenuProps {
  anchorRef: React.RefObject<HTMLButtonElement | null>;
  meshLineColor: string;
  meshLineOpacity: number;
  scalarPalette: ScalarPaletteMode;
  onMeshLineColor: (color: string) => void;
  onMeshLineOpacity: (opacity: number) => void;
  onScalarPalette: (palette: ScalarPaletteMode) => void;
  onClose: () => void;
}

/** Render browser-supported settings from the desktop Display title menu. */
export function DisplaySettingsMenu(props: DisplaySettingsMenuProps) {
  const menuRef = useRef<HTMLDivElement>(null);
  const position = menuPosition(props.anchorRef);
  useMenuDismissal(menuRef, props.anchorRef, props.onClose);
  return createPortal(
    <div ref={menuRef} className="display-settings-menu" style={position} role="menu" aria-label="Display settings">
      <MenuHeader onClose={props.onClose} />
      <MeshLineSettings {...props} />
      <ScalarPaletteSettings {...props} />
    </div>,
    document.body,
  );
}

function MenuHeader({ onClose }: { onClose: () => void }) {
  return <header><strong>Display settings</strong><button aria-label="Close display settings" onClick={onClose}>×</button></header>;
}

function MeshLineSettings(props: DisplaySettingsMenuProps) {
  return (
    <fieldset>
      <legend>Mesh lines</legend>
      <label className="display-setting-row"><span>Color</span><input aria-label="Mesh line color" type="color" value={props.meshLineColor} onChange={event => props.onMeshLineColor(event.target.value)} /></label>
      <label className="display-setting-slider"><span>Opacity</span><input aria-label="Mesh line opacity" type="range" min={MIN_MESH_LINE_OPACITY} max={MAX_MESH_LINE_OPACITY} value={props.meshLineOpacity} onChange={event => props.onMeshLineOpacity(Number(event.target.value))} /><output>{props.meshLineOpacity}%</output></label>
      <small>Dense meshes automatically soften line opacity.</small>
    </fieldset>
  );
}

function ScalarPaletteSettings(props: DisplaySettingsMenuProps) {
  return (
    <fieldset>
      <legend>Scalar palette</legend>
      <div className="display-palette-options">{SCALAR_PALETTE_OPTIONS.map(option => <button key={option.value} className={props.scalarPalette === option.value ? "active" : ""} aria-pressed={props.scalarPalette === option.value} onClick={() => props.onScalarPalette(option.value)}>{option.label}</button>)}</div>
    </fieldset>
  );
}

function useMenuDismissal(
  ref: React.RefObject<HTMLDivElement | null>,
  anchorRef: React.RefObject<HTMLButtonElement | null>,
  onClose: () => void,
): void {
  useEffect(() => {
    const dismiss = (event: PointerEvent) => {
      const target = event.target as Node;
      if (!ref.current?.contains(target) && !anchorRef.current?.contains(target)) onClose();
    };
    document.addEventListener("pointerdown", dismiss);
    return () => document.removeEventListener("pointerdown", dismiss);
  }, [anchorRef, onClose, ref]);
}

function menuPosition(anchorRef: React.RefObject<HTMLButtonElement | null>): React.CSSProperties {
  const bounds = anchorRef.current?.getBoundingClientRect();
  if (!bounds) return {};
  const topLimit = window.innerHeight - DISPLAY_MENU_HEIGHT - DISPLAY_MENU_VIEWPORT_MARGIN;
  return {
    right: window.innerWidth - bounds.left + DISPLAY_MENU_GAP,
    top: Math.max(DISPLAY_MENU_VIEWPORT_MARGIN, Math.min(bounds.top, topLimit)),
  };
}
