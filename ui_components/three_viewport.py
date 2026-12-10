"""Display the desktop scene in Three.js while Qt owns the camera and picking."""

import json
import logging
from itertools import count
from struct import pack

import numpy as np
from PySide6.QtCore import QCoreApplication, QElapsedTimer, QEvent, Qt, QTimer, QUrl
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QLabel, QWidget
from PySide6.QtWebEngineWidgets import QWebEngineView
from shiboken6 import isValid
from vtkmodules.util.numpy_support import vtk_to_numpy
from vtkmodules.vtkCommonCore import reference
from vtkmodules.vtkFiltersCore import vtkTriangleFilter
from vtkmodules.vtkRenderingCore import vtkMapper

from services.beam_preview_constants import BEAM_PREVIEW_DIRECTION_ARRAY, BEAM_PREVIEW_SCALE_ARRAY
from ui_components.plate_webgl_scheme import ORIGIN
from ui_components.plate_webgl_view import PlatePage, _profile

_LOG = logging.getLogger(__name__)
_MESH_IDS = count(1)
_VIEWPORT_STATUS = "JSON.stringify(window.viewport?.result?.() ?? {status: window.viewport?.status ?? null})"
_POINTER_EVENTS = (
    QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonDblClick, QEvent.Type.MouseButtonRelease,
    QEvent.Type.MouseMove, QEvent.Type.Wheel, QEvent.Type.ContextMenu, QEvent.Type.Enter,
    QEvent.Type.Leave, QEvent.Type.UngrabMouse,
)


def _matrix(matrix):
    return [matrix.GetElement(row, column) for row in range(4) for column in range(4)]


def _identity(obj):
    return obj.GetAddressAsString("")


def _color(rgb):
    return QColor.fromRgbF(*rgb).name()


def _line_indices(cells):
    offsets = vtk_to_numpy(cells.GetOffsetsArray())
    vertices = vtk_to_numpy(cells.GetConnectivityArray())
    valid = np.ones(max(0, len(vertices) - 1), dtype=bool)
    valid[offsets[1:-1] - 1] = False
    return np.column_stack((vertices[:-1][valid], vertices[1:][valid])).ravel()


def _glyph_transforms(data, mapper):
    positions = vtk_to_numpy(data.GetPoints().GetData())
    directions = data.GetPointData().GetArray(BEAM_PREVIEW_DIRECTION_ARRAY)
    scales = data.GetPointData().GetArray(BEAM_PREVIEW_SCALE_ARRAY)
    if directions is None or not mapper.GetOrient():
        directions = np.broadcast_to((1, 0, 0), positions.shape)
    else:
        directions = vtk_to_numpy(directions)
    if scales is None or not mapper.GetScaling():
        scales = np.ones(positions.shape, dtype=np.float32)
    else:
        scales = vtk_to_numpy(scales) * mapper.GetScaleFactor()
    return np.column_stack((positions, directions, scales)).astype("<f4", copy=False)


def _texture_pixels(texture, mesh):
    coords = mesh.GetPointData().GetTCoords()
    if texture is None or coords is None or coords.GetNumberOfComponents() != 2:
        return 0, 0, None, b""
    image = texture.GetInput()
    if image is None or image.GetPointData().GetScalars() is None:
        return 0, 0, None, b""
    width, height, depth = image.GetDimensions()
    if depth != 1:
        return 0, 0, None, b""
    scalars = vtk_to_numpy(image.GetPointData().GetScalars()).reshape(width * height, -1)
    rgba = np.full((len(scalars), 4), 255, dtype=np.uint8)
    rgba[:, :3] = scalars[:, :3] if scalars.shape[1] >= 3 else scalars[:, :1]
    if scalars.shape[1] in (2, 4):
        rgba[:, 3] = scalars[:, -1]
    return width, height, vtk_to_numpy(coords).astype("<f4", copy=False), rgba.tobytes()


def _mesh_payload(data, mapper, texture=None, instances=None):
    triangles = vtkTriangleFilter()
    triangles.SetInputData(data)
    triangles.Update()
    mesh = triangles.GetOutput()
    positions = vtk_to_numpy(mesh.GetPoints().GetData())
    faces = vtk_to_numpy(mesh.GetPolys().GetConnectivityArray())
    lines = _line_indices(mesh.GetLines())
    points = vtk_to_numpy(mesh.GetVerts().GetConnectivityArray())
    width, height, uv, pixels = _texture_pixels(texture, mesh)
    color_cells = reference(0)
    mapped = mapper.MapScalars(mesh, 1.0, color_cells) if mapper.GetScalarVisibility() else None
    colors = vtk_to_numpy(mapped) if mapped is not None else np.empty(0, dtype=np.uint8)
    if int(color_cells) and len(colors):
        # A vertex shared by different cells needs a separate color per primitive.
        count_points = len(points)
        count_lines = len(lines)
        expanded = np.concatenate((points, lines, faces))
        positions = positions[expanded]
        if uv is not None:
            uv = uv[expanded]
        colors = np.repeat(colors, np.repeat((1, 2, 3), (count_points, count_lines // 2, len(faces) // 3)), axis=0)
        points, lines, faces = np.split(np.arange(len(positions)), (count_points, count_points + count_lines))
    return b"".join((
        pack("<IIIIIIII", len(positions), len(faces), len(lines), len(points), colors.size,
             0 if instances is None else len(instances), width, height),
        positions.astype("<f4", copy=False).tobytes(),
        faces.astype("<u4", copy=False).tobytes(),
        lines.astype("<u4", copy=False).tobytes(),
        points.astype("<u4", copy=False).tobytes(),
        colors.tobytes(),
        b"" if instances is None else instances.tobytes(),
        b"" if uv is None else uv.tobytes(),
        pixels,
    ))


class _ViewportPointerSurface(QWidget):
    """Keep the first click and the full drag in Qt above the WebEngine canvas."""

    def __init__(self, interactor, parent, on_input):
        super().__init__(parent)
        self.interactor = interactor
        self.on_input = on_input
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.setMouseTracking(True)
        self.setGeometry(interactor.rect())
        self.hide()

    def event(self, event):
        kind = event.type()
        if kind not in _POINTER_EVENTS:
            return super().event(event)
        if kind in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonDblClick):
            self.interactor.setFocus(Qt.FocusReason.MouseFocusReason)
        # Both widgets cover the same rectangle, so local coordinates and Qt's
        # implicit mouse grab stay valid throughout the forwarded gesture.
        QCoreApplication.sendEvent(self.interactor, event)
        if (kind in (QEvent.Type.MouseButtonRelease, QEvent.Type.Wheel)
                or kind == QEvent.Type.MouseMove and event.buttons()):
            self.on_input()
        event.accept()
        return True


class ThreeViewport(QWebEngineView):
    """Publish changed VTK actor buffers and camera state through the local WebEngine origin."""

    def __init__(self, interactor):
        # VTK paints directly to its native window. Give WebEngine its own
        # surface in the preview container so the two paint paths stay separate.
        host = interactor.parentWidget()
        super().__init__(host)
        self.interactor = interactor
        self.window = interactor.GetRenderWindow()
        self.assets = _profile().plate_assets
        self.meshes = {}
        self.previous_scene = None
        self.previous_views = None
        self.enabled = False
        self.loaded = False
        self.initialized = False
        self.startup = QElapsedTimer()
        self.failed = False
        self.observers = []
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setGeometry(interactor.geometry())
        if interactor.testAttribute(Qt.WidgetAttribute.WA_NativeWindow):
            self.setAttribute(Qt.WidgetAttribute.WA_NativeWindow)
        self.setPage(PlatePage(_profile(), self))
        self.page().setBackgroundColor(QColor("white"))
        self.page().renderProcessTerminated.connect(lambda *_: self._report_failure("WebEngine renderer exited."))
        self.message = QLabel("Preparing Three.js preview...", self)
        self.message.setAutoFillBackground(True)
        self.message.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.message.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.message.hide()
        self.pointer_surface = _ViewportPointerSurface(interactor, self, self._schedule)
        self.pointer_surface.setCursor(interactor.cursor())
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self._sync)
        self.loadFinished.connect(self._loaded)
        interactor.installEventFilter(self)
        interactor.destroyed.connect(self.hide)
        interactor.destroyed.connect(self.deleteLater)
        self.destroyed.connect(lambda: self._dispose_scene())
        self.hide()
        self.load(QUrl(ORIGIN + "viewport.html"))

    def set_enabled(self, enabled):
        if enabled == self.enabled:
            return
        self.enabled = enabled
        if enabled:
            self.startup.start()
            self.observers.append((self.window, self.window.AddObserver("EndEvent", self._schedule)))
            # VTK can move the camera without repainting the window under the WebEngine view.
            interactor = self.window.GetInteractor()
            if interactor is not None:
                self.observers.append((interactor, interactor.AddObserver("InteractionEvent", self._schedule)))
            self.show()
            self.raise_()
            self.pointer_surface.show()
            self.pointer_surface.raise_()
            self.message.setVisible(self.failed or self.previous_scene is None)
            self.message.raise_()
            self._schedule()
        else:
            self.timer.stop()
            self.hide()
            self.pointer_surface.hide()
            self.message.hide()
            self.previous_scene = None
            self.previous_views = None
            self._dispose_scene()
            if self.initialized and not self.failed:
                self.page().runJavaScript("window.viewport?.setFrame([], [])")

    def eventFilter(self, watched, event):
        if watched is self.interactor:
            if event.type() in (QEvent.Type.Resize, QEvent.Type.Move):
                self.setGeometry(watched.geometry())
                self.message.setGeometry(self.rect())
                self.pointer_surface.setGeometry(self.rect())
                self._schedule()
            elif event.type() == QEvent.Type.CursorChange:
                self.pointer_surface.setCursor(watched.cursor())
            elif event.type() == QEvent.Type.Wheel:
                # Cursor-anchored zoom is handled directly by the Qt widget.
                self._schedule()
        return False

    def _release_meshes(self):
        for token, _ in self.meshes.values():
            self.assets.payloads.pop(token, None)
        self.meshes.clear()

    def _dispose_scene(self):
        for source, observer in self.observers:
            source.RemoveObserver(observer)
        self.observers.clear()
        self._release_meshes()

    def _loaded(self, success):
        self.loaded = success
        self.initialized = False
        self.message.setGeometry(self.rect())
        if success:
            self.pointer_surface.raise_()
            self.message.raise_()
            self.startup.start()
            self.previous_scene = None
            self.previous_views = None
            self._schedule()
        else:
            self._report_failure("The Three.js page could not load.")

    def _schedule(self, *_):
        if self.enabled and self.loaded and not self.failed and not self.timer.isActive():
            self.timer.start(0)

    def _report_failure(self, reason):
        self.failed = True
        self.message.setText(f"Three.js preview unavailable.\n{reason}")
        self.message.setVisible(self.enabled)
        _LOG.warning("Three.js preview unavailable: %s", reason)

    def _geometry(self, mapper, texture, live):
        if not isinstance(mapper, vtkMapper):
            return None
        mapper.Update()
        data = mapper.GetInputAsDataSet()
        if data is None or not data.GetNumberOfPoints():
            return None
        glyph = mapper.IsA("vtkGlyph3DMapper")
        source = mapper.GetSource(0) if glyph else data
        if source is None:
            return None
        if texture is not None:
            texture.Update()
        texture_input = texture.GetInput() if texture is not None else None
        key = _identity(mapper), _identity(texture) if texture is not None else None
        stamp = (data.GetMTime(), mapper.GetMTime(), source.GetMTime(),
                 texture_input.GetMTime() if texture_input is not None else None)
        token, current = self.meshes.get(key, (None, None))
        if stamp != current:
            self.assets.payloads.pop(token, None)
            token = f"viewport-{next(_MESH_IDS)}"
            if not source.IsA("vtkPolyData"):
                from vtkmodules.vtkFiltersGeometry import vtkDataSetSurfaceFilter

                surface = vtkDataSetSurfaceFilter()
                surface.SetInputData(source)
                surface.Update()
                source = surface.GetOutput()
            if source.GetNumberOfPoints() == 0:
                return None
            instances = _glyph_transforms(data, mapper) if glyph else None
            self.assets.payloads[token] = _mesh_payload(source, mapper, texture, instances)
            self.meshes[key] = token, stamp
        live.add(key)
        return token

    def _actor(self, actor, live):
        if not actor.GetVisibility():
            return None
        mapper = actor.GetMapper()
        texture = actor.GetTexture()
        token = self._geometry(mapper, texture, live)
        if token is None:
            return None
        prop = actor.GetProperty()
        planes = mapper.GetClippingPlanes()
        return {
            "mesh": token, "matrix": _matrix(actor.GetMatrix()),
            "color": _color(prop.GetColor()), "edgeColor": _color(prop.GetEdgeColor()),
            "opacity": prop.GetOpacity(), "lighting": prop.GetLighting(),
            "repeat": bool(texture and texture.GetRepeat()),
            "flat": prop.GetInterpolation() == 0,
            "wire": prop.GetRepresentationAsString() == "Wireframe", "edges": prop.GetEdgeVisibility(),
            "points": prop.GetRepresentationAsString() == "Points", "pointSize": prop.GetPointSize(),
            "planes": [[*plane.GetNormal(), -np.dot(plane.GetNormal(), plane.GetOrigin())]
                       for plane in planes] if planes is not None else [],
        }

    @staticmethod
    def _annotations(renderer):
        annotations = []
        for actor in renderer.GetViewProps():
            if not actor.GetVisibility():
                continue
            if actor.IsA("vtkBillboardTextActor3D"):
                prop = actor.GetTextProperty()
                annotations.append({"text": actor.GetInput(), "world": actor.GetPosition(),
                                    "color": _color(prop.GetColor()), "size": prop.GetFontSize()})
            elif actor.IsA("vtkScalarBarActor") and actor.GetLookupTable() is not None:
                table = actor.GetLookupTable()
                low, high = table.GetRange()
                colors = []
                for value in np.linspace(low, high, 24):
                    rgb = [0.0, 0.0, 0.0]
                    table.GetColor(value, rgb)
                    colors.append(_color(rgb))
                annotations.append({"legend": colors, "title": actor.GetTitle(),
                                    "range": [low, high], "position": actor.GetPosition(),
                                    "vertical": actor.GetOrientation() == 1})
            elif actor.IsA("vtkTextActor"):
                coord = actor.GetPositionCoordinate().GetComputedDisplayValue(renderer)
                prop = actor.GetTextProperty()
                annotations.append({"text": actor.GetInput(), "pixels": coord,
                                    "color": _color(prop.GetColor()), "size": prop.GetFontSize()})
            elif actor.IsA("vtkAxesActor") and actor.GetAxisLabels():
                for axis in "XYZ":
                    caption = getattr(actor, f"Get{axis}AxisCaptionActor2D")()
                    prop = caption.GetCaptionTextProperty()
                    annotations.append({"text": caption.GetCaption(), "world": caption.GetAttachmentPoint(),
                                        "color": _color(prop.GetColor()), "size": prop.GetFontSize()})
        return annotations

    def _sync(self):
        try:
            if self.initialized:
                self._publish()
            else:
                self.page().runJavaScript(_VIEWPORT_STATUS, self._update_status)
        except Exception as exc:
            _LOG.exception("Could not prepare the Three.js viewport")
            self._report_failure(str(exc))

    def _publish(self):
        live = set()
        scene = []
        views = []
        renderers = sorted((renderer for renderer in self.window.GetRenderers() if renderer.GetDraw()),
                           key=lambda renderer: renderer.GetLayer())
        for renderer in renderers:
            camera = renderer.GetActiveCamera()
            actors = [self._actor(actor, live) for actor in renderer.GetActors()]
            scale = next(({"depth": 1 if camera.GetParallelProjection() else camera.GetDistance()}
                          for prop in renderer.GetViewProps()
                          if prop.IsA("vtkLegendScaleActor") and prop.GetVisibility()
                          and prop.GetBottomAxisVisibility()), None)
            lights = [{"color": _color(light.GetDiffuseColor()), "intensity": light.GetIntensity(),
                       "position": light.GetTransformedPosition(), "target": light.GetTransformedFocalPoint()}
                      for light in renderer.GetLights() if light.GetSwitch()]
            scene.append({
                "layer": renderer.GetLayer(), "viewport": renderer.GetViewport(),
                "background": _color(renderer.GetBackground()),
                "lightCount": len(lights),
                "actors": [actor for actor in actors if actor is not None],
            })
            views.append({
                "view": _matrix(camera.GetModelViewTransformMatrix()),
                "projection": _matrix(camera.GetProjectionTransformMatrix(renderer.GetTiledAspectRatio(), -1, 1)),
                "annotations": self._annotations(renderer),
                "lights": lights,
                "scale": scale,
            })
        for key in self.meshes.keys() - live:
            token, _ = self.meshes.pop(key)
            self.assets.payloads.pop(token, None)
        if scene != self.previous_scene:
            self.previous_scene = scene
            self.previous_views = views
            self.page().runJavaScript(f"window.viewport?.setFrame({json.dumps(scene)}, {json.dumps(views)})")
        elif views != self.previous_views:
            self.previous_views = views
            self.page().runJavaScript(f"window.viewport?.setView({json.dumps(views)})")
        self.page().runJavaScript(_VIEWPORT_STATUS, self._update_status)

    def _update_status(self, response):
        if not isValid(self) or not self.enabled or self.failed:
            return
        result = json.loads(response) if response else None
        status = result["status"] if result else None
        if status == "initialized":
            self.initialized = True
            self._schedule()
        elif status == "ready":
            for token in result["meshes"]:
                self.assets.payloads.pop(token, None)
            if self.message.isVisible():
                self.pointer_surface.raise_()
            self.message.hide()
        elif status and status != "loading":
            self._report_failure(status)
        elif self.initialized or self.startup.elapsed() < 8000:
            self.timer.start(50)
        else:
            self._report_failure("The Three.js module did not initialize.")
