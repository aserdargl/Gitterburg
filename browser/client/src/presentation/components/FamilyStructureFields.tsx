import type { PreviewCapabilities, PreviewFamilyCapabilities } from "../../domain/EngineCapabilities";
import { POROUS_FAMILY, TPMS_FAMILY } from "../constants/previewFamilies";

export interface StructureSelection {
  family: string;
  structure: string;
  morphology: string;
}

interface FamilyStructureFieldsProps {
  preview: PreviewCapabilities | undefined;
  selection: StructureSelection;
  onChange: (selection: StructureSelection) => void;
  showFamily?: boolean;
}

/** Render one family/structure selection from engine capabilities. */
export function FamilyStructureFields(props: FamilyStructureFieldsProps) {
  const family = selectedFamily(props.preview, props.selection.family);
  return (
    <>
      {props.showFamily !== false && <FamilyField {...props} />}
      {family?.family !== POROUS_FAMILY && <StructureField family={family} {...props} />}
      {!!family?.morphologies.length && <MorphologyField family={family} {...props} />}
    </>
  );
}

function FamilyField({ preview, selection, onChange }: FamilyStructureFieldsProps) {
  const change = (key: string) => {
    const family = selectedFamily(preview, key);
    if (family) onChange({ family: key, structure: family.structures[0], morphology: family.morphologies[0] ?? "" });
  };
  return <label className="select-field">Family<select value={selection.family} onChange={event => change(event.target.value)}>{(preview?.families ?? []).map(item => <option key={item.family} value={item.family}>{item.label}</option>)}</select></label>;
}

function StructureField({ family, selection, onChange }: FamilyStructureFieldsProps & { family?: PreviewFamilyCapabilities }) {
  const label = family?.family === TPMS_FAMILY ? "Surface" : "Structure";
  const structures = family?.structures ?? [selection.structure];
  return <label className="select-field">{label}<select value={selection.structure} onChange={event => onChange({ ...selection, structure: event.target.value })}>{structures.map(option => <option key={option}>{option}</option>)}</select></label>;
}

function MorphologyField({ family, selection, onChange }: FamilyStructureFieldsProps & { family: PreviewFamilyCapabilities }) {
  const label = family.family === TPMS_FAMILY ? "Morphology" : "Form";
  return <label className="select-field">{label}<select value={selection.morphology} onChange={event => onChange({ ...selection, morphology: event.target.value })}>{family.morphologies.map(option => <option key={option}>{option}</option>)}</select></label>;
}

function selectedFamily(preview: PreviewCapabilities | undefined, key: string): PreviewFamilyCapabilities | undefined {
  return preview?.families.find(item => item.family === key);
}
