"""Constants shared by the Texture GPU preview pipeline."""

GPU_PREVIEW_TASK_ID = "texture-gpu-preview"
GPU_PREVIEW_STATUS = "Preparing GPU texture preview..."
GPU_PREVIEW_MAX_FACES = 200_000
GPU_TEXTURE_WEIGHT_ARRAY = "gitterburgTextureWeight"
GPU_TEXTURE_WEIGHT_ATTRIBUTE = "gitterburgTextureWeightAttribute"
GPU_TEXTURE_NORMAL_ARRAY = "gitterburgTextureNormal"
GPU_TEXTURE_NORMAL_ATTRIBUTE = "gitterburgTextureNormalAttribute"
VTK_POINT_NORMALS_ARRAY = "Normals"
GPU_SUPPORTED_OPERATIONS = frozenset({"relief", "roughness"})
GPU_UNSUPPORTED_TEXTURE_TYPES = frozenset({"custom"})

GPU_PROJECTION_IDS = {
    "triplanar": 0,
    "cubic": 1,
    "cylindrical": 2,
    "spherical": 3,
    "z": 4,
    "y": 5,
    "x": 6,
    "3d_procedural": 7,
}

GPU_TEXTURE_IDS = {
    "stripes": 0,
    "bricks": 1,
    "hexagons": 2,
    "dots": 3,
    "grid": 4,
    "knurling": 5,
    "weave": 6,
    "diamonds": 7,
    "noise": 8,
    "stone": 9,
    "fur": 10,
    "voronoi": 11,
    "leather": 12,
    "hammered": 13,
    "wood": 14,
    "carbon": 15,
    "ripples": 16,
}

GPU_DIRECTION_IDS = {"Raised": 0, "Engraved": 1, "Both": 2}
