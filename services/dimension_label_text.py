SAMPLE_LENGTH_X_LABEL = "Sample Length (X)"
SAMPLE_WIDTH_Y_LABEL = "Sample Width (Y)"
SAMPLE_HEIGHT_Z_LABEL = "Sample Height (Z)"
GEOMETRY_LENGTH_X_LABEL = "Geometry Length (X)"
GEOMETRY_WIDTH_Y_LABEL = "Geometry Width (Y)"
GEOMETRY_HEIGHT_Z_LABEL = "Geometry Height (Z)"
CYLINDER_HEIGHT_Z_LABEL = "Cylinder Height (Z)"

_TR_LABELS = {
    SAMPLE_LENGTH_X_LABEL: "Numune Uzunlugu (X)",
    SAMPLE_WIDTH_Y_LABEL: "Numune Genisligi (Y)",
    SAMPLE_HEIGHT_Z_LABEL: "Numune Yuksekligi (Z)",
    GEOMETRY_LENGTH_X_LABEL: "Geometri Uzunlugu (X)",
    GEOMETRY_WIDTH_Y_LABEL: "Geometri Genisligi (Y)",
    GEOMETRY_HEIGHT_Z_LABEL: "Geometri Yuksekligi (Z)",
    CYLINDER_HEIGHT_Z_LABEL: "Silindir Yuksekligi (Z)",
}


def translated_dimension_label(label: str, is_turkish: bool) -> str:
    """Return the localized dimension label while preserving axis markers."""
    if not is_turkish:
        return label
    return _TR_LABELS.get(label, label)

