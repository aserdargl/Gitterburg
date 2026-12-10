"""Stream indexed plate geometry once and drive the Three.js view from the Qt camera."""

from itertools import count
import json
import logging
from struct import pack
from weakref import ref

import numpy as np
from PySide6.QtCore import (
    QBuffer, QCoreApplication, QElapsedTimer, QIODevice, QObject, QRunnable, QThreadPool, QTimer, Qt, QUrl, Signal,
)
from PySide6.QtGui import QColor
from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile, QWebEngineUrlRequestJob, QWebEngineUrlSchemeHandler
from PySide6.QtWebEngineWidgets import QWebEngineView
from shiboken6 import isValid

from resources import resource_path
from ui_components.plate_surface_drawing import PlatePartDrawing
from ui_components.plate_webgl_scheme import ORIGIN, SCHEME

_LOG = logging.getLogger(__name__)
_IDS = count(1)
_MIME_TYPES = {
    "/index.html": b"text/html",
    "/plate.js": b"text/javascript",
    "/viewport.html": b"text/html",
    "/viewport.js": b"text/javascript",
    "/three.module.min.js": b"text/javascript",
    "/three.core.min.js": b"text/javascript",
}


class PlateAssets(QWebEngineUrlSchemeHandler):
    def __init__(self, parent):
        super().__init__(parent)
        self.payloads = {}
        self.assets = {}

    def requestStarted(self, job):  # noqa: N802 - Qt override
        url = job.requestUrl()
        path = url.path()
        if url.host() != "view":
            job.fail(QWebEngineUrlRequestJob.Error.RequestDenied)
            return
        mime = _MIME_TYPES.get(path, b"application/octet-stream")
        data = self.assets.get(path)
        if data is None and path in _MIME_TYPES:
            try:
                data = resource_path(f"assets/plate_webgl{path}").read_bytes()
            except OSError:
                job.fail(QWebEngineUrlRequestJob.Error.UrlNotFound)
                return
            self.assets[path] = data
        elif data is None and path.startswith("/mesh/"):
            data = self.payloads.get(path.removeprefix("/mesh/"))
        if data is None:
            job.fail(QWebEngineUrlRequestJob.Error.UrlNotFound)
            return
        buffer = QBuffer(job)
        buffer.setData(data)
        buffer.open(QIODevice.OpenModeFlag.ReadOnly)
        job.reply(mime, buffer)


class PlatePage(QWebEnginePage):
    def acceptNavigationRequest(self, url, _navigation_type, _is_main_frame):  # noqa: N802 - Qt override
        return url.scheme() == SCHEME and url.host() == "view"

    def javaScriptConsoleMessage(self, level, message, line, source):  # noqa: N802 - Qt override
        if level == QWebEnginePage.JavaScriptConsoleMessageLevel.ErrorMessageLevel:
            _LOG.error("WebGL plate script %s:%s: %s", source, line, message)


def _profile():
    app = QCoreApplication.instance()
    profile = getattr(app, "_plate_webgl_profile", None)
    if profile is None:
        profile = QWebEngineProfile(app)
        profile.plate_assets = PlateAssets(profile)
        profile.installUrlSchemeHandler(SCHEME.encode(), profile.plate_assets)
        app._plate_webgl_profile = profile
    return profile


def encode_plate_mesh(drawing):
    """Pack full indexed topology relative to the part origin for GPU upload."""
    chunks = []
    for mesh, offset, tint in drawing.meshes():
        vertices = np.ascontiguousarray(mesh.vertices + offset, dtype="<f4")
        faces = np.ascontiguousarray(mesh.faces, dtype="<u4")
        chunks.append((pack("<III", len(vertices), faces.size, int(tint.rgba() == drawing.support_color)),
                       vertices.tobytes(), faces.tobytes()))
    return b"".join([pack("<I", len(chunks)), *(data for chunk in chunks for data in chunk)])


class _UploadSignals(QObject):
    finished = Signal(object)


def encode_toolpaths(data, colors):
    """Pack each role contiguously with a prefix table for layer draw ranges."""
    payload = []
    for role in colors:
        counts = [len(layer.paths.get(role, ())) for layer in data.layers]
        ends = np.cumsum([0, *counts], dtype="<u4")
        vertices = np.empty((int(ends[-1]), 2, 3), dtype="<f4")
        for index, layer in enumerate(data.layers):
            if counts[index]:
                lines = vertices[ends[index]:ends[index + 1]]
                lines[:, :, :2] = layer.paths[role].reshape(-1, 2, 2)
                lines[:, :, 2] = layer.height
        payload.extend((ends.tobytes(), vertices.tobytes()))
    return b"".join(payload)


class _PrepareMeshes(QRunnable):
    def __init__(self, requests, encoder=encode_plate_mesh):
        super().__init__()
        self.requests = requests
        self.encoder = encoder
        self.signals = _UploadSignals()

    def run(self):
        try:
            result = {token: self.encoder(data) for token, data in self.requests}
        except Exception:
            _LOG.exception("Could not prepare WebGL plate geometry")
            result = None
        if isValid(self.signals):
            self.signals.finished.emit(result)


class PlateWebView(QObject):
    def __init__(self, parent):
        super().__init__(parent)
        profile = _profile()
        self.assets = profile.plate_assets
        self.view = QWebEngineView(parent)
        self.view.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.view.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.view.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        self.view.setGeometry(parent.rect())
        self.page = PlatePage(profile, self.view)
        self.page.setBackgroundColor(QColor(Qt.GlobalColor.transparent))
        self.view.setPage(self.page)
        self.page.renderProcessTerminated.connect(lambda *_: self._fail("WebEngine renderer exited"))
        self.view.loadFinished.connect(self._loaded)
        self.parentWidget = parent
        self.enabled = False
        self.initialized = False
        self.failed = False
        self.ready_revision = None
        self.revision = 0
        self.camera = None
        self.camera_sent = None
        self.camera_inflight = False
        self.area_overlay = None
        self.area_overlay_sent = None
        self.area_overlay_inflight = False
        self.scene = None
        self.sent_scene = None
        self.bed = None
        self.sent_bed = None
        self.mesh_ids = {}
        self.owned_tokens = set()
        self.uploaded = set()
        self.preparing = False
        self.path_data = None
        self.paths = None
        self.sent_paths = None
        self.startup = QElapsedTimer()
        self.poll = QTimer(self)
        self.poll.setInterval(40)
        self.poll.timeout.connect(self._check_status)
        self.camera_timer = QTimer(self)
        self.camera_timer.setSingleShot(True)
        self.camera_timer.timeout.connect(self._flush_camera)
        self.view.load(QUrl(ORIGIN + "index.html"))
        parent.destroyed.connect(lambda *_: self._drop_payloads())

    def _drop_payloads(self):
        for token in self.owned_tokens:
            self.assets.payloads.pop(token, None)

    def _loaded(self, success):
        if success:
            self.startup.start()
            if self.enabled:
                self.poll.start()
        else:
            self._fail("WebGL plate page did not load")

    def _fail(self, message):
        if self.failed or not isValid(self.view):
            return
        self.failed = True
        self.poll.stop()
        self.camera_timer.stop()
        self.view.hide()
        self._drop_payloads()
        _LOG.warning("Three.js plate preview unavailable: %s", message)
        self.parentWidget.update()

    def _check_status(self):
        if self.enabled:
            self.page.runJavaScript("JSON.stringify(window.plateStatus ?? null)", self._update_status)

    def _update_status(self, response):
        if self.failed or not response or not isValid(self.parentWidget):
            return
        status = json.loads(response)
        if not status:
            if self.startup.isValid() and self.startup.elapsed() > 8000:
                self._fail("the Three.js module did not initialize")
            return
        phase = status["phase"]
        if phase == "failed":
            self._fail(status.get("message", "WebGL could not draw the plate"))
            return
        if not self.initialized and phase == "initialized":
            self.initialized = True
            self._send_scene()
            self._send_camera()
            self._send_area_overlay()
        if phase == "ready" and status["revision"] == self.revision and self.ready_revision != self.revision:
            self.ready_revision = self.revision
            tokens = [self.sent_paths["mesh"]] if self.sent_paths else [part["mesh"] for part in self.sent_scene]
            for token in tokens:
                if token in self.owned_tokens:
                    self.uploaded.add(token)
                    self.assets.payloads.pop(token, None)
            self.poll.setInterval(500)
            self.parentWidget.update()

    def set_enabled(self, enabled):
        enabled = enabled and not self.failed
        if self.enabled != enabled:
            self.enabled = enabled
            self.view.setVisible(enabled)
            if enabled:
                self.poll.start(40)
                self._send_camera()
                self._send_area_overlay()
            else:
                self.poll.stop()
                self.camera_timer.stop()

    def sync(self, drawings, bed, camera):
        self.set_enabled(True)
        if self.failed:
            return False
        scene = []
        requests = []
        live_keys = set()
        for drawing in drawings:
            key = drawing.specimen, tuple(map(id, drawing.previews)) if drawing.previews is not None else None
            live_keys.add(key)
            if key not in self.mesh_ids:
                token = str(next(_IDS))
                self.mesh_ids[key] = token, drawing.previews
                self.owned_tokens.add(token)
            token, _ = self.mesh_ids[key]
            if token not in self.uploaded and token not in self.assets.payloads:
                requests.append((token, PlatePartDrawing(drawing.specimen, (0, 0, 0), 0xff000000,
                                                          0xffffffff, None, drawing.previews)))
            x, y, z = drawing.origin
            width, depth, height = drawing.specimen.size
            scene.append({"mesh": token, "origin": [x, y, z], "anchor": [x + width / 2, y + depth / 2, z + height],
                          "label": drawing.label, "color": QColor.fromRgba(drawing.color).name(),
                          "supportColor": QColor.fromRgba(drawing.support_color).name()})
        for key in self.mesh_ids.keys() - live_keys:
            token, _ = self.mesh_ids.pop(key)
            self.assets.payloads.pop(token, None)
            self.owned_tokens.discard(token)
            self.uploaded.discard(token)
        self.scene = scene
        self.bed = bed
        if requests:
            self._prepare(list(dict(requests).items()))
        self._send_scene()
        if self.camera != camera:
            self.camera = camera
            self._send_camera()
        return self.sent_scene == self.scene and self.sent_bed is self.bed and self.ready_revision == self.revision

    def sync_toolpaths(self, data, colors, camera):
        self.set_enabled(True)
        if self.failed:
            return False
        if self.path_data is None or data is not self.path_data():
            self._drop_payloads()
            self.owned_tokens.clear()
            self.uploaded.clear()
            token = str(next(_IDS))
            self.owned_tokens.add(token)
            self.path_data = ref(data)
            self.paths = {"mesh": token, "layers": len(data.layers), "colors": list(colors.values())}
        token = self.paths["mesh"]
        if token not in self.uploaded and token not in self.assets.payloads:
            self._prepare([(token, data)], lambda source: encode_toolpaths(source, colors))
        self._send_scene()
        if self.camera != camera:
            self.camera = camera
            self._send_camera()
        return self.sent_paths == self.paths and self.ready_revision == self.revision

    def _prepare(self, requests, encoder=encode_plate_mesh):
        if not self.preparing:
            self.preparing = True
            task = _PrepareMeshes(requests, encoder)
            task.signals.finished.connect(self._mesh_ready)
            QThreadPool.globalInstance().start(task)

    def _mesh_ready(self, payloads):
        self.preparing = False
        if payloads is None:
            self._fail("could not encode the preview geometry")
            return
        for token in self.owned_tokens.intersection(payloads):
            self.assets.payloads[token] = payloads[token]
        self.parentWidget.update()

    def _send_scene(self):
        if not self.initialized or not self.enabled:
            return
        if self.paths is not None:
            if self.sent_paths == self.paths or self.paths["mesh"] not in self.assets.payloads:
                return
            self.revision += 1
            self.sent_paths = self.paths
            self.poll.setInterval(40)
            self.page.runJavaScript(f"window.plate.setToolpaths({json.dumps(self.paths)}, {self.revision})")
            return
        if self.scene is None or (self.sent_scene == self.scene and self.sent_bed is self.bed):
            return
        if any(part["mesh"] not in self.uploaded and part["mesh"] not in self.assets.payloads for part in self.scene):
            return
        self.revision += 1
        self.sent_scene = self.scene
        self.sent_bed = self.bed
        self.poll.setInterval(40)
        self.page.runJavaScript(f"window.plate.setScene({json.dumps(self.scene)}, {json.dumps(self.bed)}, {self.revision})")

    def _send_camera(self):
        if (self.initialized and self.enabled and not self.camera_inflight
                and self.camera != self.camera_sent and not self.camera_timer.isActive()):
            self.camera_timer.start()

    def _flush_camera(self):
        self.camera_sent = self.camera
        self.camera_inflight = True
        self.page.runJavaScript(f"window.plate.setCamera({json.dumps(self.camera_sent)})", self._camera_drawn)

    def _camera_drawn(self, _):
        self.camera_inflight = False
        if not self.failed and isValid(self.parentWidget):
            self._send_camera()

    def set_area_overlay(self, preview):
        self.area_overlay = preview
        self._send_area_overlay()

    def _send_area_overlay(self):
        if (self.failed or not self.initialized or not self.enabled or self.area_overlay_inflight
                or self.area_overlay == self.area_overlay_sent):
            return
        self.area_overlay_sent = self.area_overlay
        self.area_overlay_inflight = True
        payload = json.dumps(self.area_overlay)
        self.page.runJavaScript(f"window.plate.setAreaOverlay({payload})", self._area_overlay_drawn)

    def _area_overlay_drawn(self, _):
        self.area_overlay_inflight = False
        if isValid(self.parentWidget):
            self._send_area_overlay()
