#include "viewport_widget.h"
#include "theme.h"

#include <QtGui/QMouseEvent>
#include <QtGui/QPainter>
#include <QtGui/QPen>
#include <QtGui/QWheelEvent>

#include <algorithm>
#include <cmath>
#include <limits>

namespace gitterburg {

namespace {
struct ScreenVertex {
    float sx = 0.0f;
    float sy = 0.0f;
    float ndcZ = 0.0f;
    QVector3D viewNormal;
    QVector3D worldPos;
    bool clipped = false;
};

inline uint32_t packArgbPremult(int r, int g, int b, int a)
{
    r = (r * a) / 255;
    g = (g * a) / 255;
    b = (b * a) / 255;
    return (static_cast<uint32_t>(a) << 24)
        | (static_cast<uint32_t>(r) << 16)
        | (static_cast<uint32_t>(g) << 8)
        | static_cast<uint32_t>(b);
}

inline uint32_t blendOver(uint32_t dst, int sr, int sg, int sb, int sa)
{
    if (sa >= 254) {
        return 0xFF000000u
            | (static_cast<uint32_t>(sr) << 16)
            | (static_cast<uint32_t>(sg) << 8)
            | static_cast<uint32_t>(sb);
    }
    const int invA = 255 - sa;
    const int dr = (dst >> 16) & 0xFF;
    const int dg = (dst >> 8) & 0xFF;
    const int db = dst & 0xFF;
    const int outR = (sr * sa + dr * invA) / 255;
    const int outG = (sg * sa + dg * invA) / 255;
    const int outB = (sb * sa + db * invA) / 255;
    return 0xFF000000u
        | (static_cast<uint32_t>(outR) << 16)
        | (static_cast<uint32_t>(outG) << 8)
        | static_cast<uint32_t>(outB);
}

void drawDepthLine(
    uint32_t *pixels,
    const float *depth,
    int w,
    int h,
    float x0,
    float y0,
    float z0,
    float x1,
    float y1,
    float z1,
    uint32_t color)
{
    const float dx = x1 - x0;
    const float dy = y1 - y0;
    const int steps = static_cast<int>(std::ceil(std::max(std::abs(dx), std::abs(dy))));
    if (steps <= 0 || steps > 4096) {
        return;
    }
    const float inv = 1.0f / static_cast<float>(steps);
    for (int i = 0; i <= steps; ++i) {
        const float t = static_cast<float>(i) * inv;
        const int px = static_cast<int>(x0 + dx * t);
        const int py = static_cast<int>(y0 + dy * t);
        if (px < 0 || px >= w || py < 0 || py >= h) {
            continue;
        }
        const float pz = z0 + (z1 - z0) * t - 0.0018f;
        const size_t idx = static_cast<size_t>(py) * static_cast<size_t>(w) + static_cast<size_t>(px);
        if (pz <= depth[idx] + 0.0025f) {
            pixels[idx] = color;
        }
    }
}
} // namespace

ViewportWidget::ViewportWidget(QWidget *parent)
    : QWidget(parent)
    , materialColor_(theme::defaultModelColor())
    , emptyHint_(QStringLiteral("Select parameters and click Generate"))
{
    setObjectName(QStringLiteral("ViewportCanvas"));
    setMinimumSize(480, 420);
    setSizePolicy(QSizePolicy::Expanding, QSizePolicy::Expanding);
    setMouseTracking(false);
}

void ViewportWidget::setMesh(const MeshView &mesh, const QString &titleLabel)
{
    vertices_.assign(mesh.vertices().begin(), mesh.vertices().end());
    normals_.assign(mesh.normals().begin(), mesh.normals().end());
    faces_.assign(mesh.faces().begin(), mesh.faces().end());
    stats_ = mesh.stats();
    titleLabel_ = titleLabel;

    if (!vertices_.empty()) {
        const QVector3D bmin(stats_.bbox_min[0], stats_.bbox_min[1], stats_.bbox_min[2]);
        const QVector3D bmax(stats_.bbox_max[0], stats_.bbox_max[1], stats_.bbox_max[2]);
        center_ = 0.5f * (bmin + bmax);
        radius_ = std::max(0.5f * (bmax - bmin).length(), 1.0f);
    }
    dirty_ = true;
    update();
}

void ViewportWidget::clearMesh()
{
    vertices_.clear();
    normals_.clear();
    faces_.clear();
    stats_ = {};
    titleLabel_.clear();
    dirty_ = true;
    update();
}

void ViewportWidget::setMaterialColor(const QColor &color)
{
    if (materialColor_ != color) {
        materialColor_ = color;
        dirty_ = true;
        update();
    }
}

void ViewportWidget::setShowMeshEdges(bool enabled)
{
    if (showMeshEdges_ != enabled) {
        showMeshEdges_ = enabled;
        dirty_ = true;
        update();
    }
}

void ViewportWidget::setOpacity(float opacity)
{
    opacity_ = std::clamp(opacity, 0.15f, 1.0f);
    dirty_ = true;
    update();
}

void ViewportWidget::setSectionEnabled(bool enabled)
{
    if (sectionEnabled_ != enabled) {
        sectionEnabled_ = enabled;
        dirty_ = true;
        update();
    }
}

void ViewportWidget::setSectionAxis(int axis)
{
    axis = std::clamp(axis, 0, 2);
    if (sectionAxis_ != axis) {
        sectionAxis_ = axis;
        dirty_ = true;
        update();
    }
}

void ViewportWidget::setSectionRatio(float ratio)
{
    sectionRatio_ = std::clamp(ratio, -1.0f, 1.0f);
    if (sectionEnabled_) {
        dirty_ = true;
        update();
    }
}

void ViewportWidget::applyViewPreset(ViewPreset preset)
{
    switch (preset) {
    case ViewPreset::Isometric:
        yawDeg_ = -38.0f;
        pitchDeg_ = 26.0f;
        break;
    case ViewPreset::Front:
        yawDeg_ = 0.0f;
        pitchDeg_ = 0.0f;
        break;
    case ViewPreset::Top:
        yawDeg_ = 0.0f;
        pitchDeg_ = 89.0f;
        break;
    case ViewPreset::Right:
        yawDeg_ = -90.0f;
        pitchDeg_ = 0.0f;
        break;
    }
    panOffset_ = QPointF(0.0, 0.0);
    dirty_ = true;
    update();
}

void ViewportWidget::fitToView()
{
    zoom_ = 1.0f;
    panOffset_ = QPointF(0.0, 0.0);
    dirty_ = true;
    update();
}

void ViewportWidget::setEmptyHint(const QString &hint)
{
    emptyHint_ = hint;
    dirty_ = true;
    update();
}

QMatrix4x4 ViewportWidget::buildRotationMatrix() const
{
    QMatrix4x4 rot;
    rot.rotate(pitchDeg_, 1.0f, 0.0f, 0.0f);
    rot.rotate(yawDeg_, 0.0f, 0.0f, 1.0f);
    // Align Z-up engineering coordinates to screen Y-up
    QMatrix4x4 zUp;
    zUp.rotate(-90.0f, 1.0f, 0.0f, 0.0f);
    QMatrix4x4 combined;
    combined.rotate(pitchDeg_, 1.0f, 0.0f, 0.0f);
    combined.rotate(yawDeg_, 0.0f, 1.0f, 0.0f);
    return combined * zUp;
}

QMatrix4x4 ViewportWidget::buildMvpMatrix(int w, int h) const
{
    const float aspect = static_cast<float>(std::max(w, 1)) / static_cast<float>(std::max(h, 1));
    const float dist = (radius_ * 2.85f) / std::max(zoom_, 0.15f);

    QMatrix4x4 proj;
    proj.perspective(34.0f, aspect, std::max(0.05f, dist - radius_ * 2.4f), dist + radius_ * 2.8f);

    QMatrix4x4 view;
    view.translate(
        static_cast<float>(panOffset_.x()) * radius_ * 0.003f,
        -static_cast<float>(panOffset_.y()) * radius_ * 0.003f,
        -dist);
    view *= buildRotationMatrix();
    view.translate(-center_);
    return proj * view;
}

void ViewportWidget::renderFrameBuffer()
{
    const qreal dpr = devicePixelRatioF();
    const int w = std::max(1, static_cast<int>(std::round(width() * dpr)));
    const int h = std::max(1, static_cast<int>(std::round(height() * dpr)));

    if (frameBuffer_.width() != w || frameBuffer_.height() != h) {
        frameBuffer_ = QImage(w, h, QImage::Format_ARGB32_Premultiplied);
        frameBuffer_.setDevicePixelRatio(dpr);
    }
    depthBuffer_.assign(static_cast<size_t>(w) * static_cast<size_t>(h), std::numeric_limits<float>::infinity());

    // Studio vertical background gradient
    for (int y = 0; y < h; ++y) {
        const float t = static_cast<float>(y) / static_cast<float>(std::max(h - 1, 1));
        const int r = static_cast<int>(249.0f - 18.0f * t);
        const int g = static_cast<int>(251.0f - 15.0f * t);
        const int b = static_cast<int>(253.0f - 11.0f * t);
        const uint32_t bg = packArgbPremult(r, g, b, 255);
        auto *row = reinterpret_cast<uint32_t *>(frameBuffer_.scanLine(y));
        std::fill(row, row + w, bg);
    }

    if (faces_.empty() || vertices_.empty()) {
        dirty_ = false;
        return;
    }

    const QMatrix4x4 rotMat = buildRotationMatrix();
    const QMatrix4x4 mvp = buildMvpMatrix(w, h);
    const size_t vCount = vertices_.size() / 3;
    const bool hasNormals = (normals_.size() == vertices_.size());

    float sectionLimit = std::numeric_limits<float>::infinity();
    if (sectionEnabled_) {
        const float lo = stats_.bbox_min[sectionAxis_];
        const float hi = stats_.bbox_max[sectionAxis_];
        const float u = 0.5f * (sectionRatio_ + 1.0f);
        sectionLimit = lo + u * (hi - lo);
    }

    std::vector<ScreenVertex> projected(vCount);
    for (size_t i = 0; i < vCount; ++i) {
        const QVector3D wp(vertices_[i * 3], vertices_[i * 3 + 1], vertices_[i * 3 + 2]);
        ScreenVertex sv;
        sv.worldPos = wp;
        if (sectionEnabled_) {
            const float coord = (sectionAxis_ == 0) ? wp.x() : ((sectionAxis_ == 1) ? wp.y() : wp.z());
            sv.clipped = (coord > sectionLimit);
        }
        const QVector4D clip = mvp.map(QVector4D(wp, 1.0f));
        if (clip.w() <= 1.0e-4f) {
            sv.clipped = true;
            projected[i] = sv;
            continue;
        }
        const float invW = 1.0f / clip.w();
        const float ndcX = clip.x() * invW;
        const float ndcY = clip.y() * invW;
        sv.ndcZ = clip.z() * invW;
        sv.sx = (ndcX * 0.5f + 0.5f) * static_cast<float>(w - 1);
        sv.sy = (0.5f - ndcY * 0.5f) * static_cast<float>(h - 1);
        if (hasNormals) {
            const QVector3D wn(normals_[i * 3], normals_[i * 3 + 1], normals_[i * 3 + 2]);
            sv.viewNormal = rotMat.mapVector(wn).normalized();
        }
        projected[i] = sv;
    }

    auto *pixels = reinterpret_cast<uint32_t *>(frameBuffer_.bits());
    const QVector3D keyLight = QVector3D(0.42f, 0.58f, 0.70f).normalized();
    const QVector3D fillLight = QVector3D(-0.55f, -0.25f, 0.45f).normalized();
    const QVector3D viewDir(0.0f, 0.0f, 1.0f);
    const QVector3D halfVec = (keyLight + viewDir).normalized();

    const int baseR = materialColor_.red();
    const int baseG = materialColor_.green();
    const int baseB = materialColor_.blue();
    const int alpha = static_cast<int>(std::round(opacity_ * 255.0f));

    const size_t triCount = faces_.size() / 3;
    for (size_t t = 0; t < triCount; ++t) {
        const int32_t i0 = faces_[t * 3];
        const int32_t i1 = faces_[t * 3 + 1];
        const int32_t i2 = faces_[t * 3 + 2];
        if (i0 < 0 || i1 < 0 || i2 < 0) {
            continue;
        }
        const ScreenVertex &v0 = projected[static_cast<size_t>(i0)];
        const ScreenVertex &v1 = projected[static_cast<size_t>(i1)];
        const ScreenVertex &v2 = projected[static_cast<size_t>(i2)];
        if (v0.clipped || v1.clipped || v2.clipped) {
            continue;
        }

        const float area2 = (v1.sx - v0.sx) * (v2.sy - v0.sy) - (v1.sy - v0.sy) * (v2.sx - v0.sx);
        if (std::abs(area2) < 1.0e-3f) {
            continue;
        }

        const int minX = std::max(0, static_cast<int>(std::floor(std::min({v0.sx, v1.sx, v2.sx}))));
        const int maxX = std::min(w - 1, static_cast<int>(std::ceil(std::max({v0.sx, v1.sx, v2.sx}))));
        const int minY = std::max(0, static_cast<int>(std::floor(std::min({v0.sy, v1.sy, v2.sy}))));
        const int maxY = std::min(h - 1, static_cast<int>(std::ceil(std::max({v0.sy, v1.sy, v2.sy}))));
        if (minX > maxX || minY > maxY) {
            continue;
        }

        const QVector3D e1 = rotMat.mapVector(v1.worldPos - v0.worldPos);
        const QVector3D e2 = rotMat.mapVector(v2.worldPos - v0.worldPos);
        QVector3D faceNrm = QVector3D::crossProduct(e1, e2);
        if (faceNrm.lengthSquared() > 1.0e-12f) {
            faceNrm.normalize();
        } else {
            faceNrm = QVector3D(0.0f, 0.0f, 1.0f);
        }

        const bool backFace = (area2 > 0.0f);
        const float backSign = backFace ? -1.0f : 1.0f;
        const QVector3D orientedFace = faceNrm * backSign;

        // Crease-aware Gouraud shading: smooth across curved TPMS/struts, crisp across sharp boundary caps
        auto evalVertexShade = [&](const QVector3D &vn, float &outShade, float &outSpec) {
            QVector3D n = vn * backSign;
            if (n.lengthSquared() < 1.0e-6f || QVector3D::dotProduct(n, orientedFace) < 0.72f) {
                n = orientedFace;
            }
            const float diffKey = std::max(0.0f, QVector3D::dotProduct(n, keyLight));
            const float diffFill = std::max(0.0f, QVector3D::dotProduct(n, fillLight));
            outSpec = std::pow(std::max(0.0f, QVector3D::dotProduct(n, halfVec)), 28.0f);
            const float hemi = 0.5f + 0.5f * n.y();
            outShade = 0.26f + 0.14f * hemi + 0.52f * diffKey + 0.18f * diffFill;
        };

        float sh0 = 0.0f, sp0 = 0.0f;
        float sh1 = 0.0f, sp1 = 0.0f;
        float sh2 = 0.0f, sp2 = 0.0f;
        evalVertexShade(v0.viewNormal, sh0, sp0);
        evalVertexShade(v1.viewNormal, sh1, sp1);
        evalVertexShade(v2.viewNormal, sh2, sp2);

        const float backTint = backFace ? 0.78f : 1.0f;
        const float backBlueTint = backFace ? 0.86f : 1.0f;

        const float invArea = 1.0f / area2;
        for (int py = minY; py <= maxY; ++py) {
            const float fy = static_cast<float>(py) + 0.5f;
            for (int px = minX; px <= maxX; ++px) {
                const float fx = static_cast<float>(px) + 0.5f;
                const float w0 = ((v1.sx - fx) * (v2.sy - fy) - (v1.sy - fy) * (v2.sx - fx)) * invArea;
                const float w1 = ((v2.sx - fx) * (v0.sy - fy) - (v2.sy - fy) * (v0.sx - fx)) * invArea;
                const float w2 = 1.0f - w0 - w1;
                if (w0 < -1.0e-4f || w1 < -1.0e-4f || w2 < -1.0e-4f) {
                    continue;
                }
                const float z = w0 * v0.ndcZ + w1 * v1.ndcZ + w2 * v2.ndcZ;
                const size_t idx = static_cast<size_t>(py) * static_cast<size_t>(w) + static_cast<size_t>(px);
                if (z < depthBuffer_[idx]) {
                    depthBuffer_[idx] = z;
                    const float shade = w0 * sh0 + w1 * sh1 + w2 * sh2;
                    const float spec = w0 * sp0 + w1 * sp1 + w2 * sp2;
                    const int sr = std::clamp(static_cast<int>(baseR * shade * backTint + 38.0f * spec), 0, 255);
                    const int sg = std::clamp(static_cast<int>(baseG * shade * backTint + 40.0f * spec), 0, 255);
                    const int sb = std::clamp(static_cast<int>(baseB * shade * backBlueTint + 44.0f * spec), 0, 255);
                    pixels[idx] = blendOver(pixels[idx], sr, sg, sb, alpha);
                }
            }
        }
    }

    if (showMeshEdges_) {
        const uint32_t edgeColor = packArgbPremult(30, 41, 59, 195);
        const size_t edgeStride = (triCount > 180000) ? 2 : 1;
        for (size_t t = 0; t < triCount; t += edgeStride) {
            const ScreenVertex &v0 = projected[static_cast<size_t>(faces_[t * 3])];
            const ScreenVertex &v1 = projected[static_cast<size_t>(faces_[t * 3 + 1])];
            const ScreenVertex &v2 = projected[static_cast<size_t>(faces_[t * 3 + 2])];
            if (v0.clipped || v1.clipped || v2.clipped) {
                continue;
            }
            drawDepthLine(pixels, depthBuffer_.data(), w, h, v0.sx, v0.sy, v0.ndcZ, v1.sx, v1.sy, v1.ndcZ, edgeColor);
            drawDepthLine(pixels, depthBuffer_.data(), w, h, v1.sx, v1.sy, v1.ndcZ, v2.sx, v2.sy, v2.ndcZ, edgeColor);
            drawDepthLine(pixels, depthBuffer_.data(), w, h, v2.sx, v2.sy, v2.ndcZ, v0.sx, v0.sy, v0.ndcZ, edgeColor);
        }
    }

    dirty_ = false;
}

void ViewportWidget::drawBoundingBox(QPainter &painter, const QMatrix4x4 &mvp, int w, int h) const
{
    if (faces_.empty()) {
        return;
    }
    const float x0 = stats_.bbox_min[0], y0 = stats_.bbox_min[1], z0 = stats_.bbox_min[2];
    const float x1 = stats_.bbox_max[0], y1 = stats_.bbox_max[1], z1 = stats_.bbox_max[2];
    const std::array<QVector3D, 8> corners{{
        {x0, y0, z0}, {x1, y0, z0}, {x1, y1, z0}, {x0, y1, z0},
        {x0, y0, z1}, {x1, y0, z1}, {x1, y1, z1}, {x0, y1, z1},
    }};
    constexpr std::array<std::pair<int, int>, 12> boxEdges{{
        {0, 1}, {1, 2}, {2, 3}, {3, 0},
        {4, 5}, {5, 6}, {6, 7}, {7, 4},
        {0, 4}, {1, 5}, {2, 6}, {3, 7},
    }};

    std::array<QPointF, 8> pts;
    std::array<bool, 8> ok{};
    for (size_t i = 0; i < 8; ++i) {
        const QVector4D c = mvp.map(QVector4D(corners[i], 1.0f));
        if (c.w() > 1.0e-4f) {
            const float invW = 1.0f / c.w();
            pts[i] = QPointF(
                (c.x() * invW * 0.5f + 0.5f) * static_cast<float>(w),
                (0.5f - c.y() * invW * 0.5f) * static_cast<float>(h));
            ok[i] = true;
        }
    }

    QPen pen(QColor(100, 116, 139, 120), 1.0, Qt::DashLine);
    painter.setPen(pen);
    for (const auto &[a, b] : boxEdges) {
        if (ok[static_cast<size_t>(a)] && ok[static_cast<size_t>(b)]) {
            painter.drawLine(pts[static_cast<size_t>(a)], pts[static_cast<size_t>(b)]);
        }
    }
}

void ViewportWidget::drawOrientationTriad(QPainter &painter, const QMatrix4x4 &rotOnly, int w, int h) const
{
    Q_UNUSED(w);
    const QPointF origin(48.0, static_cast<qreal>(h) - 46.0);
    const float axisLen = 28.0f;

    struct AxisSpec {
        QVector3D dir;
        QColor color;
        const char *label;
    };
    const std::array<AxisSpec, 3> axes{{
        {QVector3D(1.0f, 0.0f, 0.0f), QColor(220, 38, 38), "X"},
        {QVector3D(0.0f, 1.0f, 0.0f), QColor(22, 163, 74), "Y"},
        {QVector3D(0.0f, 0.0f, 1.0f), QColor(37, 99, 235), "Z"},
    }};

    painter.save();
    QFont f = painter.font();
    f.setPointSize(9);
    f.setBold(true);
    painter.setFont(f);

    for (const auto &ax : axes) {
        const QVector3D v = rotOnly.mapVector(ax.dir);
        const QPointF tip(origin.x() + v.x() * axisLen, origin.y() - v.y() * axisLen);
        painter.setPen(QPen(ax.color, 2.0));
        painter.drawLine(origin, tip);
        painter.drawText(tip + QPointF(v.x() >= 0.0f ? 4.0 : -11.0, v.y() >= 0.0f ? -3.0 : 11.0), QString::fromLatin1(ax.label));
    }
    painter.restore();
}

void ViewportWidget::drawOverlayHud(QPainter &painter, int w, int h) const
{
    painter.save();
    painter.setPen(QPen(QColor(203, 213, 225), 1.0));
    painter.drawRect(QRectF(0.5, 0.5, w - 1.0, h - 1.0));

    if (faces_.empty()) {
        QFont f = painter.font();
        f.setPointSize(11);
        f.setWeight(QFont::DemiBold);
        painter.setFont(f);
        painter.setPen(QColor(71, 85, 105));
        painter.drawText(rect(), Qt::AlignCenter, emptyHint_);
        painter.restore();
        return;
    }

    const QString topoBadge = stats_.is_watertight
        ? (stats_.is_manifold ? QStringLiteral("Watertight / Manifold") : QStringLiteral("Watertight"))
        : QStringLiteral("Surface Preview");
    const QString chunkBadge = stats_.used_chunked_mode
        ? QStringLiteral("Chunked (%1 slabs)").arg(stats_.chunk_count)
        : QStringLiteral("Single Volume");

    const QString line1 = QStringLiteral("%1  |  %2")
        .arg(titleLabel_, topoBadge);
    const QString line2 = QStringLiteral("Vertices: %L1   Triangles: %L2   Area: %3 mm²")
        .arg(stats_.vertex_count)
        .arg(stats_.face_count)
        .arg(stats_.surface_area_mm2, 0, 'f', 1);
    const QString line3 = QStringLiteral("Engine: Rust gitterburg_core (%1)   Time: %2 ms")
        .arg(chunkBadge)
        .arg(stats_.elapsed_ms, 0, 'f', 1);

    QFont fBold = painter.font();
    fBold.setPointSize(9);
    fBold.setBold(true);
    QFont fReg = painter.font();
    fReg.setPointSize(9);
    fReg.setBold(false);

    const QFontMetrics fmBold(fBold);
    const QFontMetrics fmReg(fReg);
    const int contentW = std::max({
        fmBold.horizontalAdvance(line1),
        fmReg.horizontalAdvance(line2),
        fmReg.horizontalAdvance(line3),
    });
    const qreal hudW = std::clamp(static_cast<qreal>(contentW + 24), 320.0, static_cast<qreal>(w - 24));
    const QRectF hudRect(12.0, 12.0, hudW, 64.0);
    painter.setBrush(QColor(255, 255, 255, 226));
    painter.setPen(QPen(QColor(203, 213, 225), 1.0));
    painter.drawRoundedRect(hudRect, 5.0, 5.0);

    painter.setFont(fBold);
    painter.setPen(QColor(31, 79, 128));
    painter.drawText(QPointF(20.0, 29.0), line1);

    painter.setFont(fReg);
    painter.setPen(QColor(30, 41, 59));
    painter.drawText(QPointF(20.0, 47.0), line2);
    painter.setPen(QColor(71, 85, 105));
    painter.drawText(QPointF(20.0, 64.0), line3);

    painter.restore();
}

void ViewportWidget::paintEvent(QPaintEvent *event)
{
    Q_UNUSED(event);
    if (dirty_ || frameBuffer_.isNull()) {
        renderFrameBuffer();
    }

    QPainter painter(this);
    painter.setRenderHint(QPainter::Antialiasing, true);
    painter.drawImage(0, 0, frameBuffer_);

    const int w = width();
    const int h = height();
    drawBoundingBox(painter, buildMvpMatrix(w, h), w, h);
    drawOrientationTriad(painter, buildRotationMatrix(), w, h);
    drawOverlayHud(painter, w, h);
}

void ViewportWidget::resizeEvent(QResizeEvent *event)
{
    QWidget::resizeEvent(event);
    dirty_ = true;
}

void ViewportWidget::mousePressEvent(QMouseEvent *event)
{
    lastMousePos_ = event->pos();
    activeButton_ = event->button();
}

void ViewportWidget::mouseMoveEvent(QMouseEvent *event)
{
    const QPoint delta = event->pos() - lastMousePos_;
    lastMousePos_ = event->pos();

    if (activeButton_ == Qt::LeftButton && !(event->modifiers() & Qt::ShiftModifier)) {
        yawDeg_ += static_cast<float>(delta.x()) * 0.45f;
        pitchDeg_ = std::clamp(pitchDeg_ + static_cast<float>(delta.y()) * 0.45f, -89.0f, 89.0f);
        dirty_ = true;
        update();
    } else if (activeButton_ == Qt::RightButton || activeButton_ == Qt::MiddleButton
               || (activeButton_ == Qt::LeftButton && (event->modifiers() & Qt::ShiftModifier))) {
        panOffset_ += QPointF(delta.x(), delta.y());
        dirty_ = true;
        update();
    }
}

void ViewportWidget::mouseReleaseEvent(QMouseEvent *event)
{
    Q_UNUSED(event);
    activeButton_ = Qt::NoButton;
}

void ViewportWidget::wheelEvent(QWheelEvent *event)
{
    const float steps = static_cast<float>(event->angleDelta().y()) / 120.0f;
    zoom_ = std::clamp(zoom_ * std::pow(1.12f, steps), 0.25f, 6.0f);
    dirty_ = true;
    update();
}

} // namespace gitterburg
