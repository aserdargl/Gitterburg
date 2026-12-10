#include <QtCore/QString>
#include <QtCore/QUrl>
#include <QtCore/QVariant>
#include <QtWidgets/QComboBox>
#include <QtWidgets/QDialogButtonBox>
#include <QtWidgets/QFileDialog>
#include <QtWidgets/QHBoxLayout>
#include <QtWidgets/QMenu>
#include <QtWidgets/QPushButton>
#include <QtWidgets/QSplitter>
#include <QtWidgets/QToolButton>

#include <memory>

namespace {
void useFullWidth(QFileDialog *dialog)
{
    auto *sidebar = dialog->findChild<QWidget *>(QStringLiteral("sidebar"));
    if (sidebar == nullptr) {
        return;
    }
    sidebar->hide();
    auto *splitter = qobject_cast<QSplitter *>(sidebar->parentWidget());
    if (splitter != nullptr) {
        splitter->setHandleWidth(0);
    }
}

void markPrimaryAction(QFileDialog *dialog)
{
    auto *buttons = dialog->findChild<QDialogButtonBox *>();
    if (buttons == nullptr) {
        return;
    }
    for (auto *button : buttons->buttons()) {
        button->setProperty("primary", buttons->buttonRole(button) == QDialogButtonBox::AcceptRole);
    }
}
}

extern "C" Q_DECL_EXPORT bool gitterburg_add_file_picker_locations(
    QFileDialog *dialog, const wchar_t *title, const wchar_t *const *labels,
    const wchar_t *const *urls, int count) noexcept
{
    try {
        auto *row = dialog->findChild<QHBoxLayout *>(QStringLiteral("hboxLayout"));
        auto *currentFolder = dialog->findChild<QComboBox *>(QStringLiteral("lookInCombo"));
        if (row == nullptr || currentFolder == nullptr) {
            return false;
        }

        auto button = std::make_unique<QToolButton>(dialog);
        button->setObjectName(QStringLiteral("filePickerLocations"));
        button->setText(QString::fromWCharArray(title));
        button->setFocusPolicy(Qt::StrongFocus);
        button->setPopupMode(QToolButton::InstantPopup);
        auto *menu = new QMenu(button.get());
        for (int index = 0; index < count; ++index) {
            auto *action = menu->addAction(QString::fromWCharArray(labels[index]));
            const QUrl url(QString::fromWCharArray(urls[index]));
            QObject::connect(action, &QAction::triggered, dialog, [dialog, url] {
                dialog->setDirectoryUrl(url);
            });
        }
        button->setMenu(menu);
        useFullWidth(dialog);
        markPrimaryAction(dialog);
        row->insertWidget(row->indexOf(currentFolder) + 1, button.get());
        QWidget::setTabOrder(currentFolder, button.get());
        button->show();
        button.release();
        return true;
    } catch (...) {
        return false;
    }
}
