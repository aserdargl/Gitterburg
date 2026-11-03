"""Bounded NumPy storage backing one growing GUI-thread VTK dataset."""

import numpy as np
import vtk
from vtkmodules.util.numpy_support import numpy_to_vtk, numpy_to_vtkIdTypeArray


class ProgressiveMeshBuffer:
    """Preallocate at most three display vertices per triangle, without copies."""

    def __init__(self, face_budget):
        self.vertices = np.empty((face_budget * 3, 3), dtype=np.float32)
        self.connectivity = np.empty((face_budget, 3), dtype=np.int64)
        self.offsets = np.arange(face_budget + 1, dtype=np.int64) * 3
        self.vertex_count = 0
        self.face_count = 0
        self.data = vtk.vtkPolyData()

    def append(self, chunk):
        """Copy only referenced points into the unused bounded storage."""
        available = len(self.connectivity) - self.face_count
        faces = chunk.faces[:available]
        if not len(faces):
            return
        indices, remapped = np.unique(faces, return_inverse=True)
        end = self.vertex_count + len(indices)
        self.vertices[self.vertex_count:end] = chunk.vertices[indices]
        face_end = self.face_count + len(faces)
        self.connectivity[self.face_count:face_end] = remapped.reshape(-1, 3) + self.vertex_count
        self.vertex_count, self.face_count = end, face_end

    def publish(self):
        """Expose populated slices to VTK, retaining the same polydata object."""
        points = vtk.vtkPoints()
        points.SetData(numpy_to_vtk(self.vertices[:self.vertex_count], deep=False))
        cells = vtk.vtkCellArray()
        cells.SetData(
            numpy_to_vtkIdTypeArray(self.offsets[:self.face_count + 1], deep=False),
            numpy_to_vtkIdTypeArray(self.connectivity[:self.face_count].ravel(), deep=False),
        )
        self.data.SetPoints(points)
        self.data.SetPolys(cells)
        self.data.Modified()
