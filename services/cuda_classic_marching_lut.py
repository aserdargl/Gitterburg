from __future__ import annotations

from base64 import b64decode
from functools import lru_cache
from zlib import decompress

import numpy as np

_TABLE_SHAPE = (256, 16)
_COMPRESSED_TABLE = (
    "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"
    "7//+/gO0NJKV"
)


@lru_cache(maxsize=1)
def classic_marching_cases() -> np.ndarray:
    """Decode the dependency-free classic marching-cubes table."""
    values = np.frombuffer(decompress(b64decode(_COMPRESSED_TABLE)), np.int8)
    return values.reshape(_TABLE_SHAPE)

