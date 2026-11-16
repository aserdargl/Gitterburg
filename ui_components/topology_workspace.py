"""Compatibility module for modules.topology.workspace."""

import sys
from modules.topology import workspace as _implementation

sys.modules[__name__] = _implementation
