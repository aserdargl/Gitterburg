import { useEffect, useRef, useState, type FormEvent } from "react";

import type { ScalarLegendPrecision } from "../../domain/ScalarLegendPrecision";
import type { ScalarLegendSizeKey } from "../../domain/ScalarLegendSize";
import { SCALAR_LEGEND_PRECISION_OPTIONS } from "../constants/scalarLegendPrecisions";
import { SCALAR_LEGEND_SIZE_OPTIONS } from "../constants/scalarLegendSizes";
import {
  ScalarLegendTypographySection,
  type ScalarLegendTypographySectionProps,
} from "./ScalarLegendTypographySection";

interface ScalarLegendSettingsMenuProps extends ScalarLegendTypographySectionProps {
  size: ScalarLegendSizeKey;
  precision: ScalarLegendPrecision;
  title: string;
  onSizeChange: (value: ScalarLegendSizeKey) => void;
  onPrecisionChange: (value: ScalarLegendPrecision) => void;
  onTitleChange: (value: string) => void;
  onClose: () => void;
}

/** Render scalar-ruler settings opened by right-click. */
export function ScalarLegendSettingsMenu(props: ScalarLegendSettingsMenuProps) {
  const menuRef = useRef<HTMLDivElement>(null);
  useDismissal(menuRef, props.onClose);
  return (
    <div ref={menuRef} className="scalar-ruler-menu" role="menu" aria-label="Color ruler settings">
      <SizeOptions {...props} />
      <PrecisionOptions {...props} />
      <ScalarLegendTypographySection {...props} />
      <RenameOption {...props} />
    </div>
  );
}

function RenameOption(props: ScalarLegendSettingsMenuProps) {
  const [title, setTitle] = useState(props.title);
  const submit = (event: FormEvent) => {
    event.preventDefault();
    props.onTitleChange(title);
  };
  return (
    <form className="scalar-ruler-rename" onSubmit={submit}>
      <strong>Ruler name</strong>
      <span><input aria-label="Ruler name" value={title}
        onChange={event => setTitle(event.target.value)} /><button type="submit">Rename</button></span>
    </form>
  );
}

function SizeOptions(props: ScalarLegendSettingsMenuProps) {
  return (
    <section aria-label="Ruler size">
      <strong>Size</strong>
      {SCALAR_LEGEND_SIZE_OPTIONS.map(option => (
        <OptionButton key={option.key} label={option.label} selected={props.size === option.key}
          onSelect={() => props.onSizeChange(option.key)} />
      ))}
    </section>
  );
}

function PrecisionOptions(props: ScalarLegendSettingsMenuProps) {
  return (
    <section aria-label="Number precision">
      <strong>Precision</strong>
      {SCALAR_LEGEND_PRECISION_OPTIONS.map(option => (
        <OptionButton key={option.value} label={option.label} selected={props.precision === option.value}
          onSelect={() => props.onPrecisionChange(option.value)} />
      ))}
    </section>
  );
}

function OptionButton(props: OptionButtonProps) {
  return (
    <button role="menuitemradio" aria-checked={props.selected}
      className={props.selected ? "active" : ""} onClick={props.onSelect}>
      {props.label}
    </button>
  );
}

function useDismissal(ref: React.RefObject<HTMLDivElement | null>, onClose: () => void): void {
  useEffect(() => {
    const dismiss = (event: PointerEvent) => {
      if (!ref.current?.contains(event.target as Node)) onClose();
    };
    document.addEventListener("pointerdown", dismiss);
    return () => document.removeEventListener("pointerdown", dismiss);
  }, [onClose, ref]);
}

interface OptionButtonProps {
  label: string;
  selected: boolean;
  onSelect: () => void;
}
