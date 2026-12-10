#include "rust_bridge.h"

namespace gitterburg {

GitterburgGenParams GenerationRequest::rawParams() const
{
    GitterburgGenParams raw{};
    raw.category = category;
    raw.primary_family = primaryFamily.c_str();
    raw.secondary_family = secondaryFamily.c_str();
    raw.fusion_method = fusionMethod.c_str();
    raw.solid_mode = solidMode;
    raw.boundary_shape = boundaryShape;
    for (size_t a = 0; a < 3; ++a) {
        raw.dimensions_mm[a] = dimensionsMm[a];
        raw.cell_size_mm[a] = cellSizeMm[a];
        raw.resolution[a] = resolution[a];
    }
    raw.thickness = thickness;
    raw.thickness_end = thicknessEnd;
    raw.enable_gradient = enableGradient;
    raw.gradient_axis = gradientAxis;
    raw.iso_offset = isoOffset;
    raw.transition_sharpness = transitionSharpness;
    raw.porous_seeds = porousSeeds;
    raw.random_seed = randomSeed;
    raw.chunked_mode = chunkedMode;
    raw.chunk_slab_size = chunkSlabSize;
    return raw;
}

QStringList RustCatalog::tpmsFamilies()
{
    QStringList list;
    const uint32_t count = gitterburg_tpms_count();
    list.reserve(static_cast<qsizetype>(count));
    for (uint32_t i = 0; i < count; ++i) {
        if (const char *name = gitterburg_tpms_name(i)) {
            list.append(QString::fromUtf8(name));
        }
    }
    return list;
}

QStringList RustCatalog::trussFamilies()
{
    QStringList list;
    const uint32_t count = gitterburg_truss_count();
    list.reserve(static_cast<qsizetype>(count));
    for (uint32_t i = 0; i < count; ++i) {
        if (const char *name = gitterburg_truss_name(i)) {
            list.append(QString::fromUtf8(name));
        }
    }
    return list;
}

QStringList RustCatalog::porousFamilies()
{
    return {
        QStringLiteral("Voronoi Cellular"),
        QStringLiteral("Spinodal Stochastic Foam"),
    };
}

QStringList RustCatalog::fusionMethods()
{
    QStringList list;
    const uint32_t count = gitterburg_fusion_method_count();
    list.reserve(static_cast<qsizetype>(count));
    for (uint32_t i = 0; i < count; ++i) {
        if (const char *name = gitterburg_fusion_method_name(i)) {
            list.append(QString::fromUtf8(name));
        }
    }
    return list;
}

std::array<uint32_t, 3> RustCatalog::autoMeshResolution(
    float lx, float ly, float lz, uint32_t targetPoints)
{
    std::array<uint32_t, 3> out{40, 40, 40};
    gitterburg_auto_mesh_resolution(lx, ly, lz, targetPoints, out.data());
    return out;
}

MeshView::MeshView(const GitterburgMeshHandle *handle)
    : handle_(handle)
{
    if (handle_ == nullptr) {
        return;
    }
    size_t vCount = 0;
    size_t nCount = 0;
    size_t fCount = 0;
    const float *vPtr = gitterburg_mesh_vertices(handle_, &vCount);
    const float *nPtr = gitterburg_mesh_normals(handle_, &nCount);
    const int32_t *fPtr = gitterburg_mesh_faces(handle_, &fCount);
    if (vPtr != nullptr && vCount > 0) {
        vertices_ = std::span<const float>(vPtr, vCount);
    }
    if (nPtr != nullptr && nCount > 0) {
        normals_ = std::span<const float>(nPtr, nCount);
    }
    if (fPtr != nullptr && fCount > 0) {
        faces_ = std::span<const int32_t>(fPtr, fCount);
    }
    gitterburg_mesh_stats(handle_, &stats_);
}

bool exportMeshToFile(
    const GitterburgMeshHandle *handle,
    const QString &filePath,
    int32_t formatCode,
    QString *errorMessage)
{
    const QByteArray utf8Path = filePath.toUtf8();
    char *rawErr = nullptr;
    const bool ok = gitterburg_mesh_export(handle, utf8Path.constData(), formatCode, &rawErr);
    if (!ok) {
        if (errorMessage != nullptr) {
            *errorMessage = rawErr != nullptr
                ? QString::fromUtf8(rawErr)
                : QStringLiteral("Mesh export failed.");
        }
    }
    if (rawErr != nullptr) {
        gitterburg_string_free(rawErr);
    }
    return ok;
}

} // namespace gitterburg
