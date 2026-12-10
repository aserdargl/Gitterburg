#pragma once

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

typedef struct GitterburgCancelToken GitterburgCancelToken;
typedef struct GitterburgMeshHandle GitterburgMeshHandle;

typedef struct GitterburgGenParams {
    int32_t category; // 0 = Truss, 1 = TPMS, 2 = Porous, 3 = Fusion
    const char *primary_family;
    const char *secondary_family;
    const char *fusion_method;
    int32_t solid_mode;     // 0 = Sheet, 1 = Skeletal
    int32_t boundary_shape; // 0 = Box, 1 = Cylindrical, 2 = Spherical
    float dimensions_mm[3];
    float cell_size_mm[3];
    float thickness;
    float thickness_end;
    bool enable_gradient;
    uint32_t gradient_axis;
    float iso_offset;
    float transition_sharpness;
    uint32_t porous_seeds;
    uint64_t random_seed;
    uint32_t resolution[3];
    bool chunked_mode;
    uint32_t chunk_slab_size;
} GitterburgGenParams;

typedef struct GitterburgMeshStats {
    uint32_t vertex_count;
    uint32_t face_count;
    float bbox_min[3];
    float bbox_max[3];
    double surface_area_mm2;
    bool is_watertight;
    bool is_manifold;
    uint32_t body_count;
    bool used_chunked_mode;
    uint32_t chunk_count;
    double elapsed_ms;
} GitterburgMeshStats;

typedef void (*GitterburgProgressCallback)(
    float percent, const char *stage_utf8, void *user_data);

uint32_t gitterburg_tpms_count(void);
const char *gitterburg_tpms_name(uint32_t index);

uint32_t gitterburg_truss_count(void);
const char *gitterburg_truss_name(uint32_t index);

uint32_t gitterburg_fusion_method_count(void);
const char *gitterburg_fusion_method_name(uint32_t index);

void gitterburg_auto_mesh_resolution(
    float lx, float ly, float lz, uint32_t target_points, uint32_t *out_counts);

GitterburgCancelToken *gitterburg_cancel_token_new(void);
void gitterburg_cancel_token_cancel(GitterburgCancelToken *token);
void gitterburg_cancel_token_reset(GitterburgCancelToken *token);
void gitterburg_cancel_token_free(GitterburgCancelToken *token);

GitterburgMeshHandle *gitterburg_generate(
    const GitterburgGenParams *params,
    const GitterburgCancelToken *cancel,
    GitterburgProgressCallback progress_cb,
    void *user_data,
    char **out_error);

typedef struct GitterburgLayer {
    const char *family;
    float cell;
    float thickness;
    float density;
    float boundary;
    float width;
    int32_t profile;
    float strength;
    float interphase_mm;
    int32_t shape;
    float center[3];
    float size[3];
    int32_t cut_shape;
    float cut_center[3];
    float cut_size[3];
} GitterburgLayer;

typedef enum GitterburgModeKind {
    GB_MODE_NORMAL = 0,
    GB_MODE_HYBRID,
    GB_MODE_SHIFT,
    GB_MODE_HIERARCHIC,
    GB_MODE_WALL_LAYERS,
    GB_MODE_MORPH,
    GB_MODE_CORE_LAYERS,
    GB_MODE_CUSTOM_FIELD
} GitterburgModeKind;

typedef struct GitterburgModeOptions {
    int32_t kind;
    uint32_t axis;
    float angle;
    float fraction;
    float secondary_cell;
    float gap;
    const char *expression;
    const char *parameters;
    const GitterburgLayer *layers;
    size_t layer_count;
    int32_t morph_variant;
    int32_t phase_target;
    bool fixed_blend;
    bool full_transition;
    float start_mm;
    float end_mm;
    float amplitude;
    float phase_shift[3];
    float target_density;
} GitterburgModeOptions;

GitterburgMeshHandle *gitterburg_generate_mode(
    const GitterburgGenParams *params,
    const GitterburgModeOptions *options,
    const GitterburgCancelToken *cancel,
    GitterburgProgressCallback progress_cb,
    void *user_data,
    char **out_error);

const float *gitterburg_mesh_vertices(
    const GitterburgMeshHandle *handle, size_t *out_float_count);
const float *gitterburg_mesh_normals(
    const GitterburgMeshHandle *handle, size_t *out_float_count);
const int32_t *gitterburg_mesh_faces(
    const GitterburgMeshHandle *handle, size_t *out_int_count);
void gitterburg_mesh_stats(
    const GitterburgMeshHandle *handle, GitterburgMeshStats *out_stats);

bool gitterburg_mesh_export(
    const GitterburgMeshHandle *handle,
    const char *path_utf8,
    int32_t format_code,
    char **out_error);

void gitterburg_mesh_free(GitterburgMeshHandle *handle);
void gitterburg_string_free(char *text);

#ifdef __cplusplus
}
#endif
