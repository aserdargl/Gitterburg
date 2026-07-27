interface NumericFieldProps {
  label: string;
  value: number;
  unit: string;
  min?: number;
  max?: number;
  step?: number;
  onChange: (value: number) => void;
}

/** Render a tight numeric field without native spinner controls. */
export function NumericField(props: NumericFieldProps) {
  return (
    <label className="field-row">
      <span>{props.label}</span>
      <span className="numeric-shell"><input type="number" min={props.min} max={props.max} step={props.step} value={props.value} onChange={(event) => props.onChange(Number(event.target.value))} /><em>{props.unit}</em></span>
    </label>
  );
}
