"""Compatibility module for modules.cad.pages."""

import sys
from modules.cad import pages as _implementation

sys.modules[__name__] = _implementation
