"""Compatibility module for modules.cad.controls."""

import sys
from modules.cad import controls as _implementation

sys.modules[__name__] = _implementation
