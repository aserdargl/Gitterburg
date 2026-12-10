#include <QtCore/QVariant>
#include <QtWidgets/QAbstractItemView>
#include <QtWidgets/QAbstractSpinBox>
#include <QtWidgets/QComboBox>
#include <QtWidgets/QFileDialog>
#include <QtWidgets/QLineEdit>

namespace {
bool hasOwnLayout(const QWidget *widget)
{
    auto *parent = widget->parentWidget();
    if (qobject_cast<const QLineEdit *>(widget) &&
        (qobject_cast<QAbstractSpinBox *>(parent) || qobject_cast<QComboBox *>(parent))) {
        return true;
    }
    for (; parent != nullptr; parent = parent->parentWidget()) {
        if (qobject_cast<QAbstractItemView *>(parent) || qobject_cast<QFileDialog *>(parent)) {
            return true;
        }
        if (parent->isWindow()) {
            break;
        }
    }
    return false;
}
}

extern "C" Q_DECL_EXPORT void gitterburg_apply_default_form_size(
    QWidget *widget, int width, int height) noexcept
{
    if (hasOwnLayout(widget)) {
        return;
    }
    if (widget->minimumHeight() == 0 && widget->maximumHeight() == QWIDGETSIZE_MAX) {
        widget->setFixedHeight(height);
    }
    if (widget->property("keepFormWidth").toBool() || widget->minimumWidth() != 0 ||
        widget->maximumWidth() != QWIDGETSIZE_MAX) {
        return;
    }
    auto *combo = qobject_cast<QComboBox *>(widget);
    if (combo == nullptr || combo->sizeHint().width() <= width) {
        widget->setFixedWidth(width);
    }
}
