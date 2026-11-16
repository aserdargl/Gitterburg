"""Compatibility module for modules.cad.contacts."""

import sys
from modules.cad import contacts as _implementation

sys.modules[__name__] = _implementation
