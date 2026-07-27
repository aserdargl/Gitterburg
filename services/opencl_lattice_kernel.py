OPENCL_LATTICE_KERNEL_NAME = "evaluate_lattice"

OPENCL_LATTICE_KERNEL = r"""
#define PI_F 3.14159265358979323846f
#define PERIOD_F 6.28318530717958647692f

float positive_mod(const float value, const float period) {
    return value - floor(value / period) * period;
}

float wrapped(const float value) {
    return positive_mod(value + PI_F, PERIOD_F) - PI_F;
}

float bcc_pair(const float first, const float second) {
    const float a = wrapped(first), b = wrapped(second);
    return 2.0f * (a*a - a*b + b*b) / 3.0f;
}

float bcc_distance(float x, float y, float z) {
    x -= PI_F; y -= PI_F; z -= PI_F;
    float value = fmin(bcc_pair(x-y, x-z), bcc_pair(x+y, x+z));
    value = fmin(value, bcc_pair(x+y, x-z));
    return sqrt(fmin(value, bcc_pair(x-y, x+z)));
}

float fcc_pair(const float first, const float second) {
    const float a = wrapped(first), b = wrapped(second);
    return a*a / 2.0f + b*b;
}

float fcc_distance(const float x, const float y, const float z) {
    float value = fmin(fcc_pair(x-y, z), fcc_pair(x+y, z));
    value = fmin(value, fcc_pair(x-z, y));
    value = fmin(value, fcc_pair(x+z, y));
    value = fmin(value, fcc_pair(y-z, x));
    return sqrt(fmin(value, fcc_pair(y+z, x)));
}

float cubic_distance(const float x, const float y, const float z) {
    const float yz = wrapped(y)*wrapped(y) + wrapped(z)*wrapped(z);
    const float xz = wrapped(x)*wrapped(x) + wrapped(z)*wrapped(z);
    const float xy = wrapped(x)*wrapped(x) + wrapped(y)*wrapped(y);
    return sqrt(fmin(fmin(yz, xz), xy));
}

float segment_distance_squared(
    const float px, const float py, const float pz,
    __global const float* edge
) {
    const float3 start = (float3)(edge[0], edge[1], edge[2]);
    const float3 end = (float3)(edge[3], edge[4], edge[5]);
    const float3 point = (float3)(px, py, pz);
    const float3 midpoint = (start + end) * 0.5f;
    const float3 shifted_start = start + rint(point - midpoint);
    const float3 direction = end - start;
    const float parameter = clamp(
        dot(point-shifted_start, direction) / dot(direction, direction),
        0.0f, 1.0f
    );
    const float3 delta = point - shifted_start - parameter * direction;
    return dot(delta, delta);
}

float research_distance(
    const float x, const float y, const float z,
    __global const float* edges, const int edge_count
) {
    const float px = positive_mod(x, PERIOD_F) / PERIOD_F;
    const float py = positive_mod(y, PERIOD_F) / PERIOD_F;
    const float pz = positive_mod(z, PERIOD_F) / PERIOD_F;
    float minimum = INFINITY;
    for (int edge = 0; edge < edge_count; ++edge) {
        minimum = fmin(
            minimum,
            segment_distance_squared(px, py, pz, edges + edge * 6)
        );
    }
    return sqrt(minimum) * PERIOD_F;
}

__kernel void evaluate_lattice(
    __global const float* x,
    __global const float* y,
    __global const float* z,
    __global float* output,
    const int ny,
    const int nz,
    const int structure,
    __global const float* edges,
    const int edge_count
) {
    const int i = get_global_id(0);
    const int j = get_global_id(1);
    const int k = get_global_id(2);
    const int index = (i * ny + j) * nz + k;
    const float xv = x[i], yv = y[j], zv = z[k];
    float value = bcc_distance(xv, yv, zv);
    if (structure == 1) value = fcc_distance(xv, yv, zv);
    if (structure == 2) value = fmin(value, fcc_distance(xv, yv, zv));
    if (structure == 3) value = cubic_distance(xv, yv, zv);
    if (structure >= 4) {
        value = research_distance(xv, yv, zv, edges, edge_count);
    }
    output[index] = value;
}
"""

