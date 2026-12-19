"""Structure creation commands with native toolbar overflow."""

from PySide6.QtCore import Qt, QSize
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QTabBar, QToolBar, QMenu, QToolButton



PATHS = {
    "Stochastic Foam": "M2 10Q2 2 9 3Q15 5 11 11Q6 16 2 10ZM14 4Q22 1 22 9Q19 15 14 11ZM4 15Q10 12 12 19Q4 25 4 15ZM14 16Q22 11 21 19Q15 24 14 16Z",
    "Gaussian Random Field": "M2 19C12 19 7 4 12 4S12 19 22 19M2 22H22M4 12H5M19 8H20",
    "Reaction-Diffusion": "M2 5Q8 0 14 5T22 4M2 12Q8 6 14 12T22 11M2 19Q8 13 14 19T22 18",
    "Voronoi Cell": "M2 2H22V22H2ZM9 2L7 10L2 14M7 10L15 13L22 8M15 13L16 22",
    "Advanced Voronoi": "M2 2H22V22H2ZM9 2L7 10L2 14M7 10L15 13L22 8M15 13L16 22M4 6H5M14 7H16M8 16H10M18 16H20",
    "Wang Tile": "M2 2H22V22H2ZM12 2V22M2 12H22M2 2L22 22M2 22L22 2",
    "Stochastic Reconstruction": "M2 3H9V10H2ZM14 14H21V21H14ZM14 3H21V10M2 14V21H9M12 12L16 8",
    "Spinodal / Cahn-Hilliard": "M2 4C19 1 4 18 22 20M2 12C11 5 4 23 15 21M12 3C22 3 12 15 22 12",
    "Core Layers": "M2 6L12 2L22 6L12 10ZM2 11L12 15L22 11M2 16L12 21L22 16",
    "Custom Field": "M2 18Q7 22 9 12T16 3M4 9H14M14 13L21 21M21 13L14 21",
    "TPMS": "M2 6C10 -5 14 17 22 6M2 12C10 1 14 23 22 12M2 18C10 7 14 29 22 18",
    "Normal": "M3 7L12 2L21 7V17L12 22L3 17Z M3 7L12 12L21 7M12 12V22M3 7L21 17M21 7L3 17",
    "Twist": "M5 3C5 11 19 13 19 21M19 3C19 11 5 13 5 21M5 3Q12 7 19 3M5 21Q12 17 19 21M3 9Q1 16 12 15L9 18M12 15L9 12",
    "Gradient": "M3 3H21V21H3ZM3 10H21M3 15H21M3 18H21M9 3V21M15 3V21",
    "Hybrid": "M2 4H22V20H2ZM12 4V20M2 4L12 20M2 20L12 4M17 4V20M12 12H22",
    "Anisotropic": "M4 3V20H22M4 20L16 8M12 8H16V12M1 6L4 3L7 6M19 17L22 20L19 23",
    "Graded": "M2 3H22V21H2ZM13 3V21M19 3V21M2 13H22M2 18H22",
    "Shift": "M3 13H15V21H3ZM9 3H21V11H9ZM2 7H7L5 5M7 7L5 9",
    "Hierarchic": "M2 2H22V22H2ZM6 6H18V18H6ZM10 10H14V14H10ZM2 2L10 10M22 22L14 14M22 2L14 10M2 22L10 14",
    "Wall Layers": "M2 7L12 2L22 7L12 12ZM2 12L12 17L22 12M2 17L12 22L22 17",
    "Gyroid-Diamond Morphing": "M2 3C20 4 4 20 22 21M2 21C20 20 4 4 22 3M4 8L9 12L4 16M20 8L15 12L20 16",
    "Architecture Regions": "M2 3H22V21H2ZM2 12H22M8 3V12M16 12V21",
    "Advanced": "M2 10V3H10V10ZM14 10V3H22V10ZM2 14H10V21H2ZM14 17H22M18 13V21",
    "Sandwich": "M2 3H22V6H2ZM2 18H22V21H2ZM3 6L9 18L15 6L21 18",
    "Boundary": "M2 2H22V22H2ZM6 6H18V18H6ZM2 2L6 6M18 18L22 22",
}


def icon_for(key):
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">'
           f'<path d="{PATHS[key]}" stroke="#215E9C" fill="none" stroke-width="1.6" '
           'stroke-linejoin="round" stroke-linecap="round"/></svg>')
    pixmap = QPixmap(96, 96)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    QSvgRenderer(svg.encode()).render(painter)
    painter.end()
    return QIcon(pixmap)


class TrussRibbon(QToolBar):
    def __init__(self, panel):
        super().__init__()
        self.setAccessibleName(panel.main_tab[1])
        self.setMovable(False)
        self.setIconSize(QSize(20, 20))
        self.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.setObjectName("TrussTools")
        self.setStyleSheet("""
            #TrussTools {background:white; border:1px solid #CBD5E1; border-radius:4px; spacing:2px;}
            #TrussTools QToolButton {padding:3px 5px; border:1px solid transparent;}
            #TrussTools QToolButton:hover {background:#EFF6FF; border-color:#A6C7ED;}
        """)
        self.commands = {}
        self.icons = {}
        # Place the selected base generator before its modifiers.
        for key in dict.fromkeys((*panel.modes, *PATHS)) if panel.main_tab[0] == "porous" else PATHS:
            if key not in panel.commands and key not in ("Twist", "Sandwich", "Boundary"):
                continue

            label = panel.label(key)
            self.icons[key] = icon_for("TPMS" if key == "Normal" and panel.main_tab[0] == "tpms" else key)
            action = self.addAction(self.icons[key], label)
            action.triggered.connect(lambda checked=False, k=key: panel.add(k))
            self.commands[key] = action
        self.hide()

    def install_menu(self, panel):
        bar = panel.app.main_tab_bar
        index = next((i for i in range(bar.count()) if bar.tabData(i) == panel.main_tab[0]), -1)
        if index < 0:
            return
        self.arrow = button = QToolButton(bar)
        button.setFixedSize(12, 25)
        button.setAccessibleName(panel.main_tab[1])
        button.setToolTip(panel.main_tab[1])
        button.setArrowType(Qt.DownArrow)
        button.setPopupMode(QToolButton.InstantPopup)
        button.setStyleSheet("QToolButton {background:transparent; border:none; padding:0;}"
                             "QToolButton::menu-indicator {image:none;}"
                             "QToolButton:hover {background:#B9D8F4;}")
        bar.setTabButton(index, QTabBar.RightSide, button)
        self.menu = QMenu(button)
        button.setMenu(self.menu)
        for mode in panel.modes:
            action = self.menu.addAction(self.icons[mode], panel.label(mode))
            action.setData(mode)
            action.triggered.connect(lambda checked=False, m=mode: panel.choose_base(m))
        def popup(i):
            if i == index:
                self.menu.popup(bar.mapToGlobal(bar.tabRect(index).bottomLeft()))
        bar.tabBarClicked.connect(popup)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        compact = event.size().width() < 1320
        for key, action in self.commands.items():
            button = self.widgetForAction(action)
            if button is not None:
                icon_only = compact and key not in ("Normal", "Twist", "Gradient", "Hybrid", "Advanced")
                button.setToolButtonStyle(Qt.ToolButtonIconOnly if icon_only else Qt.ToolButtonTextBesideIcon)
