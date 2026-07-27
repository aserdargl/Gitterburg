import type React from "react";

import type { SectionSettings } from "../../domain/SectionSettings";
import type { PreviewScene } from "../three/PreviewScene";
import type { ScalarOverlayMode } from "../three/scalarColorMap";
import type { ScalarPaletteMode } from "../three/scalarColorMap";
import type { PreviewDisplayState } from "./PreviewDisplayState";

type DisplaySetter = React.Dispatch<React.SetStateAction<PreviewDisplayState>>;

interface DisplayActionContext {
  display: PreviewDisplayState;
  setDisplay: DisplaySetter;
  sceneRef: React.MutableRefObject<PreviewScene | null>;
  colorRef: React.MutableRefObject<string>;
}

/** Build display commands backed by one shared preview scene state. */
export function previewDisplayActions(context: DisplayActionContext) {
  return {
    toggle: toggleAction(context),
    toggleScalar: scalarAction(context),
    setSectionSettings: sectionSettingsAction(context),
    toggleHighQuality: qualityAction(context),
    toggleVisualRefinement: visualRefinementAction(context),
    setMaterialColor: colorAction(context),
    setMeshLineColor: meshLineColorAction(context),
    setMeshLineOpacity: meshLineOpacityAction(context),
    setScalarPalette: scalarPaletteAction(context),
  };
}

function toggleAction(context: DisplayActionContext) {
  return (key: "grid" | "axes" | "wireframe", action: (visible: boolean) => void) => {
    const visible = !context.display[key];
    context.setDisplay(current => ({ ...current, [key]: visible }));
    action(visible);
  };
}

function scalarAction(context: DisplayActionContext) {
  return (mode: ScalarOverlayMode) => {
    const next = context.display.scalarMode === mode ? null : mode;
    context.setDisplay(current => ({ ...current, scalarMode: next }));
    context.sceneRef.current?.setScalarOverlay(next);
  };
}

function sectionSettingsAction(context: DisplayActionContext) {
  return (settings: SectionSettings) => {
    context.setDisplay(current => ({ ...current, section: settings }));
    context.sceneRef.current?.setSectionSettings(settings);
  };
}

function qualityAction(context: DisplayActionContext) {
  return () => {
    const visible = !context.display.highQuality;
    context.setDisplay(current => ({ ...current, highQuality: visible }));
    context.sceneRef.current?.setHighQuality(visible);
  };
}

function visualRefinementAction(context: DisplayActionContext) {
  return () => {
    const visible = !context.display.visualRefinement;
    context.setDisplay(current => ({ ...current, visualRefinement: visible }));
    context.sceneRef.current?.setVisualRefinement(visible);
  };
}

function colorAction(context: DisplayActionContext) {
  return (color: string) => {
    context.colorRef.current = color;
    context.setDisplay(current => ({ ...current, materialColor: color }));
    context.sceneRef.current?.setMaterialColor(color);
  };
}

function meshLineColorAction(context: DisplayActionContext) {
  return (color: string) => {
    context.setDisplay(current => ({ ...current, meshLineColor: color }));
    context.sceneRef.current?.setMeshLineColor(color);
  };
}

function meshLineOpacityAction(context: DisplayActionContext) {
  return (opacity: number) => {
    context.setDisplay(current => ({ ...current, meshLineOpacity: opacity }));
    context.sceneRef.current?.setMeshLineOpacity(opacity);
  };
}

function scalarPaletteAction(context: DisplayActionContext) {
  return (scalarPalette: ScalarPaletteMode) => {
    context.setDisplay(current => ({ ...current, scalarPalette }));
    context.sceneRef.current?.setScalarPalette(scalarPalette);
  };
}
