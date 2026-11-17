"""Compatibility module for modules.texture.pages."""

import sys
from modules.texture import pages as _implementation

sys.modules[__name__] = _implementation
