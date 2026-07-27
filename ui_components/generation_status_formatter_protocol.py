from __future__ import annotations

from typing import Any, Protocol

from ui_components.generation_status_formatter import GenerationStatusInput


class GenerationStatusFormatterProtocol(Protocol):
    """Contract for main-window generation status text."""

    def status_text(self, status_input: GenerationStatusInput) -> str:
        """Format a completed generation status."""
        ...

    def resolution_status_summary(
        self,
        profile: dict[str, Any],
    ) -> str:
        """Format the applied generation resolution."""
        ...

