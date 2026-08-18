"""State entities for user-defined Render presets."""

from __future__ import annotations

from dataclasses import asdict, dataclass, replace
import re
from typing import Any

from services.render_preset_constants import (
    BUILT_IN_RENDER_BACKGROUNDS,
    DEFAULT_RENDER_BACKGROUND,
)


@dataclass(frozen=True)
class RenderPresetState:
    """Serializable settings owned by one user-defined Render button."""

    identifier: str
    name: str
    bottom_color: str
    top_color: str

    def renamed(self, name: str) -> "RenderPresetState":
        """Return this preset with a different display name."""
        return replace(self, name=name)

    def configured(
        self,
        bottom_color: str,
        top_color: str,
    ) -> "RenderPresetState":
        """Return this preset with edited background colors."""
        return replace(
            self,
            bottom_color=bottom_color,
            top_color=top_color,
        )

    def to_dict(self) -> dict[str, Any]:
        """Serialize this preset to a JSON-compatible dictionary."""
        return asdict(self)

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "RenderPresetState":
        """Build a preset from validated repository input."""
        return cls(
            identifier=str(raw["identifier"]),
            name=str(raw["name"]),
            bottom_color=_stored_color(raw, "bottom_color", 0),
            top_color=_stored_color(raw, "top_color", 1),
        )


@dataclass(frozen=True)
class RenderPresetCollection:
    """Ordered Render presets and the currently selected preset identifier."""

    presets: tuple[RenderPresetState, ...] = ()
    active_identifier: str | None = None

    def find(self, identifier: str) -> RenderPresetState | None:
        """Find one preset by identifier."""
        return next((preset for preset in self.presets if preset.identifier == identifier), None)

    def upsert(self, preset: RenderPresetState) -> "RenderPresetCollection":
        """Insert or replace one preset while preserving button order."""
        found = any(item.identifier == preset.identifier for item in self.presets)
        updated = tuple(
            preset if item.identifier == preset.identifier else item
            for item in self.presets
        )
        return replace(self, presets=updated if found else updated + (preset,))

    def activate(self, identifier: str) -> "RenderPresetCollection":
        """Return this collection with a selected preset."""
        return replace(self, active_identifier=identifier)

    def to_dict(self, version: int) -> dict[str, Any]:
        """Serialize the collection to a versioned document."""
        return {
            "version": version,
            "active_identifier": self.active_identifier,
            "presets": [preset.to_dict() for preset in self.presets],
        }

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "RenderPresetCollection":
        """Build a collection from validated repository input."""
        presets = tuple(RenderPresetState.from_dict(item) for item in raw["presets"])
        active = raw.get("active_identifier")
        active_identifier = str(active) if active is not None else None
        return cls(presets, active_identifier)


def _stored_color(raw: dict[str, Any], key: str, gradient_index: int) -> str:
    value = str(raw.get(key, "")).strip()
    if re.fullmatch(r"#[0-9a-fA-F]{6}", value):
        return value.lower()
    background = str(raw.get("background", DEFAULT_RENDER_BACKGROUND))
    gradient = BUILT_IN_RENDER_BACKGROUNDS.get(
        background,
        BUILT_IN_RENDER_BACKGROUNDS[DEFAULT_RENDER_BACKGROUND],
    )
    return _rgb_to_hex(gradient[gradient_index])


def _rgb_to_hex(color: tuple[float, float, float]) -> str:
    values = [max(0, min(255, round(channel * 255))) for channel in color]
    return "#{:02x}{:02x}{:02x}".format(*values)
