"""Geometry snapshot shared by the camera and the Three.js build plate."""

from dataclasses import dataclass
import numpy as np
from PySide6.QtGui import QColor


@dataclass(frozen=True)
class PlatePartDrawing:
    specimen: object
    origin: tuple
    color: int
    support_color: int
    label: int | None
    previews: tuple | None

    def meshes(self):
        origin = np.asarray(self.origin)
        color = QColor.fromRgba(self.color)
        support_color = QColor.fromRgba(self.support_color)
        if self.previews is not None:
            for mesh, tint in zip(self.previews, (color, support_color)):
                if mesh is not None:
                    yield mesh, origin, tint
            return

        specimen = self.specimen
        model = specimen.source if specimen.is_model else None
        placement = getattr(model, "_support_placement", None)
        offset = origin - specimen.lower
        if placement is None or placement.mesh is None:
            for chunk in specimen.parts():
                yield chunk, offset, color
        else:
            from services.conical_supports import support_source
            from services.model_mesh_parts import iter_model_mesh_parts

            for chunk in iter_model_mesh_parts(support_source(model)):
                yield chunk, offset + placement.shift, color
            yield placement.mesh, offset, support_color

