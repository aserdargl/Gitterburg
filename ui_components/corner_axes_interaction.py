"""Hit-test and highlight the projected arms of the viewport orientation marker."""

from math import hypot

from vtkmodules.vtkFiltersSources import vtkSphereSource
from vtkmodules.vtkRenderingCore import vtkActor, vtkPolyDataMapper

from .render_camera_constants import ISO_CAMERA_VIEW

CORNER_AXES_VIEWPORT = (0.0, 0.0, 0.13, 0.15)


class CornerAxesInteraction:
    def __init__(self, widget, actor, select_view):
        self.widget = widget
        self.actor = actor
        self.select_view = select_view
        self._lengths = actor.GetTotalLength()
        self._shaft_properties = {
            "X": actor.GetXAxisShaftProperty(),
            "Y": actor.GetYAxisShaftProperty(),
            "Z": actor.GetZAxisShaftProperty(),
        }
        self._hovered_axis = None
        self._original_width = None
        dot = vtkSphereSource()
        dot.SetRadius(min(self._lengths) * 0.045)
        mapper = vtkPolyDataMapper()
        mapper.SetInputConnection(dot.GetOutputPort())
        self.origin = vtkActor()
        self.origin.SetMapper(mapper)
        self.origin.UseBoundsOff()
        self.origin.PickableOff()
        self.origin.GetProperty().LightingOff()
        if widget is not None:
            widget.GetRenderer().AddActor(self.origin)
        self._style_origin(False)

    def _style_origin(self, hovered):
        self.origin.SetScale(1.4 if hovered else 1.0)
        self.origin.GetProperty().SetColor(*((0.14, 0.35, 0.60) if hovered else (0.34, 0.38, 0.43)))

    def set_hovered_axis(self, axis):
        if axis == self._hovered_axis:
            return False
        if self._hovered_axis in self._shaft_properties:
            self._shaft_properties[self._hovered_axis].SetLineWidth(self._original_width)
        self._hovered_axis = axis
        lengths = list(self._lengths)
        if axis in self._shaft_properties:
            shaft = self._shaft_properties[axis]
            self._original_width = shaft.GetLineWidth()
            shaft.SetLineWidth(self._original_width + 1.2)
            lengths["XYZ".index(axis)] *= 1.04
        self.actor.SetTotalLength(*lengths)
        self._style_origin(axis == ISO_CAMERA_VIEW)
        return True

    def axis_at(self, position, pixel_ratio):
        if not self.widget.GetEnabled():
            return None
        renderer = self.widget.GetRenderer()
        x, y = position
        if not renderer.IsInViewport(x, y):
            return None

        def project(point):
            renderer.SetWorldPoint(*point, 1.0)
            renderer.WorldToDisplay()
            return renderer.GetDisplayPoint()[:2]

        origin_x, origin_y = project((0, 0, 0))
        dx, dy = x - origin_x, y - origin_y
        if hypot(dx, dy) < 5 * pixel_ratio:
            return ISO_CAMERA_VIEW
        closest_axis = None
        closest_distance = 8 * pixel_ratio
        for index, (axis, length) in enumerate(zip("XYZ", self.actor.GetTotalLength())):
            tip = [0.0, 0.0, 0.0]
            tip[index] = length
            tip_x, tip_y = project(tip)
            vx, vy = tip_x - origin_x, tip_y - origin_y
            squared_length = vx * vx + vy * vy
            if squared_length < (5 * pixel_ratio) ** 2:
                continue
            along = max(0.0, min(1.0, (dx * vx + dy * vy) / squared_length))
            distance = hypot(dx - along * vx, dy - along * vy)
            if along > 0 and distance < closest_distance:
                closest_axis, closest_distance = axis, distance
        return closest_axis
