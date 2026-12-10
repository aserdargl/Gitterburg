#include "caption.h"
#include "ui_text.h"

#include <QAbstractButton>
#include <QApplication>
#include <QHBoxLayout>
#include <QMouseEvent>
#include <QPainter>
#include <QPainterPath>
#include <QScreen>
#include <QSettings>
#include <QSignalBlocker>
#include <QStyleOptionFocusRect>
#include <QWindow>
#include <cmath>

#ifdef Q_OS_WIN
#include <windows.h>
#include <commctrl.h>
#include <windowsx.h>
#endif

namespace {
enum class Action { Pin, Minimize, Maximize, Close };
constexpr int ButtonWidth = 25;

class CaptionButton final : public QAbstractButton {
public:
    CaptionButton(Action action, QWidget &owner, QWidget *parent)
        : QAbstractButton(parent), action_(action), owner_(owner)
    {
        setFixedSize(ButtonWidth, ButtonWidth);
        setFocusPolicy(Qt::StrongFocus);
        setAttribute(Qt::WA_Hover);
    }

    void paintEvent(QPaintEvent *) override
    {
        QPainter painter(this);
        const bool hot = underMouse();
        const bool active = hot || isChecked();
        if (hot && isDown())
            painter.fillRect(rect(), QColor(0, 0, 0, 16));
        const QColor color = hot && isDown() ? QColor("#C42B1C")
            : active ? QColor("#E81123")
            : owner_.isActiveWindow() ? QColor("#1A1A1A") : QColor("#777777");
        painter.setPen(QPen(color, active ? 2 : 1, Qt::SolidLine, Qt::FlatCap));
        painter.save();
        painter.translate(width() / 2.0, height() / 2.0);
        switch (action_) {
        case Action::Minimize:
            painter.drawLine(-4, 0, 5, 0);
            break;
        case Action::Maximize:
            if (owner_.isMaximized()) {
                painter.drawPolyline(QPolygonF{{-2, -4}, {-2, -5}, {5, -5}, {5, 2}});
                painter.drawRect(-4, -3, 7, 7);
            } else {
                painter.drawRect(-4, -5, 9, 9);
            }
            break;
        case Action::Close:
            painter.setRenderHint(QPainter::Antialiasing);
            painter.drawLine(QPointF(-4.5, -4.5), QPointF(4.5, 4.5));
            painter.drawLine(QPointF(-4.5, 4.5), QPointF(4.5, -4.5));
            break;
        case Action::Pin: {
            painter.setRenderHint(QPainter::Antialiasing);
            if (!isChecked())
                painter.rotate(-35);
            painter.translate(-6, -6);
            QPainterPath pin(QPointF(3.5, 1.5));
            for (auto point : QPolygonF{{8.5, 1.5}, {7.5, 2.5}, {7.5, 5}, {9, 7.5},
                                       {3, 7.5}, {4.5, 5}, {4.5, 2.5}})
                pin.lineTo(point);
            pin.closeSubpath();
            painter.drawPath(pin);
            painter.drawLine(QPointF(6, 7.5), QPointF(6, 11.5));
            break;
        }
        }
        painter.restore();
        if (hasFocus() && owner_.testAttribute(Qt::WA_KeyboardFocusChange)) {
            QStyleOptionFocusRect option;
            option.initFrom(this);
            option.rect = rect().adjusted(2, 2, -2, -2);
            style()->drawPrimitive(QStyle::PE_FrameFocusRect, &option, &painter, this);
        }
    }

private:
    Action action_;
    QWidget &owner_;
};

void accessible(QAbstractButton &button, const QString &label)
{
    button.setAccessibleName(label);
    button.setToolTip(label);
}

#ifdef Q_OS_WIN
constexpr DWORD FrameEdges = WS_EX_DLGMODALFRAME | WS_EX_CLIENTEDGE | WS_EX_STATICEDGE | WS_EX_WINDOWEDGE;

DWORD integratedStyle(int index, DWORD style)
{
    if (index == GWL_STYLE)
        return (style & ~WS_CAPTION) | WS_THICKFRAME;
    if (index == GWL_EXSTYLE)
        return style & ~FrameEdges;
    return style;
}

LRESULT CALLBACK integratedFrame(HWND handle, UINT message, WPARAM wParam, LPARAM lParam,
                                  UINT_PTR id, DWORD_PTR)
{
    switch (message) {
    case WM_NCPAINT:
        return 0;
    case WM_NCACTIVATE:
        lParam = -1;
        break;
    case WM_STYLECHANGING:
        if (auto *style = reinterpret_cast<STYLESTRUCT *>(lParam))
            style->styleNew = integratedStyle(static_cast<int>(wParam), style->styleNew);
        break;
    case WM_NCDESTROY:
        RemoveWindowSubclass(handle, integratedFrame, id);
        break;
    }
    return DefSubclassProc(handle, message, wParam, lParam);
}

int sizingHit(int dx, int dy)
{
    constexpr int hits[3][3]{
        {HTTOPLEFT, HTTOP, HTTOPRIGHT},
        {HTLEFT, HTCLIENT, HTRIGHT},
        {HTBOTTOMLEFT, HTBOTTOM, HTBOTTOMRIGHT}
    };
    return hits[dy + 1][dx + 1];
}
#endif
}

Caption::Caption(QWidget &owner, QLayout &layout) : QWidget(&owner), owner_(owner)
{
    setObjectName("WindowCaption");
    setFixedHeight(Height);
    owner_.setWindowFlags(owner_.windowFlags() | Qt::WindowSystemMenuHint |
        Qt::WindowMinMaxButtonsHint | Qt::WindowCloseButtonHint | Qt::WindowTitleHint);
#ifdef Q_OS_WIN
    native_ = QApplication::platformName() == "windows";
#endif
    owner_.setWindowFlag(Qt::FramelessWindowHint, !native_);
    auto *buttons = new QHBoxLayout(this);
    buttons->setContentsMargins(0, 0, 0, 0);
    buttons->setSpacing(0);
    buttons->addStretch();
    pin_ = new CaptionButton(Action::Pin, owner_, this);
    pin_->setCheckable(true);
    pin_->setObjectName("WindowPinButton");
    minimize_ = new CaptionButton(Action::Minimize, owner_, this);
    minimize_->setObjectName("WindowCaptionMinimize");
    maximize_ = new CaptionButton(Action::Maximize, owner_, this);
    maximize_->setObjectName("WindowCaptionMaximize");
    close_ = new CaptionButton(Action::Close, owner_, this);
    close_->setObjectName("WindowCaptionClose");
    for (auto *button : {pin_, minimize_, maximize_, close_})
        buttons->addWidget(button);
    connect(pin_, &QAbstractButton::toggled, this, &Caption::applyPin);
    connect(minimize_, &QAbstractButton::clicked, &owner_, &QWidget::showMinimized);
    connect(maximize_, &QAbstractButton::clicked, this, &Caption::toggleMaximized);
    connect(close_, &QAbstractButton::clicked, &owner_, &QWidget::close);
    setTurkish(true);
    layout.setMenuBar(this);
    if (native_) {
        owner_.installEventFilter(this);
        qApp->installNativeEventFilter(this);
        owner_.winId();
        installNativeFrame();
    } else {
        qApp->installEventFilter(this);
    }
}

Caption::~Caption()
{
    if (qApp) {
        if (native_)
            qApp->removeNativeEventFilter(this);
        else
            qApp->removeEventFilter(this);
    }
}

void Caption::installNativeFrame()
{
#ifdef Q_OS_WIN
    const auto id = owner_.internalWinId();
    if (!native_ || !id || id == installed_)
        return;
    installed_ = id;
    const auto handle = reinterpret_cast<HWND>(id);
    SetWindowSubclass(handle, integratedFrame, 1, 0);
    for (const int index : {GWL_STYLE, GWL_EXSTYLE}) {
        const auto style = GetWindowLongW(handle, index);
        SetWindowLongW(handle, index, static_cast<LONG>(integratedStyle(index, style)));
    }
    SetWindowPos(handle, nullptr, 0, 0, 0, 0,
                 SWP_FRAMECHANGED | SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_NOZORDER);
    if (pin_->isChecked())
        applyPin(true);
#endif
}

QRect Caption::iconRect() const
{
    return QRect(8, (Height - 16) / 2, 16, 16);
}

void Caption::paintEvent(QPaintEvent *)
{
    QPainter painter(this);
    painter.fillRect(rect(), owner_.palette().window());
    painter.fillRect(0, Height - 1, width(), 1, QColor("#D5DBE2"));
    owner_.windowIcon().paint(&painter, iconRect());
    painter.setPen(QColor(owner_.isActiveWindow() ? "#1A1A1A" : "#555555"));
    painter.setFont(QFont("Segoe UI", 9));
    const QRect bounds(29, 0, qMax(0, width() - 4 * ButtonWidth - 34), Height - 1);
    painter.drawText(bounds, Qt::AlignVCenter | Qt::AlignLeft,
                     painter.fontMetrics().elidedText(owner_.windowTitle(), Qt::ElideRight, bounds.width()));
}

void Caption::setTurkish(bool turkish)
{
    turkish_ = turkish;
    accessible(*minimize_, UiText{"Simge durumuna küçült", "Minimize"}.in(turkish_));
    accessible(*close_, UiText{"Kapat", "Close"}.in(turkish_));
    refreshButtons();
}

void Caption::refreshButtons()
{
    accessible(*pin_, (pin_->isChecked() ? UiText{"Sabitlemeyi kaldır", "Unpin from top"}
                                         : UiText{"Her zaman üstte tut", "Always on top"}).in(turkish_));
    accessible(*maximize_, (owner_.isMaximized() ? UiText{"Geri yükle", "Restore"}
                                                 : UiText{"Ekranı kapla", "Maximize"}).in(turkish_));
    for (auto *child : {pin_, maximize_})
        child->update();
    update();
}

void Caption::applyPin(bool pinned)
{
#ifdef Q_OS_WIN
    if (native_) {
        if (!SetWindowPos(reinterpret_cast<HWND>(owner_.winId()), pinned ? HWND_TOPMOST : HWND_NOTOPMOST,
                          0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE)) {
            const QSignalBlocker blocked(pin_);
            pin_->setChecked(!pinned);
        }
        refreshButtons();
        return;
    }
#endif
    const auto state = owner_.windowState();
    const bool visible = owner_.isVisible();
    owner_.setWindowFlag(Qt::WindowStaysOnTopHint, pinned);
    owner_.setWindowState(state);
    if (visible)
        owner_.show();
    refreshButtons();
}

void Caption::toggleMaximized()
{
    if (owner_.isMaximized())
        owner_.showNormal();
    else
        owner_.showMaximized();
}

bool Caption::eventFilter(QObject *object, QEvent *event)
{
    if (object == &owner_) {
        switch (event->type()) {
        case QEvent::WinIdChange:
            installNativeFrame();
            break;
        case QEvent::WindowStateChange:
            if (!owner_.isMinimized())
                normalMaximized_ = owner_.isMaximized();
            [[fallthrough]];
        case QEvent::WindowTitleChange:
        case QEvent::WindowIconChange:
        case QEvent::WindowActivate:
        case QEvent::WindowDeactivate:
            refreshButtons();
            break;
        default:
            break;
        }
    }
    if (!native_ && event->type() == QEvent::MouseButtonPress &&
        !owner_.isMaximized() && !owner_.isMinimized() && owner_.windowHandle()) {
        auto *widget = qobject_cast<QWidget *>(object);
        auto *mouse = static_cast<QMouseEvent *>(event);
        if (widget && widget->window() == &owner_ && !qobject_cast<QAbstractButton *>(widget) &&
            mouse->button() == Qt::LeftButton) {
            const auto point = owner_.mapFromGlobal(mouse->globalPosition().toPoint());
            if (owner_.rect().contains(point)) {
                constexpr int grip = 4;
                Qt::Edges edges;
                if (point.x() < grip)
                    edges |= Qt::LeftEdge;
                else if (point.x() >= owner_.width() - grip)
                    edges |= Qt::RightEdge;
                if (point.y() < grip)
                    edges |= Qt::TopEdge;
                else if (point.y() >= owner_.height() - grip)
                    edges |= Qt::BottomEdge;
                if (edges && owner_.windowHandle()->startSystemResize(edges))
                    return true;
            }
        }
    }
    return QWidget::eventFilter(object, event);
}

void Caption::mousePressEvent(QMouseEvent *event)
{
    if (!native_ && event->button() == Qt::LeftButton && owner_.windowHandle())
        owner_.windowHandle()->startSystemMove();
}

void Caption::mouseDoubleClickEvent(QMouseEvent *event)
{
    if (event->button() == Qt::LeftButton)
        toggleMaximized();
}

bool Caption::nativeEventFilter(const QByteArray &type, void *message, qintptr *result)
{
#ifdef Q_OS_WIN
    if (!native_ || type != "windows_generic_MSG")
        return false;
    auto &msg = *static_cast<MSG *>(message);
    if (reinterpret_cast<WId>(msg.hwnd) != installed_)
        return false;
    if (msg.message == WM_NCCALCSIZE && msg.lParam) {
        if (IsIconic(msg.hwnd))
            return false;
        if (IsZoomed(msg.hwnd)) {
            auto &rect = *reinterpret_cast<RECT *>(msg.lParam);
            MONITORINFO display{sizeof(display)};
            if (GetMonitorInfoW(MonitorFromRect(&rect, MONITOR_DEFAULTTONEAREST), &display)) {
                RECT inside{};
                if (IntersectRect(&inside, &rect, &display.rcWork))
                    rect = inside;
            }
        }
        *result = 0;
        return true;
    }
    if (msg.message == WM_GETMINMAXINFO && msg.lParam) {
        MONITORINFO display{sizeof(display)};
        if (!GetMonitorInfoW(MonitorFromWindow(msg.hwnd, MONITOR_DEFAULTTONEAREST), &display))
            return false;
        const auto work = display.rcWork;
        const auto screen = display.rcMonitor;
        auto &bounds = *reinterpret_cast<MINMAXINFO *>(msg.lParam);
        bounds.ptMaxPosition = {work.left - screen.left, work.top - screen.top};
        bounds.ptMaxSize = {work.right - work.left, work.bottom - work.top};
        const auto scale = owner_.devicePixelRatioF();
        bounds.ptMinTrackSize = {qRound(owner_.minimumWidth() * scale), qRound(owner_.minimumHeight() * scale)};
        *result = 0;
        return true;
    }
    if (msg.message == WM_NCHITTEST && isVisible() && !IsIconic(msg.hwnd)) {
        const POINT screen{GET_X_LPARAM(msg.lParam), GET_Y_LPARAM(msg.lParam)};
        POINT client = screen;
        ScreenToClient(msg.hwnd, &client);
        const auto scale = owner_.devicePixelRatioF();
        const auto point = mapFrom(&owner_, QPoint(qFloor(client.x / scale), qFloor(client.y / scale)));
        const bool onTitle = rect().contains(point);
        const bool overControl = onTitle && childAt(point);
        if (!overControl && !IsZoomed(msg.hwnd)) {
            RECT bounds{};
            GetWindowRect(msg.hwnd, &bounds);
            const int grip = qMax(1, qRound(4 * scale));
            const int dx = int(screen.x >= bounds.right - grip) - int(screen.x < bounds.left + grip);
            const int dy = int(screen.y >= bounds.bottom - grip) - int(screen.y < bounds.top + grip);
            if (dx != 0 || dy != 0) {
                *result = sizingHit(dx, dy);
                return true;
            }
        }
        *result = !onTitle || overControl ? HTCLIENT : iconRect().contains(point) ? HTSYSMENU : HTCAPTION;
        return true;
    }
    if (msg.message == WM_NCRBUTTONUP && (msg.wParam == HTCAPTION || msg.wParam == HTSYSMENU)) {
        const auto menu = GetSystemMenu(msg.hwnd, FALSE);
        const auto command = TrackPopupMenu(menu, TPM_RETURNCMD | TPM_RIGHTBUTTON,
                                            GET_X_LPARAM(msg.lParam), GET_Y_LPARAM(msg.lParam), 0,
                                            msg.hwnd, nullptr);
        if (command)
            PostMessageW(msg.hwnd, WM_SYSCOMMAND, command, 0);
        *result = 0;
        return true;
    }
#else
    Q_UNUSED(type);
    Q_UNUSED(message);
    Q_UNUSED(result);
#endif
    return false;
}

void Caption::restore(QSettings &settings, const QString &key)
{
    const auto geometry = settings.value(key + "/geometry").toByteArray();
    if (geometry.isEmpty() || !owner_.restoreGeometry(geometry)) {
        const auto normal = settings.value(key + "/normalBounds").toRect();
        auto *screen = QGuiApplication::screenAt(normal.center());
        if (!screen)
            screen = QGuiApplication::primaryScreen();
        if (screen && normal.isValid()) {
            const auto work = screen->availableGeometry();
            const auto size = normal.size().expandedTo(owner_.minimumSize()).boundedTo(work.size());
            const auto x = qBound(work.left(), normal.left(), work.right() - size.width() + 1);
            const auto y = qBound(work.top(), normal.top(), work.bottom() - size.height() + 1);
            owner_.setGeometry(QRect(QPoint(x, y), size));
        }
    }
    normalMaximized_ = settings.value(key + "/maximized", owner_.isMaximized()).toBool();
    owner_.setWindowState(normalMaximized_ ? Qt::WindowMaximized : Qt::WindowNoState);
    pin_->setChecked(settings.value(key + "/pinned", pin_->isChecked()).toBool());
}

void Caption::save(QSettings &settings, const QString &key) const
{
    settings.setValue(key + "/geometry", owner_.saveGeometry());
    const auto normal = owner_.normalGeometry();
    if (normal.isValid())
        settings.setValue(key + "/normalBounds", normal);
    settings.setValue(key + "/maximized", owner_.isMinimized() ? normalMaximized_ : owner_.isMaximized());
    settings.setValue(key + "/pinned", pin_->isChecked());
}
