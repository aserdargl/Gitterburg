"""Mode-aware empty-state text for the shared preview viewport."""

EMPTY_PREVIEW_TEMPLATES = {
    "EN": "No {mode} result yet.\nAdjust parameters, then choose Generate.",
    "TR": "{mode} icin henuz sonuc yok.\nParametreleri ayarlayip Generate'i secin.",
}


def preview_empty_state_text(mode_label: str, language: str) -> str:
    """Return concise preview guidance for the selected mode."""
    template = EMPTY_PREVIEW_TEMPLATES.get(language, EMPTY_PREVIEW_TEMPLATES["EN"])
    return template.format(mode=mode_label)

