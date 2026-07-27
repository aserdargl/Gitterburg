from functools import lru_cache


@lru_cache(maxsize=1)
def vedo_module():
    """Return the lazily imported Vedo module."""
    import vedo

    return vedo
