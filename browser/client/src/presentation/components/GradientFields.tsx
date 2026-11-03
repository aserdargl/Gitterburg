import type { PreviewRequest } from "../../domain/PreviewRequest";
import type { PreviewModeValue } from "../../domain/PreviewModeValue";
import type { GradientProfilePoint } from "../../domain/PreviewModeValue";
import {
  GRADIENT_AXES,
  gradientAxisLabel,
  gradientControlModes,
  gradientCoordinateSystem,
  type GradientAxis,
} from "../constants/gradientCoordinatePresentation";
import { NumericField } from "./NumericField";

interface GradientFieldsProps {
  request: PreviewRequest;
  onChange: (request: PreviewRequest) => void;
}

/** Render the shared Gradient controls used by lattice and TPMS modes. */
export function GradientFields(props: GradientFieldsProps) {
  const update = (key: string, value: PreviewModeValue) =>
    props.onChange({ ...props.request, modeParameters: { ...props.request.modeParameters, [key]: value } });
  const system = gradientCoordinateSystem(textValue(props, "gradient_coord_system"));
  return (
    <section><h2>Gradient</h2>
      <SelectField label="Control" value={textValue(props, "gradient_mode")} options={gradientControlModes(system)} onChange={value => update("gradient_mode", value)} />
      <SelectField label="Coordinates" value={system} options={["cartesian", "cylindrical", "spherical"]} onChange={value => updateCoordinates(props, value)} />
      {textValue(props, "gradient_mode") === "cell_pitch" && <NumericField label="Relative Density" value={numberValue(props, "cp_density")} unit="%" min={1} max={99} onChange={value => update("cp_density", value)} />}
      {GRADIENT_AXES.map(axis => <AxisFields key={axis} axis={axis} system={system} props={props} update={update} />)}
      <ToggleField label="Helical" checked={booleanValue(props, "gradient_helical_enabled")} onChange={value => update("gradient_helical_enabled", value)} />
      {booleanValue(props, "gradient_helical_enabled") && <HelicalFields props={props} update={update} />}
      <AdvancedGradientFields props={props} update={update} system={system} />
    </section>
  );
}

function AdvancedGradientFields({ props, update, system }: ChildProps & { system: ReturnType<typeof gradientCoordinateSystem> }) {
  const available = system === "cartesian" && textValue(props, "gradient_mode") === "density";
  const enabled = available && booleanValue(props, "gradient_profile_enabled");
  const points = profilePoints(props);
  const axis = textValue(props, "gradient_profile_axis");
  return <fieldset><legend>Advanced Gradient Settings</legend>
    <ToggleField label="Enable Advanced Gradient" checked={enabled} disabled={!available} onChange={value => toggleProfile(props, value)} />
    {enabled && <><SelectField label="Axis" value={axis} options={["x", "y", "z"]} onChange={value => changeProfileAxis(props, value)} />
      {points.map((point, index) => <ProfilePointField key={index} point={point} index={index} props={props} update={update} />)}
      <button type="button" onClick={() => update("gradient_profile_points", [...points, midpointProfilePoint(props)])}>+ Point</button>
      <button type="button" disabled={points.length <= 2} onClick={() => update("gradient_profile_points", points.slice(0, -1))}>Remove</button></>}
  </fieldset>;
}

function ProfilePointField({ point, index, props, update }: ChildProps & { point: GradientProfilePoint; index: number }) {
  const change = (key: keyof GradientProfilePoint, value: number) => {
    const points = profilePoints(props).map((item, itemIndex) => itemIndex === index ? { ...item, [key]: value } : item);
    update("gradient_profile_points", points);
  };
  return <div className="gradient-axis"><NumericField label="Position" value={point.position} unit="mm" min={0} max={profileAxisLength(props)} onChange={value => change("position", value)} /><NumericField label="Target Density" value={point.density} unit="%" min={1} max={99} onChange={value => change("density", value)} /></div>;
}

function toggleProfile(props: GradientFieldsProps, enabled: boolean): void {
  const current = props.request.modeParameters;
  const points = enabled && profilePoints(props).length < 2 ? defaultProfilePoints(props) : profilePoints(props);
  props.onChange({ ...props.request, modeParameters: { ...current, gradient_profile_enabled: enabled, gradient_profile_points: points } });
}

function changeProfileAxis(props: GradientFieldsProps, axis: string): void {
  const length = requestAxisLength(props.request, axis);
  const current = props.request.modeParameters;
  const points = [{ position: 0, density: 80 }, { position: length, density: 15 }];
  props.onChange({ ...props.request, modeParameters: { ...current, gradient_profile_axis: axis, gradient_profile_points: points } });
}

function profilePoints(props: GradientFieldsProps): GradientProfilePoint[] {
  const value = props.request.modeParameters.gradient_profile_points;
  return Array.isArray(value) ? value as GradientProfilePoint[] : [];
}

function defaultProfilePoints(props: GradientFieldsProps): GradientProfilePoint[] {
  return [{ position: 0, density: 80 }, { position: profileAxisLength(props), density: 15 }];
}

function midpointProfilePoint(props: GradientFieldsProps): GradientProfilePoint {
  return { position: profileAxisLength(props) / 2, density: 50 };
}

function profileAxisLength(props: GradientFieldsProps): number {
  return requestAxisLength(props.request, textValue(props, "gradient_profile_axis"));
}

function requestAxisLength(request: PreviewRequest, axis: string): number {
  return axis === "x" ? request.length : axis === "y" ? request.width : request.height;
}

function HelicalFields({ props, update }: ChildProps) {
  return <><NumericField label="Helical Turns" value={numberValue(props, "gradient_helical_turns")} unit="turn" min={0.1} max={100} step={0.1} onChange={value => update("gradient_helical_turns", value)} /><ToggleField label="Soft Transition" checked={booleanValue(props, "gradient_helical_soft")} onChange={value => update("gradient_helical_soft", value)} />{booleanValue(props, "gradient_helical_soft") && <NumericField label="Softness" value={numberValue(props, "gradient_helical_softness")} unit="" min={0.1} max={10} step={0.1} onChange={value => update("gradient_helical_softness", value)} />}</>;
}

function AxisFields({ axis, system, props, update }: ChildProps & { axis: GradientAxis; system: ReturnType<typeof gradientCoordinateSystem> }) {
  const enabled = booleanValue(props, `grad_${axis}`);
  const label = gradientAxisLabel(system, axis);
  const densityMode = textValue(props, "gradient_mode") === "density";
  const unit = densityMode ? "%" : "n";
  return <div className="gradient-axis"><ToggleField label={label} checked={enabled} onChange={value => update(`grad_${axis}`, value)} />{enabled && <><NumericField label="Start" value={numberValue(props, `${axis}_start`)} unit={unit} min={0} max={100} onChange={value => update(`${axis}_start`, value)} />{densityMode && <OptionalNumericField label="Middle" value={optionalNumberValue(props, `${axis}_middle`)} onChange={value => update(`${axis}_middle`, value)} />}<NumericField label="End" value={numberValue(props, `${axis}_end`)} unit={unit} min={0} max={100} onChange={value => update(`${axis}_end`, value)} /></>}</div>;
}

function OptionalNumericField(props: { label: string; value: number | null; onChange: (value: number | null) => void }) {
  return <label className="field-row"><span>{props.label}</span><span className="numeric-shell"><input type="number" min={0} max={100} placeholder="Auto" value={props.value ?? ""} onChange={event => props.onChange(event.target.value === "" ? null : Number(event.target.value))} /><em>%</em></span></label>;
}

function updateCoordinates(props: GradientFieldsProps, value: string): void {
  const system = gradientCoordinateSystem(value);
  const current = props.request.modeParameters;
  const gradientMode = system === "cartesian" ? current.gradient_mode : "density";
  props.onChange({ ...props.request, modeParameters: { ...current, gradient_coord_system: system, gradient_mode: gradientMode } });
}

function SelectField(props: { label: string; value: string; options: string[]; onChange: (value: string) => void }) {
  return <label className="select-field"><span>{props.label}</span><select value={props.value} onChange={event => props.onChange(event.target.value)}>{props.options.map(option => <option key={option} value={option}>{option.replace("_", " ")}</option>)}</select></label>;
}

function ToggleField(props: { label: string; checked: boolean; disabled?: boolean; onChange: (value: boolean) => void }) {
  return <label className="toggle-field"><span>{props.label}</span><input type="checkbox" checked={props.checked} disabled={props.disabled} onChange={event => props.onChange(event.target.checked)} /></label>;
}

function numberValue(props: GradientFieldsProps, key: string): number {
  return Number(props.request.modeParameters[key]);
}

function optionalNumberValue(props: GradientFieldsProps, key: string): number | null {
  const value = props.request.modeParameters[key];
  return value === null || value === undefined ? null : Number(value);
}

function textValue(props: GradientFieldsProps, key: string): string {
  return String(props.request.modeParameters[key]);
}

function booleanValue(props: GradientFieldsProps, key: string): boolean {
  return Boolean(props.request.modeParameters[key]);
}

interface ChildProps {
  props: GradientFieldsProps;
  update: (key: string, value: PreviewModeValue) => void;
}
