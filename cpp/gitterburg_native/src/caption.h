#pragma once

#include <QAbstractNativeEventFilter>
#include <QWidget>

class QAbstractButton;
class QLayout;
class QSettings;

// C++ port of Gitterburg's integrated caption for regular Qt windows.
class Caption final : public QWidget, public QAbstractNativeEventFilter {
public:
    Caption(QWidget &owner, QLayout &layout);
    ~Caption() override;
    void setTurkish(bool turkish);
    void restore(QSettings &settings, const QString &key);
    void save(QSettings &settings, const QString &key) const;

protected:
    bool eventFilter(QObject *object, QEvent *event) override;
    bool nativeEventFilter(const QByteArray &type, void *message, qintptr *result) override;
    void paintEvent(QPaintEvent *event) override;
    void mousePressEvent(QMouseEvent *event) override;
    void mouseDoubleClickEvent(QMouseEvent *event) override;

private:
    QWidget &owner_;
    QAbstractButton *pin_;
    QAbstractButton *maximize_;
    QAbstractButton *minimize_;
    QAbstractButton *close_;
    bool turkish_ = true;
    bool normalMaximized_ = false;
    bool native_ = false;
    WId installed_ = 0;
    static constexpr int Height = 25;
    QRect iconRect() const;
    void applyPin(bool pinned);
    void toggleMaximized();
    void installNativeFrame();
    void refreshButtons();
};
