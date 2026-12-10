#pragma once

#include "rust_bridge.h"

#include <QtGui/QColor>
#include <QtGui/QImage>
#include <QtGui/QMatrix4x4>
#include <QtGui/QVector3D>
#include <QtWidgets/QWidget>

#include <array>
#include <vector>

namespace gitterburg {

class ViewportWidget final : public QWidget {
public:
    enum class ViewPreset {
        Isometric,
        Front,
        Top,
        Right,
    };

    explicit ViewportWidget(QWidget *parent = nullptr);

    void setMesh(const MeshView &mesh, const QString &titleLabel);
    void clearMesh();
    bool hasMesh() const noexcept { return !faces_.empty(); }

    void setMaterialColor(const QColor &color);
    QColor materialColor() const noexcept { return materialColor_; }

    void setShowMeshEdges(bool enabled);
    bool showMeshEdges() const noexcept { return showMeshEdges_; }

    void setOpacity(float opacity);
    float opacity() const noexcept { return opacity_; }

    void setSectionEnabled(bool enabled);
    bool sectionEnabled() const noexcept { return sectionEnabled_; }

    void setSectionAxis(int axis);
    int sectionAxis() const noexcept { return sectionAxis_; }

    void setSectionRatio(float ratio);
    float sectionRatio() const noexcept { return sectionRatio_; }

    void applyViewPreset(ViewPreset preset);
    void fitToView();
    void setEmptyHint(const QString &hint);

protected:
    void paintEvent(QPaintEvent *event) override;
    void resizeEvent(QResizeEvent *event) override;
    void mousePressEvent(QMouseEvent *event) override;
    void mouseMoveEvent(QMouseEvent *event) override;
    void mouseReleaseEvent(QMouseEvent *event) override;
    void wheelEvent(QWheelEvent *event) override;

private:
    void renderFrameBuffer();
    void drawBoundingBox(QPainter &painter, const QMatrix4x4 &mvp, int w, int h) const;
    void drawOrientationTriad(QPainter &painter, const QMatrix4x4 &rotOnly, int w, int h) const;
    void drawOverlayHud(QPainter &painter, int w, int h) const;
    QMatrix4x4 buildRotationMatrix() const;
    QMatrix4x4 buildMvpMatrix(int w, int h) const;

    std::vector<float> vertices_;
    std::vector<float> normals_;
    std::vector<int32_t> faces_;
    GitterburgMeshStats stats_{};
    QString titleLabel_;
    QString emptyHint_;

    QVector3D center_{10.0f, 10.0f, 10.0f};
    float radius_ = 18.0f;
    float yawDeg_ = -38.0f;
    float pitchDeg_ = 26.0f;
    float zoom_ = 1.0f;
    QPointF panOffset_{0.0, 0.0};

    QColor materialColor_;
    bool showMeshEdges_ = false;
    float opacity_ = 1.0f;
    bool sectionEnabled_ = false;
    int sectionAxis_ = 2;    // 0=X, 1=Y, 2=Z
    float sectionRatio_ = 0.0f; // -1.0 .. +1.0

    QPoint lastMousePos_;
    Qt::MouseButton activeButton_ = Qt::NoButton;

    QImage frameBuffer_;
    std::vector<float> depthBuffer_;
    bool dirty_ = true;
};

} // namespace gitterburg
