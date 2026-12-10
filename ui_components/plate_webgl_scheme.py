"""Register the app-local build plate origin before Qt starts."""

import os
import sys

SCHEME = "gitterburg-plate"
ORIGIN = f"{SCHEME}://view/"
_registered = False


def plate_scheme_registered():
    return _registered


def paint_plate_placeholder(widget, web, has_content):
    """Keep toolpaths and plate geometry in the WebGL layer, including on startup failure."""
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QColor, QPainter

    from constants import C_BG_PANEL, C_TEXT_BLUE

    with QPainter(widget) as painter:
        painter.fillRect(widget.rect(), QColor(C_BG_PANEL))
        if has_content and (web is None or web.failed or web.ready_revision is None):
            painter.setPen(QColor(C_TEXT_BLUE))
            message = ("Three.js preview unavailable." if web is None or web.failed
                       else "Preparing Three.js preview...")
            painter.drawText(widget.rect(), Qt.AlignmentFlag.AlignCenter, message)


def register_plate_scheme():
    global _registered
    if (os.environ.get("QT_QPA_PLATFORM", "").split(":")[0] in {"offscreen", "minimal"}
            and os.environ.get("GITTERBURG_PLATE_WEBGL_OFFSCREEN") != "1"):
        return
    try:
        from PySide6.QtWebEngineCore import QWebEngineUrlScheme
    except ImportError:
        return

    if QWebEngineUrlScheme.schemeByName(SCHEME.encode()).name():
        _registered = True
        return
    if sys.platform == "win32":
        # QWidget composition can lose ANGLE's shared D3D surface. Software composition
        # keeps that surface out of the Qt compositor while WebGL still uses the GPU.
        flags = os.environ.get("QTWEBENGINE_CHROMIUM_FLAGS", "")
        if "--disable-gpu-compositing" not in flags.split():
            os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = f"{flags} --disable-gpu-compositing".strip()
    scheme = QWebEngineUrlScheme(SCHEME.encode())
    scheme.setSyntax(QWebEngineUrlScheme.Syntax.Host)
    scheme.setFlags(QWebEngineUrlScheme.Flag.SecureScheme | QWebEngineUrlScheme.Flag.CorsEnabled
                    | QWebEngineUrlScheme.Flag.FetchApiAllowed)
    QWebEngineUrlScheme.registerScheme(scheme)
    _registered = True
