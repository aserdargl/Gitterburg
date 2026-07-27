import type { MeshRepresentation } from "../../domain/MeshRepresentation";
import { TETRA_INTERIOR_SIZE_FACTOR } from "../constants/tetraInterior";

interface MeshRepresentationFieldProps {
  value: MeshRepresentation;
  adaptiveInterior: boolean;
  onChange: (value: MeshRepresentation) => void;
  onAdaptiveInteriorChange: (value: boolean) => void;
}

/** Select triangle-surface or material-domain tetrahedral output. */
export function MeshRepresentationField(props: MeshRepresentationFieldProps) {
  return (
    <div className="mesh-representation-field">
      <RepresentationSelect {...props} />
      <AdaptiveInteriorOption {...props} />
    </div>
  );
}

function RepresentationSelect(props: MeshRepresentationFieldProps) {
  return (
    <label className="select-field">Mesh representation
      <select value={props.value} onChange={event => props.onChange(event.target.value as MeshRepresentation)}>
        <option value="surface">Surface mesh</option>
        <option value="tetrahedral">Tetrahedral volume</option>
      </select>
    </label>
  );
}

function AdaptiveInteriorOption(props: MeshRepresentationFieldProps) {
  if (props.value !== "tetrahedral") return null;
  return (
    <label className="checkbox-field">
      <input type="checkbox" checked={props.adaptiveInterior} onChange={event => props.onAdaptiveInteriorChange(event.target.checked)} />
      Adaptive interior ×{TETRA_INTERIOR_SIZE_FACTOR}
    </label>
  );
}
