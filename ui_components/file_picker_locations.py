"""Common folders for the compact Qt file picker."""

from PySide6.QtCore import QDir, QLocale, QStandardPaths, Qt, QUrl
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QMenu, QToolButton, QWidget

from ui_components.native_workbench import add_native_file_picker_locations


_LOCATION = QStandardPaths.StandardLocation
_FOLDERS = (
    (_LOCATION.DesktopLocation, "Desktop", "Masa\u00fcst\u00fc"),
    (_LOCATION.DocumentsLocation, "Documents", "Belgeler"),
    (_LOCATION.DownloadLocation, "Downloads", "\u0130ndirilenler"),
    (_LOCATION.PicturesLocation, "Pictures", "Resimler"),
    (_LOCATION.MusicLocation, "Music", "M\u00fczik"),
    (_LOCATION.MoviesLocation, "Videos", "Videolar"),
    (_LOCATION.HomeLocation, "Home", "Kullan\u0131c\u0131 klas\u00f6r\u00fc"),
)


def _uses_turkish(dialog):
    owner = dialog.parentWidget()
    while owner is not None:
        language = getattr(owner, "current_language", None)
        if language in {"EN", "TR"}:
            return language == "TR"
        owner = owner.parentWidget()
    return QLocale().language() == QLocale.Language.Turkish


def add_file_picker_locations(dialog):
    turkish = _uses_turkish(dialog)
    title = "Konumlar" if turkish else "Locations"
    locations = [("Bilgisayar" if turkish else "Computer", "file:")]
    for location, english, translated in _FOLDERS:
        path = QStandardPaths.writableLocation(location)
        if path and QDir(path).exists():
            locations.append((translated if turkish else english, QUrl.fromLocalFile(path).toString()))

    if add_native_file_picker_locations(dialog, title, locations):
        return

    row = dialog.findChild(QHBoxLayout, "hboxLayout")
    current_folder = dialog.findChild(QComboBox, "lookInCombo")
    if row is None or current_folder is None:
        return
    button = QToolButton(dialog)
    button.setObjectName("filePickerLocations")
    button.setText(title)
    button.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
    button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
    menu = QMenu(button)
    for label, url in locations:
        action = menu.addAction(label)
        action.triggered.connect(lambda checked=False, target=QUrl(url): dialog.setDirectoryUrl(target))
    button.setMenu(menu)
    row.insertWidget(row.indexOf(current_folder) + 1, button)
    QWidget.setTabOrder(current_folder, button)
    button.show()
