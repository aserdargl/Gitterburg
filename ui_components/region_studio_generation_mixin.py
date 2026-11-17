"""Compatibility module for modules.cad.generation."""

import sys
from modules.cad import generation as _implementation

sys.modules[__name__] = _implementation
