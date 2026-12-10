#include <QtCore/QSignalBlocker>
#include <QtCore/QString>
#include <QtCore/QVariant>
#include <QtCore/QtGlobal>
#include <QtWidgets/QLayoutItem>
#include <QtWidgets/QMainWindow>
#include <QtWidgets/QStackedWidget>
#include <QtWidgets/QTabBar>
#include <QtWidgets/QVBoxLayout>

#include <memory>

extern "C" {

Q_DECL_EXPORT int gitterburg_widgets_abi() noexcept
{
    return 1;
}

Q_DECL_EXPORT const char *gitterburg_widgets_qt_version() noexcept
{
    return QT_VERSION_STR;
}

Q_DECL_EXPORT bool gitterburg_build_workbench(QMainWindow *window, int margin, int spacing) noexcept
{
    try {
        auto central = std::make_unique<QWidget>();
        auto *layout = new QVBoxLayout(central.get());
        layout->setContentsMargins(margin, margin, margin, margin);
        layout->setSpacing(spacing);
        window->setCentralWidget(central.release());
        return true;
    } catch (...) {
        return false;
    }
}

Q_DECL_EXPORT QStackedWidget *gitterburg_create_mode_stack(QWidget *parent, int pageCount) noexcept
{
    try {
        auto stack = std::make_unique<QStackedWidget>(parent);
        if (pageCount > 0) {
            stack->setSizePolicy(QSizePolicy::Ignored, QSizePolicy::Expanding);
        }
        for (int index = 0; index < pageCount; ++index) {
            auto page = std::make_unique<QWidget>();
            stack->addWidget(page.get());
            page.release();
        }
        return stack.release();
    } catch (...) {
        return nullptr;
    }
}

Q_DECL_EXPORT bool gitterburg_install_mode_page(
    QStackedWidget *stack, QWidget *page, int index, bool select) noexcept
{
    QWidget *placeholder = stack->widget(index);
    if (placeholder == nullptr || placeholder == page) {
        return false;
    }
    std::unique_ptr<QLayoutItem> replaced(stack->layout()->replaceWidget(placeholder, page));
    if (!replaced) {
        return false;
    }
    placeholder->hide();
    placeholder->deleteLater();
    if (select) {
        stack->setCurrentIndex(index);
    }
    page->setGeometry(stack->contentsRect());
    page->updateGeometry();
    stack->updateGeometry();
    return true;
}

Q_DECL_EXPORT void gitterburg_set_tabs(
    QTabBar *bar, const wchar_t *const *ids, const wchar_t *const *titles,
    int count, const wchar_t *selected) noexcept
{
    const QSignalBlocker blocker(bar);
    bool same = bar->count() == count;
    for (int index = 0; same && index < count; ++index) {
        same = bar->tabData(index).toString() == QString::fromWCharArray(ids[index])
            && bar->tabText(index) == QString::fromWCharArray(titles[index]);
    }
    if (!same) {
        // Rebuilding from the end avoids moving all surviving tabs on each removal.
        while (bar->count() != 0) {
            bar->removeTab(bar->count() - 1);
        }
        for (int index = 0; index < count; ++index) {
            const int tab = bar->addTab(QString::fromWCharArray(titles[index]));
            bar->setTabData(tab, QString::fromWCharArray(ids[index]));
        }
    }
    if (selected != nullptr) {
        const QString selection = QString::fromWCharArray(selected);
        for (int index = 0; index < bar->count(); ++index) {
            if (bar->tabData(index).toString() == selection) {
                bar->setCurrentIndex(index);
                return;
            }
        }
        bar->setCurrentIndex(-1);
    }
}

}
