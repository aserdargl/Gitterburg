#pragma once

#include <QtCore/QString>
#include <QtWidgets/QWidget>

namespace gitterburg {

/// Open an application-owned full-width Qt save file dialog without a left sidebar or splitter gutter.
QString pickExportFilePath(
    QWidget *parent,
    const QString &title,
    const QString &defaultPath,
    const QString &nameFilter,
    bool turkish);

} // namespace gitterburg
