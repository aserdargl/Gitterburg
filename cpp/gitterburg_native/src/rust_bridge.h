#pragma once

#include "gitterburg_ffi.h"

#include <QtCore/QString>
#include <QtCore/QStringList>

#include <array>
#include <cstdint>
#include <memory>
#include <span>
#include <string>
#include <vector>

namespace gitterburg {

struct MeshDeleter {
    void operator()(GitterburgMeshHandle *ptr) const noexcept
    {
        gitterburg_mesh_free(ptr);
    }
};

struct CancelTokenDeleter {
    void operator()(GitterburgCancelToken *ptr) const noexcept
    {
        gitterburg_cancel_token_free(ptr);
    }
};

using MeshHandlePtr = std::unique_ptr<GitterburgMeshHandle, MeshDeleter>;
using CancelTokenPtr = std::unique_ptr<GitterburgCancelToken, CancelTokenDeleter>;

struct GenerationRequest {
    int32_t category = 1; // 0=Truss, 1=TPMS, 2=Porous, 3=Fusion
    GitterburgModeOptions mode{};
    std::string expression;
    std::string parameters;
    std::vector<std::string> layerFamilies;
    std::vector<GitterburgLayer> layers;
    GitterburgGenParams rawParams() const;
    GitterburgModeOptions bindModeOptions()
    {
        auto options = mode;
        options.expression = expression.c_str();
        options.parameters = parameters.c_str();
        for (size_t i = 0; i < layers.size(); ++i)
            layers[i].family = layerFamilies[i].c_str();
        options.layers = layers.data();
        options.layer_count = layers.size();
        return options;
    }
    std::string primaryFamily = "Gyroid";
    std::string secondaryFamily = "S. Diamond";
    std::string fusionMethod = "Sigmoid";
    int32_t solidMode = 0; // 0=Sheet, 1=Skeletal
    int32_t boundaryShape = 0; // 0=Box, 1=Cylindrical, 2=Spherical
    std::array<float, 3> dimensionsMm { 20.0f, 20.0f, 20.0f };
    std::array<float, 3> cellSizeMm { 10.0f, 10.0f, 10.0f };
    float thickness = 0.45f;
    float thicknessEnd = 0.45f;
    bool enableGradient = false;
    uint32_t gradientAxis = 2;
    float isoOffset = 0.0f;
    float transitionSharpness = 0.35f;
    uint32_t porousSeeds = 48;
    uint64_t randomSeed = 42;
    std::array<uint32_t, 3> resolution{44, 44, 44};
    bool chunkedMode = false;
    uint32_t chunkSlabSize = 12;
};

class RustCatalog {
public:
    static QStringList tpmsFamilies();
    static QStringList trussFamilies();
    static QStringList porousFamilies();
    static QStringList fusionMethods();
    static std::array<uint32_t, 3> autoMeshResolution(
        float lx, float ly, float lz, uint32_t targetPoints);
};

class MeshView {
public:
    explicit MeshView(const GitterburgMeshHandle *handle = nullptr);

    bool isValid() const noexcept { return handle_ != nullptr; }
    std::span<const float> vertices() const noexcept { return vertices_; }
    std::span<const float> normals() const noexcept { return normals_; }
    std::span<const int32_t> faces() const noexcept { return faces_; }
    const GitterburgMeshStats &stats() const noexcept { return stats_; }

private:
    const GitterburgMeshHandle *handle_ = nullptr;
    std::span<const float> vertices_;
    std::span<const float> normals_;
    std::span<const int32_t> faces_;
    GitterburgMeshStats stats_{};
};

bool exportMeshToFile(
    const GitterburgMeshHandle *handle,
    const QString &filePath,
    int32_t formatCode,
    QString *errorMessage);

} // namespace gitterburg
