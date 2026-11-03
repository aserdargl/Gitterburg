"""Temporary display normals without modifying generated geometry."""


def prepare_render_normals(meshes, bindings: dict) -> None:
    """Attach sharp-edge-aware normals once per mapper input."""
    import vtk

    for mesh in meshes:
        mapper = mesh.actor.GetMapper()
        if mapper is None:
            continue
        connection = mapper.GetInputConnection(0, 0)
        previous = bindings.get(mapper)
        if previous is not None and connection == previous[1].GetOutputPort():
            continue
        if connection is None or not isinstance(mapper.GetInput(), vtk.vtkPolyData):
            continue
        normals = vtk.vtkPolyDataNormals()
        normals.SetInputConnection(connection)
        normals.SetFeatureAngle(45.0)
        normals.ComputePointNormalsOn()
        normals.ComputeCellNormalsOff()
        normals.SplittingOn()
        normals.ConsistencyOn()
        normals.Update()
        bindings[mapper] = (connection, normals)
        mapper.SetInputConnection(normals.GetOutputPort())


def restore_render_normals(bindings: dict) -> None:
    """Reconnect original inputs, preserving any subsequently replaced inputs."""
    for mapper, (connection, normals) in bindings.items():
        if mapper.GetInputConnection(0, 0) == normals.GetOutputPort():
            mapper.SetInputConnection(connection)
    bindings.clear()
