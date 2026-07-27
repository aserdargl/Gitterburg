from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class PreviewFamily:
    """Defines one structure family exposed by the browser preview."""

    key: str
    label: str
    mode: str
    structures: tuple[str, ...]
    morphologies: tuple[str, ...] = ()
    modes: tuple[str, ...] = ()

    def supports(self, structure: str, morphology: str) -> bool:
        """Return whether a structure selection belongs to this family."""
        structure_supported = structure in self.structures
        morphology_supported = not self.morphologies or morphology in self.morphologies
        return structure_supported and morphology_supported

    def supports_mode(self, mode: str) -> bool:
        """Return whether the browser has a real engine path for this mode."""
        return mode in (self.modes or (self.mode,))

    def generation_mode(self, structure: str, requested_mode: str) -> str:
        """Return the model-engine mode for the selected structure."""
        return structure if self.key == "porous" else requested_mode

    def to_dict(self) -> dict[str, object]:
        """Serialize this family for the versioned web contract."""
        return {
            "family": self.key,
            "label": self.label,
            "mode": self.mode,
            "modes": list(self.modes or (self.mode,)),
            "structures": list(self.structures),
            "morphologies": list(self.morphologies),
        }
