import { useMemo, useRef, useState, type CSSProperties } from "react";

import type { PreviewMesh } from "../../domain/PreviewMesh";
import type { ScalarLegendPosition } from "../../domain/ScalarLegendPosition";
import type { ScalarLegendSize } from "../../domain/ScalarLegendSize";
import type { ScalarLegendTypography } from "../../domain/ScalarLegendTypography";
import { useScalarLegendDrag } from "../hooks/useScalarLegendDrag";
import { useScalarLegendPosition } from "../hooks/useScalarLegendPosition";
import { useScalarLegendPrecision } from "../hooks/useScalarLegendPrecision";
import { useScalarLegendSize } from "../hooks/useScalarLegendSize";
import { useScalarLegendTitle } from "../hooks/useScalarLegendTitle";
import { useScalarLegendTypography } from "../hooks/useScalarLegendTypography";
import type { ScalarOverlayMode, ScalarPaletteMode } from "../three/scalarColorMap";
import { scalarPaletteColors } from "../three/scalarColorMap";
import { scalarLegendTicks } from "../three/scalarLegendScale";
import { ScalarLegendSettingsMenu } from "./ScalarLegendSettingsMenu";

interface ScalarColorBarProps {
  mesh: PreviewMesh;
  mode: ScalarOverlayMode;
  palette: ScalarPaletteMode;
}

/** Show the active viewport scalar scale without opening another window. */
export function ScalarColorBar(props: ScalarColorBarProps) {
  const defaultLabel = scalarLabel(props.mesh, props.mode);
  const legendTitle = useScalarLegendTitle(props.mode, defaultLabel);
  const background = colorBarGradient(props.mode, props.palette);
  const legendSize = useScalarLegendSize();
  const legendPrecision = useScalarLegendPrecision();
  const legendPosition = useScalarLegendPosition();
  const legendTypography = useScalarLegendTypography();
  const rulerRef = useRef<HTMLElement>(null);
  const drag = useScalarLegendDrag(rulerRef, legendPosition.setPosition);
  const ticks = useMemo(
    () => scalarLegendTicks(props.mesh, props.mode, legendPrecision.precision),
    [props.mesh, props.mode, legendPrecision.precision],
  );
  const [menuOpen, setMenuOpen] = useState(false);
  return (
    <aside
      ref={rulerRef} className="scalar-color-bar" aria-label={`${legendTitle.title} color bar`}
      title="Right-click to configure the color ruler"
      style={legendStyle(legendSize.size, legendPosition.position, legendTypography.typography)}
      onContextMenu={event => openSizeMenu(event, setMenuOpen)}
      {...drag}
    >
      <strong>{legendTitle.title}</strong>
      <div className="scalar-color-scale">
        <i className="scalar-color-ramp" style={{ background }} />
        <div className="scalar-color-ticks">{ticks.map(tick => <RulerTick key={`${tick.position}-${tick.label}`} {...tick} />)}</div>
      </div>
      {menuOpen && <ScalarLegendSettingsMenu
        size={legendSize.sizeKey}
        precision={legendPrecision.precision}
        title={legendTitle.title}
        typography={legendTypography.typography}
        onSizeChange={legendSize.setSizeKey}
        onPrecisionChange={legendPrecision.setPrecision}
        onTitleChange={legendTitle.setTitle}
        onTypographyChange={legendTypography.updateTypography}
        onClose={() => setMenuOpen(false)}
      />}
    </aside>
  );
}

function openSizeMenu(event: React.MouseEvent, setOpen: (open: boolean) => void): void {
  event.preventDefault();
  setOpen(true);
}

function legendStyle(size: ScalarLegendSize, position: ScalarLegendPosition | null,
  typography: ScalarLegendTypography): LegendStyle {
  const dimensions = {
    "--scalar-ruler-height": `${size.height}px`,
    "--scalar-ruler-width": `${size.barWidth}px`,
    "--scalar-ruler-font-family": typography.fontFamily,
    "--scalar-ruler-font-size": `${typography.fontSize}px`,
    "--scalar-ruler-font-color": typography.color,
    "--scalar-ruler-font-weight": typography.bold ? "700" : "400",
    "--scalar-ruler-font-style": typography.italic ? "italic" : "normal",
  };
  if (!position) return dimensions;
  return { ...dimensions, left: `${position.x * 100}%`, top: `${position.y * 100}%`,
    right: "auto", transform: "none" };
}

function RulerTick({ label, position }: { label: string; position: number }) {
  return <span style={{ bottom: `${position}%` }}><i /><em>{label}</em></span>;
}

function scalarLabel(mesh: PreviewMesh, mode: ScalarOverlayMode): string {
  if (mode === "gradient") return mesh.gradientLabel || "Gradient";
  if (mode === "field") return mesh.fieldLabel || "Field";
  return "Cross-sectional area";
}

function colorBarGradient(mode: ScalarOverlayMode, palette: ScalarPaletteMode): string {
  const colors = scalarPaletteColors(mode, palette);
  const stops = palette === "sharp" && mode !== "field" ? steppedStops(colors) : colors;
  return `linear-gradient(to top, ${stops.join(", ")})`;
}

function steppedStops(colors: readonly string[]): string[] {
  const size = 100 / colors.length;
  return colors.flatMap((color, index) => [`${color} ${index * size}%`, `${color} ${(index + 1) * size}%`]);
}

type LegendStyle = CSSProperties & {
  "--scalar-ruler-height": string;
  "--scalar-ruler-width": string;
  "--scalar-ruler-font-family": string;
  "--scalar-ruler-font-size": string;
  "--scalar-ruler-font-color": string;
  "--scalar-ruler-font-weight": string;
  "--scalar-ruler-font-style": string;
};
