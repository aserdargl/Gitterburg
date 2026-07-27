import type { PreviewRequest } from "../../domain/PreviewRequest";
import { NumericField } from "./NumericField";

interface GradientFieldsProps {
  request: PreviewRequest;
  onChange: (request: PreviewRequest) => void;
}

/** Render the shared Gradient controls used by lattice and TPMS modes. */
export function GradientFields(props: GradientFieldsProps) {
  const update = (key: string, value: number | string | boolean) =>
    props.onChange({ ...props.request, modeParameters: { ...props.request.modeParameters, [key]: value } });
  return (
    <section><h2>Gradient</h2>
      <SelectField label="Control" value={textValue(props, "gradient_mode")} options={["density", "cell_pitch"]} onChange={value => update("gradient_mode", value)} />
      <SelectField label="Coordinates" value={textValue(props, "gradient_coord_system")} options={["cartesian", "cylindrical", "spherical"]} onChange={value => update("gradient_coord_system", value)} />
      {textValue(props, "gradient_mode") === "cell_pitch" && <NumericField label="Relative Density" value={numberValue(props, "cp_density")} unit="%" min={1} max={99} onChange={value => update("cp_density", value)} />}
      <ToggleField label="Helical" checked={booleanValue(props, "gradient_helical_enabled")} onChange={value => update("gradient_helical_enabled", value)} />
      {booleanValue(props, "gradient_helical_enabled") && <HelicalFields props={props} update={update} />}
      {(["x", "y", "z"] as const).map(axis => <AxisFields key={axis} axis={axis} props={props} update={update} />)}
    </section>
  );
}

function HelicalFields({ props, update }: ChildProps) {
  return <><NumericField label="Helical Turns" value={numberValue(props, "gradient_helical_turns")} unit="turn" min={0.1} max={100} step={0.1} onChange={value => update("gradient_helical_turns", value)} /><ToggleField label="Soft Transition" checked={booleanValue(props, "gradient_helical_soft")} onChange={value => update("gradient_helical_soft", value)} />{booleanValue(props, "gradient_helical_soft") && <NumericField label="Softness" value={numberValue(props, "gradient_helical_softness")} unit="" min={0.1} max={10} step={0.1} onChange={value => update("gradient_helical_softness", value)} />}</>;
}

function AxisFields({ axis, props, update }: ChildProps & { axis: "x" | "y" | "z" }) {
  const enabled = booleanValue(props, `grad_${axis}`);
  return <div className="gradient-axis"><ToggleField label={`${axis.toUpperCase()} Axis`} checked={enabled} onChange={value => update(`grad_${axis}`, value)} />{enabled && <><NumericField label="Start" value={numberValue(props, `${axis}_start`)} unit="" min={0} max={100} onChange={value => update(`${axis}_start`, value)} /><NumericField label="End" value={numberValue(props, `${axis}_end`)} unit="" min={0} max={100} onChange={value => update(`${axis}_end`, value)} /></>}</div>;
}

function SelectField(props: { label: string; value: string; options: string[]; onChange: (value: string) => void }) {
  return <label className="select-field"><span>{props.label}</span><select value={props.value} onChange={event => props.onChange(event.target.value)}>{props.options.map(option => <option key={option} value={option}>{option.replace("_", " ")}</option>)}</select></label>;
}

function ToggleField(props: { label: string; checked: boolean; onChange: (value: boolean) => void }) {
  return <label className="toggle-field"><span>{props.label}</span><input type="checkbox" checked={props.checked} onChange={event => props.onChange(event.target.checked)} /></label>;
}

function numberValue(props: GradientFieldsProps, key: string): number {
  return Number(props.request.modeParameters[key]);
}

function textValue(props: GradientFieldsProps, key: string): string {
  return String(props.request.modeParameters[key]);
}

function booleanValue(props: GradientFieldsProps, key: string): boolean {
  return Boolean(props.request.modeParameters[key]);
}

interface ChildProps {
  props: GradientFieldsProps;
  update: (key: string, value: number | string | boolean) => void;
}

