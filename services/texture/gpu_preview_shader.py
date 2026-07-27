"""GLSL source for real-time Texture Studio vertex displacement."""

GPU_VERTEX_DECLARATIONS = r"""
//VTK::PositionVC::Dec
in float gitterburgTextureWeightAttribute;
in vec3 gitterburgTextureNormalAttribute;

float gbHash(vec3 point) {
    return fract(sin(dot(point, vec3(127.1, 311.7, 74.7))) * 43758.5453);
}

float gbNoise(vec3 point) {
    vec3 cell = floor(point);
    vec3 local = fract(point);
    local = local * local * (3.0 - 2.0 * local);
    float x00 = mix(gbHash(cell), gbHash(cell + vec3(1, 0, 0)), local.x);
    float x10 = mix(gbHash(cell + vec3(0, 1, 0)), gbHash(cell + vec3(1, 1, 0)), local.x);
    float x01 = mix(gbHash(cell + vec3(0, 0, 1)), gbHash(cell + vec3(1, 0, 1)), local.x);
    float x11 = mix(gbHash(cell + vec3(0, 1, 1)), gbHash(cell + vec3(1, 1, 1)), local.x);
    return mix(mix(x00, x10, local.y), mix(x01, x11, local.y), local.z);
}

vec2 gbTransform(vec2 uv) {
    vec2 centered = (uv - vec2(0.5)) * vec2(gbScaleU, gbScaleV);
    float angle = radians(gbRotation);
    mat2 rotation = mat2(cos(angle), sin(angle), -sin(angle), cos(angle));
    return rotation * centered + vec2(0.5 + gbOffsetU, 0.5 + gbOffsetV);
}

float gbVoronoi(vec2 point) {
    vec2 cell = floor(point);
    float nearest = 2.0;
    for (int x = -1; x <= 1; ++x) {
        for (int y = -1; y <= 1; ++y) {
            vec2 offset = vec2(x, y);
            vec2 seed = cell + offset;
            vec2 jitter = vec2(gbHash(vec3(seed, 0)), gbHash(vec3(seed.y, seed.x + 17.0, 0)));
            nearest = min(nearest, length(point - seed - jitter));
        }
    }
    return clamp(nearest * 1.8, 0.0, 1.0);
}

float gbPattern(vec2 uv) {
    vec2 point = gbTransform(uv) * gbPatternScale;
    float pi = 3.14159265359;
    if (gbTextureType == 0) return 0.5 + 0.5 * sin(point.x * pi * 4.0);
    if (gbTextureType == 1) {
        vec2 local = fract(vec2(point.x * 2.0, point.y));
        if (mod(floor(point.y), 2.0) > 0.5) local.x = fract(local.x + 0.5);
        float edge = min(min(local.x, 1.0 - local.x), min(local.y, 1.0 - local.y));
        return clamp(edge / 0.04, 0.15, 0.85);
    }
    if (gbTextureType == 2) {
        float x = point.x * pi * 2.0;
        float y = point.y * pi * 2.0;
        return clamp((cos(x) + cos(0.5 * x + 0.866 * y) + cos(0.5 * x - 0.866 * y) + 3.0) / 6.0, 0.0, 1.0);
    }
    if (gbTextureType == 3) return pow(clamp(1.0 - length(fract(point) - vec2(0.5)) * 3.2, 0.0, 1.0), 2.0);
    if (gbTextureType == 4) return max(pow(0.5 + 0.5 * cos(point.x * pi * 2.0), 10.0), pow(0.5 + 0.5 * cos(point.y * pi * 2.0), 10.0));
    if (gbTextureType == 5) return 0.5 + 0.5 * sin((point.x + point.y) * pi * 5.0) * sin((point.x - point.y) * pi * 5.0);
    if (gbTextureType == 6) {
        float selector = sin(point.x * pi * 3.0) * sin(point.y * pi * 3.0);
        return clamp(0.5 + 0.25 * sin(point.x * pi * 6.0) + 0.25 * sign(selector) * sin(point.y * pi * 6.0), 0.0, 1.0);
    }
    if (gbTextureType == 7) return clamp(1.0 - dot(abs(fract(point) - vec2(0.5)), vec2(2.0)), 0.0, 1.0);
    if (gbTextureType == 8) return gbNoise(vec3(point, 0.0));
    if (gbTextureType == 9) return clamp(gbNoise(vec3(point, 0.25)) * 0.75 + gbNoise(vec3(point * 4.0, 0.75)) * 0.25, 0.0, 1.0);
    if (gbTextureType == 10) return clamp((0.5 + 0.5 * sin((point.x + point.y * 0.15) * pi * 18.0)) * 0.7 + gbNoise(vec3(point * 3.0, 0.5)) * 0.3, 0.0, 1.0);
    if (gbTextureType == 11) return gbVoronoi(point);
    if (gbTextureType == 12) return clamp(gbNoise(vec3(point * 1.8, 1.7)) * 0.72 + gbNoise(vec3(point * 10.0, 4.2)) * 0.28, 0.0, 1.0);
    if (gbTextureType == 13) {
        float coarse = gbNoise(vec3(point * 2.4, 6.0));
        return clamp((1.0 - abs(coarse * 2.0 - 1.0)) * 0.85 + coarse * 0.15, 0.0, 1.0);
    }
    if (gbTextureType == 14) {
        float distortion = gbNoise(vec3(point.x, point.y * 0.6, 2.8));
        return clamp(0.5 + 0.42 * sin((point.x + distortion * 0.16) * pi * 15.0) + 0.08 * distortion, 0.0, 1.0);
    }
    if (gbTextureType == 15) return clamp(0.5 + 0.28 * sin((point.x + point.y) * pi * 12.0) + 0.22 * sin((point.x - point.y) * pi * 12.0), 0.0, 1.0);
    return 0.5 + 0.5 * sin(length(uv - vec2(0.5)) * gbPatternScale * pi * 14.0);
}

vec3 gbUnitPoint(vec3 point) {
    return (point - gbBoundsMin) / max(gbBoundsMax - gbBoundsMin, vec3(0.00001));
}

float gbProjectedHeight(vec3 point, vec3 normal) {
    vec3 unitPoint = gbUnitPoint(point);
    if (gbProjection == 7) return gbNoise(point * gbPatternScale * 0.5);
    if (gbProjection == 2) {
        float angle = atan(point.y - gbCenter.y, point.x - gbCenter.x) / 6.28318530718 + 0.5;
        return gbPattern(vec2(angle, unitPoint.z));
    }
    if (gbProjection == 3) {
        vec3 relative = normalize(point - gbCenter);
        return gbPattern(vec2(atan(relative.y, relative.x) / 6.28318530718 + 0.5, acos(clamp(relative.z, -1.0, 1.0)) / 3.14159265359));
    }
    if (gbProjection >= 4) {
        if (gbProjection == 6) return gbPattern(unitPoint.yz);
        if (gbProjection == 5) return gbPattern(unitPoint.xz);
        return gbPattern(unitPoint.xy);
    }
    float exponent = gbProjection == 1 ? 32.0 - gbTransition * 28.0 : 8.0 - gbTransition * 7.0;
    vec3 weights = pow(abs(normal), vec3(exponent));
    weights /= max(weights.x + weights.y + weights.z, 0.00001);
    return weights.x * gbPattern(unitPoint.yz) + weights.y * gbPattern(unitPoint.xz) + weights.z * gbPattern(unitPoint.xy);
}
"""

GPU_VERTEX_IMPLEMENTATION = r"""
//VTK::PositionVC::Impl
vec3 gbNormal = normalize(gitterburgTextureNormalAttribute);
float gbHeight = gbProjectedHeight(vertexMC.xyz, gbNormal);
float gbOffset = gbHeight * gbDepth;
if (gbDirection == 1) gbOffset = -gbOffset;
if (gbDirection == 2) gbOffset = (gbHeight - 0.5) * 2.0 * gbDepth;
vec4 gbVertex = vertexMC + vec4(gbNormal * gbOffset * gitterburgTextureWeightAttribute, 0.0);
vertexVCVSOutput = MCVCMatrix * gbVertex;
gl_Position = MCDCMatrix * gbVertex;
"""

GPU_FRAGMENT_NORMAL_DECLARATIONS = r"""
vec3 normalVCVSOutput;
"""

GPU_FRAGMENT_NORMAL_IMPLEMENTATION = r"""
vec3 gbDerivativeX = dFdx(vertexVCVSOutput.xyz);
vec3 gbDerivativeY = dFdy(vertexVCVSOutput.xyz);
normalVCVSOutput = normalize(cross(gbDerivativeY, gbDerivativeX));
if (!gl_FrontFacing) normalVCVSOutput = -normalVCVSOutput;
"""
