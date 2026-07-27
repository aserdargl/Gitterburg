import type { ScalarLegendTypography } from "../../domain/ScalarLegendTypography";
import {
  SCALAR_LEGEND_FONT_OPTIONS,
  SCALAR_LEGEND_FONT_SIZE_MAX,
  SCALAR_LEGEND_FONT_SIZE_MIN,
} from "../constants/scalarLegendTypography";

export interface ScalarLegendTypographySectionProps {
  typography: ScalarLegendTypography;
  onTypographyChange: (changes: Partial<ScalarLegendTypography>) => void;
}

/** Render the shared typography controls for every scalar ruler. */
export function ScalarLegendTypographySection(props: ScalarLegendTypographySectionProps) {
  return (
    <section className="scalar-ruler-typography" aria-label="Ruler typography">
      <strong>Typography</strong>
      <FontFamilyField {...props} />
      <FontSizeField {...props} />
      <FontColorField {...props} />
      <FontStyleButtons {...props} />
    </section>
  );
}

function FontFamilyField(props: ScalarLegendTypographySectionProps) {
  return <label><span>Font</span><select aria-label="Ruler font" value={props.typography.fontFamily}
    onChange={event => props.onTypographyChange({ fontFamily: event.target.value })}>
    {SCALAR_LEGEND_FONT_OPTIONS.map(option =>
      <option key={option.value} value={option.value}>{option.label}</option>)}
  </select></label>;
}

function FontSizeField(props: ScalarLegendTypographySectionProps) {
  return <label><span>Font size</span><input type="number" aria-label="Ruler font size"
    min={SCALAR_LEGEND_FONT_SIZE_MIN} max={SCALAR_LEGEND_FONT_SIZE_MAX}
    value={props.typography.fontSize}
    onChange={event => props.onTypographyChange({ fontSize: Number(event.target.value) })} /></label>;
}

function FontColorField(props: ScalarLegendTypographySectionProps) {
  return <label><span>Font color</span><input type="color" aria-label="Ruler font color"
    value={props.typography.color}
    onChange={event => props.onTypographyChange({ color: event.target.value })} /></label>;
}

function FontStyleButtons(props: ScalarLegendTypographySectionProps) {
  return <div className="scalar-ruler-font-styles">
    <StyleButton label="Bold" active={props.typography.bold}
      onClick={() => props.onTypographyChange({ bold: !props.typography.bold })} />
    <StyleButton label="Italic" active={props.typography.italic}
      onClick={() => props.onTypographyChange({ italic: !props.typography.italic })} />
  </div>;
}

function StyleButton(props: { label: string; active: boolean; onClick: () => void }) {
  return <button type="button" aria-pressed={props.active}
    className={props.active ? "active" : ""} onClick={props.onClick}>{props.label}</button>;
}

