#include "file_picker.h"
#include "caption.h"

#include <QtCore/QDir>
#include <QtCore/QFileInfo>
#include <QtCore/QSettings>
#include <QtCore/QVariant>
#include <QtGui/QMouseEvent>
#include <QtWidgets/QApplication>
#include <QtWidgets/QDialogButtonBox>
#include <QtWidgets/QFileDialog>
#include <QtWidgets/QPushButton>
#include <QtWidgets/QSplitter>

namespace gitterburg {

namespace {
class ExportPicker final : public QFileDialog {
public:
    explicit ExportPicker(QWidget *parent) : QFileDialog(parent)
    {
        setOption(QFileDialog::DontUseNativeDialog);
        qApp->installEventFilter(this);
    }

protected:
    bool eventFilter(QObject *watched, QEvent *event) override
    {
        const auto kind = event->type();
        const auto *widget = qobject_cast<QWidget *>(watched);
        if ((kind == QEvent::MouseButtonPress || kind == QEvent::MouseButtonRelease ||
             kind == QEvent::MouseButtonDblClick) && widget && widget->window() == this) {
            const auto button = static_cast<QMouseEvent *>(event)->button();
            if (button == Qt::BackButton || button == Qt::ForwardButton) {
                const auto name = button == Qt::BackButton ? "backButton" : "forwardButton";
                if (auto *action = findChild<QAbstractButton *>(name);
                    action && action->isEnabled() && kind == QEvent::MouseButtonRelease)
                    action->click();
                event->accept();
                return true;
            }
        }
        return QFileDialog::eventFilter(watched, event);
    }
};

void configureFullWidthPicker(QFileDialog *dialog)
{
    dialog->setOption(QFileDialog::DontUseNativeDialog, true);
    if (auto *sidebar = dialog->findChild<QWidget *>(QStringLiteral("sidebar"))) {
        sidebar->hide();
        if (auto *splitter = qobject_cast<QSplitter *>(sidebar->parentWidget())) {
            splitter->setHandleWidth(0);
            splitter->setSizes({0, 1});
        }
    }
    if (auto *buttons = dialog->findChild<QDialogButtonBox *>()) {
        for (auto *button : buttons->buttons()) {
            if (buttons->buttonRole(button) == QDialogButtonBox::AcceptRole) {
                button->setProperty("role", QStringLiteral("primary"));
            }
        }
    }
    dialog->setStyleSheet(QStringLiteral(R"(
        QFileDialog { background: #F1F5F9; }
        QFileDialog QLabel { color: #334155; }
        QFileDialog #lookInCombo, QFileDialog #fileTypeCombo, QFileDialog #fileNameEdit {
            background: #FFFFFF; color: #0F172A; border: 1px solid #CBD5E1;
            border-radius: 4px; min-height: 23px; padding: 0 6px;
        }
        QFileDialog #lookInCombo:focus, QFileDialog #fileTypeCombo:focus,
        QFileDialog #fileNameEdit:focus { border-color: #3978BE; }
        QFileDialog #stackedWidget QAbstractItemView {
            background: #FFFFFF; border: 1px solid #CBD5E1; border-radius: 4px;
            selection-background-color: #D6E8FA; selection-color: #172B4D;
        }
        QFileDialog #stackedWidget QAbstractItemView::item { min-height: 23px; }
        QFileDialog #stackedWidget QHeaderView::section {
            background: #E8EFF7; color: #334155; padding: 3px 6px; border: 0;
            border-right: 1px solid #CBD5E1; border-bottom: 1px solid #CBD5E1;
        }
        QFileDialog QToolButton {
            background: #FFFFFF; border: 1px solid #CBD5E1; border-radius: 4px;
            min-width: 23px; min-height: 23px; padding: 0;
        }
        QFileDialog QToolButton:hover, QFileDialog QToolButton:focus { border-color: #3978BE; }
        QFileDialog QToolButton:pressed, QFileDialog QToolButton:checked { background: #D6E8FA; }
        QFileDialog QToolButton:disabled { background: #E9EDF2; }
        QFileDialog QDialogButtonBox QPushButton { min-width: 75px; }
    )"));
}
} // namespace

QString pickExportFilePath(
    QWidget *parent,
    const QString &title,
    const QString &defaultPath,
    const QString &nameFilter,
    bool turkish)
{
    QSettings settings(QStringLiteral("Gitterburg"), QStringLiteral("GitterburgNative"));
    constexpr auto key = "exportPicker";
    const auto visitedKey = QStringLiteral("exportPicker/directory");
    const auto directory = settings.value(visitedKey).toString();
    const QFileInfo suggested(defaultPath);
    ExportPicker dialog(parent);
    dialog.setWindowTitle(title);
    if (parent)
        dialog.setWindowIcon(parent->windowIcon());
    dialog.setAcceptMode(QFileDialog::AcceptSave);
    dialog.setFileMode(QFileDialog::AnyFile);
    dialog.setNameFilter(nameFilter);
    dialog.setDirectory(QFileInfo(directory).isDir() ? directory : suggested.absolutePath());
    dialog.selectFile(suggested.fileName());
    dialog.setMinimumSize(760, 480);
    configureFullWidthPicker(&dialog);
    auto *caption = new Caption(dialog, *dialog.layout());
    caption->setTurkish(turkish);
    caption->restore(settings, key);
    const auto result = dialog.exec();
    caption->save(settings, key);
    if (dialog.directory().exists())
        settings.setValue(visitedKey, dialog.directory().absolutePath());
    settings.sync();
    if (result != QDialog::Accepted) {
        return {};
    }
    const QStringList files = dialog.selectedFiles();
    return files.isEmpty() ? QString{} : files.front();
}

} // namespace gitterburg
