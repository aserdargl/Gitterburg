"""Compatibility module for modules.topology.pages."""

import sys
from modules.topology import pages as _implementation

sys.modules[__name__] = _implementation
