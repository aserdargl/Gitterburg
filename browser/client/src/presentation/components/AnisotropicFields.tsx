import type { PreviewRequest } from "../../domain/PreviewRequest";
import { NumericField } from "./NumericField";

interface AnisotropicFieldsProps {
  request: PreviewRequest;
  onChange: (request: PreviewRequest) => void;
}

/** Render independent unit-cell sizes for the shared Anisotropic mode. */
export function AnisotropicFields(props: AnisotropicFieldsProps) {
  const update = (key: string, value: number) =>
    props.onChange({ ...props.request, modeParameters: { ...props.request.modeParameters, [key]: value } });
  return (
    <section><h2>Anisotropic Cell</h2>
      <NumericField label="Cell X" value={value(props, "cell_x")} unit="mm" min={0.2} max={50} onChange={next => update("cell_x", next)} />
      <NumericField label="Cell Y" value={value(props, "cell_y")} unit="mm" min={0.2} max={50} onChange={next => update("cell_y", next)} />
      <NumericField label="Cell Z" value={value(props, "cell_z")} unit="mm" min={0.2} max={50} onChange={next => update("cell_z", next)} />
    </section>
  );
}

function value(props: AnisotropicFieldsProps, key: string): number {
  return Number(props.request.modeParameters[key]);
}

