"""GPU instance actors owned by the existing VTK/vedo scene."""


def create_periodic_actors(display, color, style_actor=None):
    """Upload each boundary variant once, with only translations per instance."""
    import vtk
    from vtk.util.numpy_support import numpy_to_vtk
    from services.periodic_surface_error import chunk_polydata
    from ui_components.render_mesh_factory import create_render_mesh

    actors = []
    for source, positions in zip(display.sources, display.positions):
        points = vtk.vtkPoints()
        points.SetData(numpy_to_vtk(positions, deep=True))
        instances = vtk.vtkPolyData()
        instances.SetPoints(points)
        # Use the normal mesh factory's defaults and normals policy. Supplying
        # analytic point normals here makes glyphs look smooth even when the
        # normal model uses flat triangle lighting.
        template = create_render_mesh(chunk_polydata(source), color)
        if style_actor is not None:
            style_actor(template.actor)
        mapper = vtk.vtkGlyph3DMapper()
        mapper.SetInputData(instances)
        mapper.SetSourceData(template.dataset)
        mapper.ScalingOff()
        mapper.OrientOff()
        mapper.ScalarVisibilityOff()
        actor = vtk.vtkActor()
        actor.SetMapper(mapper)
        actor.GetProperty().DeepCopy(template.actor.GetProperty())
        if template.actor.GetBackfaceProperty() is not None:
            backface = vtk.vtkProperty()
            backface.DeepCopy(template.actor.GetBackfaceProperty())
            actor.SetBackfaceProperty(backface)
        actors.append(actor)
    return actors
