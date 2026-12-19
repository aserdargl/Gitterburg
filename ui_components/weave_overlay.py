"""Interactive profile handles in the Weave viewport, in model coordinates."""

import numpy as np
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QPen, QPolygonF

from core.weave_density import curve_values, weights
from core.weave_design import thickness_factor


def tint(f):
    return QColor.fromHsvF(0.64 * (1 - f), 0.83, 0.83)


class Overlay:
    def __init__(self, e):
        self.e = e
        self.drag = None
        self.handles = []

    def colors(self):
        e = self.e
        mode = e.design["color"]
        if not mode:
            return {}
        paths = list(e.solid.paths())
        if not paths:
            return {}
        p = np.array([line[len(line) // 2] if len(line) > 2 else line.mean(axis=0) for line in paths])
        points = np.concatenate(paths)
        lo, hi = points.min(0), points.max(0)
        f = ((p - lo) / np.maximum(hi - lo, 1e-9)).clip(0, 1)
        xyz = p - (lo + hi) / 2
        r = np.linalg.norm(xyz[:, :2], axis=1)
        theta = np.degrees(np.arctan2(xyz[:, 1], xyz[:, 0])) % 360
        if mode == 1:
            d = e.density if "density" not in e.inactive else {"bands": []}
            values = np.ones(len(p))
            for k, c in d.get("curves", {}).items():
                if not c["enabled"]:
                    continue
                if k in ("X", "Y", "Z"):
                    t = f[:, "XYZ".index(k)]
                elif k == "theta":
                    t = theta / 360
                elif k == "latitude":
                    t = 0.5 + np.arctan2(xyz[:, 2], r) / np.pi
                elif k == "tube":
                    t = (np.arctan2(r - (e.size[0] + e.size[1]) / 2, -xyz[:, 2]) / (2 * np.pi)) % 1
                else:
                    t = r / max(1e-9, max(hi[:2] - lo[:2]) / 2)
                values *= curve_values(c, k, 100 * t.clip(0, 1))
            if d["bands"]:
                values *= [weights(np.array([100 * h]), a, d["bands"])[0] for h, a in zip(f[:, 2], theta)]
        else:
            spec = e.solid.settings()
            values = (
                spec.width * (1 + f[:, 2] * (spec.top / 100 - 1)) * thickness_factor(p, e.design, (lo, hi))
            )
            values = values.clip(*e.design["limits"])
        self.range = values.min(), values.max()
        scale = (values - values.min()) / max(1e-9, np.ptp(values))
        return dict(zip([*sorted(e.edges), *e.curves], map(tint, scale)))

    def target(self):
        e = self.e
        if not e.design["overlay"] or not e.workbench or e.workbench.current in e.inactive:
            return None
        return {"profile": e.panel, "density": e.density_panel.spline, "solid": e.advanced.thick if e.solid.group.isChecked() else None}.get(
            e.workbench.current
        )

    def draw(self, p, colors):
        e = self.e
        v = e.view
        self.handles = []
        if colors:
            for i in range(100):
                p.setPen(QPen(tint(i / 99), 1))
                p.drawLine(18 + i, 18, 18 + i, 27)
            p.setPen(QColor("#153d60"))
            a, b = self.range
            scale = e.unit_factor if e.design["color"] == 2 else 1
            unit = e.unit if e.design["color"] == 2 else "x"
            p.drawText(16, 44, f"{a*scale:.4g} ... {b*scale:.4g} {unit}")
        target = self.target()
        if target is None or not len(e.nodes):
            return
        plot = target.plot
        axis = plot.axis
        k = "XYZ".index(axis) if axis in ("X", "Y", "Z") else (0 if axis == "R" else 2)
        direction = np.eye(3)[k]
        lo, hi = e.nodes.min(0), e.nodes.max(0)
        centre = (lo + hi) / 2
        span = max(hi[k] - lo[k], 0.1 * v.radius)
        vect = np.cross(direction, v.direction)
        if np.linalg.norm(vect) < 1e-5:
            vect = v.right
        vect = vect / np.linalg.norm(vect)
        # The profile plane is parallel to the chosen axis and faces the camera.
        origin = centre - direction * span / 2
        if axis == "R":
            origin = centre
            span /= 2
        if self.drag:
            origin, direction, vect, span, top = self.drag[:5]
        else:
            top = plot.top
        key = getattr(target, "key", axis)
        ts = np.linspace(0, 100, 121)

        def projected(h, value):
            t = np.asarray(h) / 100
            amplitude = np.asarray(value) / top
            if key in ("theta", "tube", "latitude"):
                angle = t * 2 * np.pi if key != "latitude" else (t - 0.5) * np.pi
                a, b = np.cos(angle), np.sin(angle)
                if key == "theta":
                    vec = np.column_stack((a, b, np.zeros_like(a)))
                elif key == "latitude":
                    vec = np.column_stack((a, np.zeros_like(a), b))
                else:
                    vec = np.column_stack((b, np.zeros_like(a), -a))
                pts = centre + vec * (v.radius * (0.32 + 0.55 * amplitude))[:, None]
                if key == "tube":
                    pts = centre + (pts - centre) * 0.48 + [0.45 * v.radius, 0, 0]
            else:
                pts = origin + np.outer(t, direction) * span + np.outer(amplitude, vect) * v.radius * 0.65
            return v.project(pts)[:, :2]

        base = projected(ts, np.zeros_like(ts))
        p.setPen(QPen(QColor("#087e8b"), 2, Qt.DashLine))
        p.drawPolyline(QPolygonF([QPointF(*q) for q in base]))
        p.drawText(QPointF(*base[-1]), axis)
        h = plot.rows[target.index][0]
        corners = np.tile(centre, (4, 1))
        for d, signs in zip([i for i in range(3) if i != k], ([0, 1, 1, 0], [0, 0, 1, 1])):
            corners[:, d] = np.where(signs, hi[d], lo[d])
        corners[:, k] = origin[k] + span * h / 100
        if key == "theta":
            angle = h * np.pi / 50
            corners[:, :2] = centre[:2] + np.outer([0, 1, 1, 0], [np.cos(angle), np.sin(angle)]) * v.radius
            corners[:, 2] = [lo[2], lo[2], hi[2], hi[2]]
        elif key == "latitude":
            corners[:, 2] = centre[2] + span / 2 * np.sin(np.pi * (h / 100 - 0.5))
        elif key == "tube":
            corners[:, 2] = centre[2] - span / 2 * np.cos(h * np.pi / 50)
        p.setBrush(QColor(48, 138, 181, 22))
        p.drawPolygon(QPolygonF([QPointF(x, y) for x, y, _ in v.project(corners)]))
        p.setBrush(Qt.NoBrush)
        values = plot.evaluate(ts)
        for c, color in enumerate(plot.colors):
            p.setPen(QPen(QColor(color), 2, Qt.DashLine if c else Qt.SolidLine))
            p.drawPolyline(QPolygonF([QPointF(*q) for q in projected(ts, values[:, c])]))
            for i, row in enumerate(plot.rows):
                xy = projected([row[0]], [row[c + 1]])[0]
                p.setBrush(QColor(color) if i == target.index else Qt.white)
                p.drawEllipse(QPointF(*xy), 6 - c * 2, 6 - c * 2)
                delta = 0.01
                slopes = projected([row[0] + delta, row[0]], [row[c + 1], row[c + 1] + delta])
                inverse = np.linalg.pinv((slopes - xy).T / delta, rcond=0.025)
                self.handles.append((xy, i, c + 1, origin, direction, vect, span, top, inverse))

    def press(self, pos):
        target = self.target()
        if not target or not self.handles:
            return False
        xy = np.array([pos.x(), pos.y()])
        hit = min(self.handles, key=lambda h: np.linalg.norm(xy - h[0]))
        if np.linalg.norm(xy - hit[0]) > 10:
            return False
        _, i, c, *basis = hit
        target.select(i)
        target.plot.started.emit()
        self.drag = (*basis, target.plot.rows[i].copy(), c, target)
        return True

    def move(self, delta):
        inv, row, c, target = self.drag[-4:]
        dh, dv = inv @ [delta.x(), delta.y()]
        h, value = row[0] + dh, row[c] + dv
        if target.plot.snap:
            h = round(h / 5) * 5
            value = round(value / target.plot.step) * target.plot.step
        target.plot.moved.emit(c, round(h, 2), round(value, 2))

    def release(self):
        target = self.drag[-1]
        self.drag = None
        target.plot.finished.emit()
        self.e.view.fit_bounds()
        self.e.view.update()
