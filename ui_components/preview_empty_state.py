"""Mode-aware empty-state text for the shared preview viewport."""

EMPTY_PREVIEW_TEMPLATES = {
    "EN": "No {mode} result yet.\nAdjust parameters, then choose Generate.",
    "TR": "{mode} icin henuz sonuc yok.\nParametreleri ayarlayip Generate'i secin.",
}
SLA_EMPTY_PREVIEW = {
    "EN": "Add specimens to Plate Groups or open a model, then select an SLA profile.",
    "TR": "Tabla grubuna numune ekleyin veya bir model acin, ardindan SLA profili secin.",
}
FDM_EMPTY_PREVIEW = {
    "EN": "Import a model, then choose FDM Model to generate geometry for STL export.",
    "TR": "Bir model içe aktarın, ardından STL geometrisi üretmek için FDM Modeli'ni seçin.",
}


def preview_empty_state_text(mode_label: str, language: str) -> str:
    """Return concise preview guidance for the selected mode."""
    if mode_label == "SLA":
        return SLA_EMPTY_PREVIEW.get(language, SLA_EMPTY_PREVIEW["EN"])
    if mode_label == "FDM":
        return FDM_EMPTY_PREVIEW.get(language, FDM_EMPTY_PREVIEW["EN"])
    template = EMPTY_PREVIEW_TEMPLATES.get(language, EMPTY_PREVIEW_TEMPLATES["EN"])
    return template.format(mode=mode_label)

