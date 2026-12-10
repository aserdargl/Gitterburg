"""Persistent, unobtrusive world-origin geometry for the main viewport."""

from ui_components.origin_reference_constants import (
    ORIGIN_REFERENCE_AXIS_COLORS,
    ORIGIN_REFERENCE_AXIS_OPACITY,
    ORIGIN_REFERENCE_BOUNDS_RATIO,
    ORIGIN_REFERENCE_BORDER_COLOR,
    ORIGIN_REFERENCE_BORDER_WIDTH,
    ORIGIN_REFERENCE_DEFAULT_SIZE,
    ORIGIN_REFERENCE_LABEL_FONT_SIZE,
    ORIGIN_REFERENCE_LABEL_OFFSET,
    ORIGIN_REFERENCE_LINE_WIDTH,
    ORIGIN_REFERENCE_INITIAL_CAMERA_FOCAL_POINT,
    ORIGIN_REFERENCE_INITIAL_CAMERA_POSITION,
    ORIGIN_REFERENCE_INITIAL_CAMERA_VIEW_UP,
    ORIGIN_REFERENCE_MAX_SIZE,
    ORIGIN_REFERENCE_MIN_SIZE,
    ORIGIN_REFERENCE_NEGATIVE_AXIS_OPACITY,
    ORIGIN_REFERENCE_PLANE_COLORS,
    ORIGIN_REFERENCE_PLANE_OPACITY,
    ORIGIN_REFERENCE_PLANE_RATIO,
    ORIGIN_REFERENCE_RENDER_LAYER,
    ORIGIN_REFERENCE_SHAFT_RADIUS,
    ORIGIN_REFERENCE_TIP_LENGTH,
    ORIGIN_REFERENCE_TIP_RADIUS,
)


def origin_reference_size(bounds: tuple[float, ...] | None) -> float:
    """Return a restrained reference size derived from valid XYZ bounds."""
    if bounds is None or len(bounds) != 6:
        return ORIGIN_REFERENCE_DEFAULT_SIZE
    spans = (bounds[1] - bounds[0], bounds[3] - bounds[2], bounds[5] - bounds[4])
    proposed = max(spans) * ORIGIN_REFERENCE_BOUNDS_RATIO
    return min(max(proposed, ORIGIN_REFERENCE_MIN_SIZE), ORIGIN_REFERENCE_MAX_SIZE)


def style_viewport_axes(actor, font_size: int, opacity: float = 1.0) -> None:
    """Give the main viewport's XYZ markers a consistent palette and typography."""
    for axis, color in ORIGIN_REFERENCE_AXIS_COLORS.items():
        axis_name = axis.upper()
        for part in ("Shaft", "Tip"):
            prop = getattr(actor, f"Get{axis_name}Axis{part}Property")()
            prop.SetColor(*color)
            prop.SetOpacity(opacity)
            prop.LightingOff()

        caption = getattr(actor, f"Get{axis_name}AxisCaptionActor2D")()
        caption.LeaderOff()
        caption.GetTextActor().SetTextScaleModeToNone()
        label = caption.GetCaptionTextProperty()
        label.SetFontFamilyToArial()
        label.SetFontSize(font_size)
        label.SetColor(*color)
        label.BoldOn()
        label.ItalicOff()
        label.ShadowOff()


class OriginReferenceScene:
    """Own the translucent datum planes and XYZ origin marker."""

    def __init__(self, vtk_module, renderer, render_window=None) -> None:
        """Create the reference geometry with injected VTK and renderer dependencies."""
        self._vtk = vtk_module
        self._renderer = self._reference_renderer(renderer, render_window)
        self._plane_sources = self._create_plane_sources()
        self._planes = self._create_plane_actors()
        self._plane_borders = {name: self._plane_border(plane) for name, plane in self._planes.items()}
        self._negative_axes = self._create_negative_axis_actors()
        self._axes = self._create_axes_actor()
        self._axis_labels = self._create_axis_labels()
        self._actors = (
            *self._planes.values(), *self._plane_borders.values(), *self._negative_axes.values(), self._axes,
            *self._axis_labels.values(),
        )

    def _reference_renderer(self, renderer, render_window):
        if render_window is None:
            return renderer
        overlay = self._vtk.vtkRenderer()
        overlay.SetLayer(ORIGIN_REFERENCE_RENDER_LAYER)
        overlay.SetActiveCamera(renderer.GetActiveCamera())
        overlay.InteractiveOff()
        render_window.SetNumberOfLayers(max(render_window.GetNumberOfLayers(), 2))
        render_window.AddRenderer(overlay)
        return overlay

    def show(self, bounds: tuple[float, ...] | None = None) -> None:
        """Add missing actors and size the reference geometry for the current model."""
        size = origin_reference_size(bounds)
        self._update_plane_geometry(size * ORIGIN_REFERENCE_PLANE_RATIO)
        self._update_axis_geometry(size)
        for actor in self._actors:
            if not self._renderer.HasViewProp(actor):
                self._renderer.AddViewProp(actor)
        if bounds is None:
            self._reset_empty_camera()

    def hide(self) -> None:
        """Remove every initial reference actor from the viewport."""
        for actor in self._actors:
            self._renderer.RemoveViewProp(actor)

    @property
    def renderer(self):
        """Return the shared foreground renderer for viewport references."""
        return self._renderer

    def _reset_empty_camera(self) -> None:
        camera = self._renderer.GetActiveCamera()
        camera.SetPosition(*ORIGIN_REFERENCE_INITIAL_CAMERA_POSITION)
        camera.SetFocalPoint(*ORIGIN_REFERENCE_INITIAL_CAMERA_FOCAL_POINT)
        camera.SetViewUp(*ORIGIN_REFERENCE_INITIAL_CAMERA_VIEW_UP)
        self._renderer.ResetCamera()
        self._renderer.ResetCameraClippingRange()

    def _create_plane_sources(self) -> dict[str, object]:
        return {name: self._vtk.vtkPlaneSource() for name in ORIGIN_REFERENCE_PLANE_COLORS}

    def _create_plane_actors(self) -> dict[str, object]:
        return {
            name: self._plane_actor(source, ORIGIN_REFERENCE_PLANE_COLORS[name])
            for name, source in self._plane_sources.items()
        }

    def _plane_actor(self, source, color: tuple[float, ...]):
        mapper = self._vtk.vtkPolyDataMapper()
        mapper.SetInputConnection(source.GetOutputPort())
        actor = self._vtk.vtkActor()
        actor.SetMapper(mapper)
        self._style_plane(actor, color)
        return actor

    @staticmethod
    def _style_plane(actor, color: tuple[float, ...]) -> None:
        actor.GetProperty().SetColor(*color)
        actor.GetProperty().SetOpacity(ORIGIN_REFERENCE_PLANE_OPACITY)
        actor.GetProperty().LightingOff()
        actor.PickableOff()

    def _plane_border(self, plane):
        # Each plane source is one quad, so wireframe draws only the perimeter.
        actor = self._vtk.vtkActor()
        actor.SetMapper(plane.GetMapper())
        prop = actor.GetProperty()
        prop.SetRepresentationToWireframe()
        prop.SetColor(*ORIGIN_REFERENCE_BORDER_COLOR)
        prop.SetLineWidth(ORIGIN_REFERENCE_BORDER_WIDTH)
        prop.LightingOff()
        actor.PickableOff()
        return actor

    def _create_negative_axis_actors(self) -> dict[str, object]:
        return {
            axis: self._line_actor(ORIGIN_REFERENCE_AXIS_COLORS[axis])
            for axis in ORIGIN_REFERENCE_AXIS_COLORS
        }

    def _line_actor(self, color: tuple[float, ...]):
        source = self._vtk.vtkLineSource()
        mapper = self._vtk.vtkPolyDataMapper()
        mapper.SetInputConnection(source.GetOutputPort())
        actor = self._vtk.vtkActor()
        actor.SetMapper(mapper)
        self._style_line(actor, color)
        actor._origin_line_source = source
        return actor

    @staticmethod
    def _style_line(actor, color: tuple[float, ...]) -> None:
        actor.GetProperty().SetColor(*color)
        actor.GetProperty().SetOpacity(ORIGIN_REFERENCE_NEGATIVE_AXIS_OPACITY)
        actor.GetProperty().SetLineWidth(ORIGIN_REFERENCE_LINE_WIDTH)
        actor.PickableOff()

    def _create_axes_actor(self):
        actor = self._vtk.vtkAxesActor()
        actor.SetShaftTypeToCylinder()
        actor.SetCylinderRadius(ORIGIN_REFERENCE_SHAFT_RADIUS)
        actor.SetConeRadius(ORIGIN_REFERENCE_TIP_RADIUS)
        actor.SetConeResolution(48)
        actor.SetNormalizedShaftLength(*([1.0 - ORIGIN_REFERENCE_TIP_LENGTH] * 3))
        actor.SetNormalizedTipLength(*([ORIGIN_REFERENCE_TIP_LENGTH] * 3))
        actor.AxisLabelsOff()
        style_viewport_axes(actor, ORIGIN_REFERENCE_LABEL_FONT_SIZE, ORIGIN_REFERENCE_AXIS_OPACITY)
        actor.PickableOff()
        return actor

    def _create_axis_labels(self):
        labels = {}
        for axis in ORIGIN_REFERENCE_AXIS_COLORS:
            name = axis.upper()
            caption = getattr(self._axes, f"Get{name}AxisCaptionActor2D")()
            label = self._vtk.vtkBillboardTextActor3D()
            label.SetInput(name)
            label.GetTextProperty().ShallowCopy(caption.GetCaptionTextProperty())
            label.SetDisplayOffset(*ORIGIN_REFERENCE_LABEL_OFFSET)
            label.PickableOff()
            label.UseBoundsOff()
            labels[axis] = label
        return labels

    def _update_plane_geometry(self, extent: float) -> None:
        points = {
            "xy": ((-extent, -extent, 0.0), (extent, -extent, 0.0), (-extent, extent, 0.0)),
            "yz": ((0.0, -extent, -extent), (0.0, extent, -extent), (0.0, -extent, extent)),
            "xz": ((-extent, 0.0, -extent), (extent, 0.0, -extent), (-extent, 0.0, extent)),
        }
        for name, coordinates in points.items():
            self._set_plane_points(self._plane_sources[name], coordinates)

    @staticmethod
    def _set_plane_points(source, coordinates: tuple[tuple[float, ...], ...]) -> None:
        source.SetOrigin(*coordinates[0])
        source.SetPoint1(*coordinates[1])
        source.SetPoint2(*coordinates[2])
        source.Update()

    def _update_axis_geometry(self, size: float) -> None:
        self._axes.SetTotalLength(size, size, size)
        tips = {"x": (size, 0.0, 0.0), "y": (0.0, size, 0.0), "z": (0.0, 0.0, size)}
        for axis, tip in tips.items():
            self._axis_labels[axis].SetPosition(*tip)
            source = self._negative_axes[axis]._origin_line_source
            source.SetPoint1(0.0, 0.0, 0.0)
            source.SetPoint2(*(-coordinate for coordinate in tip))
            source.Update()
