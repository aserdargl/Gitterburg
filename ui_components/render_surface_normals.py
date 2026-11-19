"""Temporary display normals without modifying generated geometry."""


def prepare_render_normals(meshes, bindings: dict) -> None:
    """Attach sharp-edge-aware normals once per mapper input."""
    import vtk

    for mesh in meshes:
        mapper = mesh.actor.GetMapper()
        if mapper is None:
            continue
        source_port = 1 if mapper.IsA("vtkGlyph3DMapper") else 0
        connection = mapper.GetInputConnection(source_port, 0)
        previous = bindings.get(mapper)
        if previous is not None and connection == previous[1].GetOutputPort():
            continue
        if connection is None or not isinstance(mapper.GetInputDataObject(source_port, 0), vtk.vtkPolyData):
            continue
        normals = vtk.vtkPolyDataNormals()
        normals.SetInputConnection(connection)
        normals.SetFeatureAngle(45.0)
        normals.ComputePointNormalsOn()
        normals.ComputeCellNormalsOff()
        normals.SplittingOn()
        normals.ConsistencyOn()
        normals.Update()
        # The output port does not keep its producer alive after the mapper disconnects it.
        bindings[mapper] = (connection, normals, connection.GetProducer())
        if source_port:
            mapper.SetSourceConnection(normals.GetOutputPort())
        else:
            mapper.SetInputConnection(normals.GetOutputPort())


def restore_render_normals(bindings: dict) -> None:
    """Reconnect original inputs, preserving any subsequently replaced inputs."""
    for mapper, (connection, normals, _producer) in bindings.items():
        source_port = 1 if mapper.IsA("vtkGlyph3DMapper") else 0
        if mapper.GetInputConnection(source_port, 0) == normals.GetOutputPort():
            if source_port:
                mapper.SetSourceConnection(connection)
            else:
                mapper.SetInputConnection(connection)
    bindings.clear()


def prepare_render_normals_async(meshes, bindings, host, on_done):
    """Snapshot mapper inputs on GUI; compute detached normals in a worker."""
    import vtk

    snapshots = []
    for mesh in meshes:
        mapper = mesh.actor.GetMapper()
        port = 1 if mapper.IsA("vtkGlyph3DMapper") else 0
        connection = mapper.GetInputConnection(port, 0)
        previous = bindings.get(mapper)
        if previous is not None and connection == previous[1].GetOutputPort():
            continue
        data = mapper.GetInputDataObject(port, 0)
        if connection is None or not isinstance(data, vtk.vtkPolyData):
            continue
        snapshot = vtk.vtkPolyData()
        snapshot.ShallowCopy(data)
        snapshots.append((mapper, port, connection, snapshot))

    def prepare():
        prepared = []
        for _, _, _, snapshot in snapshots:
            owned = vtk.vtkPolyData()
            owned.DeepCopy(snapshot)
            normals = vtk.vtkPolyDataNormals()
            normals.SetInputData(owned)
            normals.SetFeatureAngle(45.0)
            normals.ComputePointNormalsOn()
            normals.ComputeCellNormalsOff()
            normals.SplittingOn()
            normals.ConsistencyOn()
            normals.Update()
            prepared.append(normals)
        return prepared

    def commit(prepared):
        from PySide6.QtCore import QCoreApplication, QThread
        if QThread.currentThread() != QCoreApplication.instance().thread():
            raise RuntimeError("Normals commit belongs to the GUI thread.")
        for (mapper, port, connection, _), normals in zip(snapshots, prepared):
            if mapper.GetInputConnection(port, 0) != connection:
                continue
            # Retain the original producer until the preview restores its output port.
            bindings[mapper] = (connection, normals, connection.GetProducer())
            if port:
                mapper.SetSourceConnection(normals.GetOutputPort())
            else:
                mapper.SetInputConnection(normals.GetOutputPort())
        on_done()

    host.submit_background("render-normals", prepare, commit, status="Preparing render normals...")
