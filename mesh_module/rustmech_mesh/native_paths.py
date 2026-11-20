"""Resolve the native files for both source and installed distributions."""

import os
import sys
from pathlib import Path


def native_directories():
    configured = os.environ.get("RUSTMECH_MESH_NATIVE_DIR")
    if configured:
        return (Path(configured).resolve(),)

    package = Path(__file__).resolve().parent
    directories = (package / "native" / "bin", package.parent / "native" / "bin")
    if getattr(sys, "frozen", False):
        return (Path(sys.executable).resolve().parent / "native" / "bin", *directories)
    return directories
