from __future__ import annotations

from pathlib import Path

from browser.api.application import create_web_application
from browser.api.router import WebApiRouter
from browser.api.server import serve_web_application
from services.model_slab_pipeline import warm_field_compute_backends


def main() -> None:
    """Run the optional local web edition entry point."""
    browser_root = Path(__file__).resolve().parents[1]
    static_directory = browser_root / "client" / "dist"
    warm_field_compute_backends()
    serve_web_application(WebApiRouter(create_web_application()), static_directory)


if __name__ == "__main__":
    main()
