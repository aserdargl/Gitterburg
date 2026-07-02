from functools import lru_cache


@lru_cache(maxsize=1)
def vedo_module():
    """Return the lazily imported Vedo module."""
    import vedo

    return vedo


@lru_cache(maxsize=1)
def vtk_interactor_class():
    """Return the lazily imported Qt VTK interactor class."""
    from vtkmodules.qt.QVTKRenderWindowInteractor import QVTKRenderWindowInteractor

    return QVTKRenderWindowInteractor

