"""Direct grabs of the visible Weave parent surface."""
import numpy as np
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QPen
from PySide6.QtWidgets import QCheckBox, QLabel

from core.weave_refinement import pull_mesh


def front_hit(mesh, axes, xy):
    # Match the orthographic projection and back-face culling of solid_preview.
    right, up, toward = axes
    projected = mesh.vertices @ np.array([right, -up, toward]).T
    a, b, c = projected[mesh.faces].transpose(1, 0, 2)
    u, v = b-a, c-a
    det = u[:, 0]*v[:, 1] - u[:, 1]*v[:, 0]
    ids = np.flatnonzero(det < 0)
    dx, dy = (xy-a[ids, :2]).T
    s = (dx*v[ids, 1]-dy*v[ids, 0])/det[ids]
    t = (dy*u[ids, 0]-dx*u[ids, 1])/det[ids]
    inside = (s >= -1e-8) & (t >= -1e-8) & (s+t <= 1+1e-8)
    if not inside.any():
        return None
    hits = ids[inside]
    depth = a[hits, 2]+s[inside]*u[hits, 2]+t[inside]*v[hits, 2]
    return xy[0]*right - xy[1]*up + depth.max()*toward


class SurfaceBrush:
    # Multiples of four keep the box corners and cap seams aligned.
    RESOLUTIONS = (24, 36, 48, 64, 80)

    def __init__(self, body):
        self.body = body
        self.editor = body.editor
        self.enabled = QCheckBox()
        body.caption(self.enabled, "Pull surface", "Y\u00fczeyi \u00e7ek")
        body.layout.addWidget(self.enabled)
        self.radius = body.number("Radius (mm)", "Yar\u0131\u00e7ap (mm)", .01, 1e9)
        self.radius.setValue(15)
        self.density = body.number("Mesh density (1-5)", "A\u011f s\u0131kl\u0131\u011f\u0131 (1-5)", 1, len(self.RESOLUTIONS), 0)
        self.density.setValue(3)
        self.density.valueChanged.connect(self.rebuild_mesh)
        self.show_mesh = QCheckBox()
        body.caption(self.show_mesh, "Show surface mesh", "Y\u00fczey a\u011f\u0131n\u0131 g\u00f6ster")
        body.layout.addWidget(self.show_mesh)
        self.show_mesh.toggled.connect(lambda: self.editor.view.update())
        self.undo, self.clear = body.buttons([
            ("Undo pull", "Geri al", lambda: self.replace(self.rows[:-1])),
            ("Clear pulls", "Temizle", lambda: self.replace([])),
        ])
        self.help = QLabel()
        self.help.setWordWrap(True)
        body.caption(self.help,
                     "Shift + click to mark or unmark a node. Ctrl + drag a mark to move only that node, "
                     "or drag elsewhere with Ctrl to pull the surface. Add Shift for depth.",
                     "Shift + t\u0131k ile d\u00fc\u011f\u00fcm i\u015faretini ekleyin veya kald\u0131r\u0131n. "
                     "Ctrl ile i\u015fareti s\u00fcr\u00fckleyerek tek d\u00fc\u011f\u00fcm\u00fc, "
                     "ba\u015fka yerde y\u00fczeyi \u00e7ekin. Derinlik i\u00e7in Shift de bas\u0131l\u0131 olsun.")
        body.layout.addWidget(self.help)
        self.enabled.toggled.connect(self.sync)
        self.reset()

    @property
    def resolution(self):
        return self.RESOLUTIONS[int(self.density.value()) - 1]

    def rebuild_mesh(self):
        self.body.invalidate()
        self.editor.view.update()

    def reset(self, settings=None):
        self.origin = self.stroke = self.start_mesh = None
        self.node = None
        settings = settings or {}
        saved = settings.get("surface_marks")
        self.marks = {
            key: {i for i in ids if type(i) is int and i >= 0}
            for key, ids in saved.items() if isinstance(ids, list)
        } if isinstance(saved, dict) else {}
        level = settings.get("pull_mesh_density", 3)
        self.density.setValue(level if type(level) is int and 1 <= level <= len(self.RESOLUTIONS) else 3)
        self.show_mesh.setChecked(settings.get("show_pull_mesh") is True)
        self.enabled.setChecked(False)
        self.sync()

    @property
    def rows(self):
        return self.editor.pulls.get(self.editor.shape, [])

    def sync(self):
        active = self.enabled.isChecked()
        for widget in (self.radius.parentWidget(), self.density.parentWidget(), self.show_mesh,
                       self.undo.parentWidget(), self.help):
            widget.setVisible(active)
        self.body.hint.setVisible(not active)
        if active:
            self.undo.setEnabled(bool(self.rows))
            self.clear.setEnabled(bool(self.rows))
        self.editor.view.update()

    def replace(self, rows):
        undoing = len(rows) < len(self.rows)
        if rows:
            self.editor.pulls[self.editor.shape] = rows
        else:
            self.editor.pulls.pop(self.editor.shape, None)
        self.sync()
        self.editor.ffd.evaluate()
        self.editor.refresh()
        if undoing and self.marks:
            # IDs appended by the discarded stroke may be reused by the next pull.
            marks = self.marks.get(self.mark_key)
            if marks:
                marks.intersection_update(i for i in tuple(marks) if i < len(self.body.mesh.vertices))

    @property
    def mark_key(self):
        mesh = self.body.mesh
        count = mesh.metadata.get("base_count", len(mesh.vertices))
        return f"{self.editor.shape}/{self.resolution}/{count}"

    def visible_nodes(self, pos=None, marked=False):
        b = self.body
        axes = self.editor.view.camera_axes()
        vertices = b.mesh.vertices
        if marked:
            ids = sorted(i for i in self.marks.get(self.mark_key, ()) if i < len(vertices))
            if not ids:
                return
        else:
            ids = np.arange(len(vertices))
        projected = vertices[ids] @ np.array([axes[0], -axes[1], axes[2]]).T
        scale = b.image_rect.width() * .92 / b._span
        center = b.image_rect.center()
        screen = (projected[:, :2] - b._mid) * scale + [center.x(), center.y()]
        if pos is None:
            candidates = range(len(ids))
        else:
            distance = np.linalg.norm(screen - [pos.x(), pos.y()], axis=1)
            near = np.flatnonzero(distance <= 10)
            candidates = near[np.lexsort((-projected[near, 2], distance[near]))]
        for k in candidates:
            hit = front_hit(b.mesh, axes, projected[k, :2])
            if hit is not None and hit @ axes[2] <= projected[k, 2] + b._span * 1e-7:
                yield int(ids[k]), QPointF(*screen[k])

    def toggle_mark(self, pos):
        match = next(self.visible_nodes(pos), None)
        if match is not None:
            self.enabled.setChecked(True)
            marks = self.marks.setdefault(self.mark_key, set())
            marks.symmetric_difference_update([match[0]])
            self.editor.view.update()

    def press(self, pos, depth):
        b = self.body
        self.scale = b.image_rect.width()*.92/b._span
        self.mid = b._mid
        delta = pos - b.image_rect.center()
        xy = self.mid + np.array([delta.x(), delta.y()])/self.scale
        match = next(self.visible_nodes(pos, marked=True), None)
        self.node = match[0] if match else None
        if self.node is not None:
            hit = b.mesh.vertices[self.node].copy()
            # Reuse the saved pull field for strands and volume integration.
            # Its compact support ends before the closest other mesh node.
            distances = np.linalg.norm(b.mesh.vertices - hit, axis=1)
            distances[self.node] = np.inf
            self.support = float(distances.min()) * .999999
            if not self.support:
                return
        else:
            hit = front_hit(b.mesh, self.editor.view.camera_axes(), xy)
            self.support = self.radius.value()
        if hit is not None:
            self.origin = hit
            self.depth = depth
            self.start_mesh = b.mesh
            self.position = pos
            self.editor.view.update()

    def move(self, delta):
        view = self.editor.view
        motion = (-delta.y()*view.direction if self.depth else
                  delta.x()*view.right-delta.y()*view.up)/self.scale
        self.stroke = [*self.origin.tolist(), self.support, *motion.tolist()]
        self.body._mesh = pull_mesh(self.start_mesh, self.stroke)
        self.body._image_key = None
        view.update()

    def draw(self, painter):
        painter.setPen(QPen(Qt.white, 2))
        painter.setBrush(QColor("#d46115"))
        for _, position in self.visible_nodes(marked=True):
            painter.drawEllipse(position, 6, 6)
        if self.origin is None or self.node is not None:
            return
        painter.setPen(QPen(QColor("#1764ad"), 1, Qt.DashLine))
        painter.setBrush(Qt.NoBrush)
        r = self.radius.value()*self.scale
        painter.drawEllipse(self.position, r, r)

    def release(self, cancel=False):
        self.node = None
        stroke = self.stroke
        self.origin = self.stroke = self.start_mesh = None
        if not cancel and stroke and any(stroke[4:]):
            self.replace([*self.rows, stroke])
        else:
            self.body.invalidate()
            self.editor.view.update()
