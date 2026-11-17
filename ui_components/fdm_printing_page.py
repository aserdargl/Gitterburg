"""Compatibility module for modules.printing.pages."""

import sys
from modules.printing import pages as _implementation

sys.modules[__name__] = _implementation
