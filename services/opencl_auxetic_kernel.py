OPENCL_AUXETIC_KERNEL_NAME = "evaluate_auxetic"

OPENCL_AUXETIC_KERNEL = r"""
#define PI_F 3.14159265358979323846f
#define PERIOD_F 6.28318530717958647692f

float positive_mod(const float value, const float period) {
    return value - floor(value / period) * period;
}

float segment_distance(
    const float x, const float y,
    const float2 start, const float2 end
) {
    const float2 point = (float2)(x, y);
    const float2 direction = end - start;
    const float parameter = clamp(
        dot(point-start, direction) / dot(direction, direction), 0.0f, 1.0f
    );
    return distance(point, start + parameter * direction);
}

float periodic_segment_distance(
    const float x, const float y,
    const float2 start, const float2 end
) {
    float minimum = INFINITY;
    for (int ix = -1; ix <= 1; ++ix) {
        for (int iy = -1; iy <= 1; ++iy) {
            minimum = fmin(
                minimum,
                segment_distance(
                    x + ix*PERIOD_F, y + iy*PERIOD_F, start, end
                )
            );
        }
    }
    return minimum;
}

__kernel void evaluate_auxetic(
    __global const float* x,
    __global const float* y,
    __global float* output,
    const int ny,
    const int nz,
    const float angle
) {
    const int i = get_global_id(0);
    const int j = get_global_id(1);
    const int k = get_global_id(2);
    const float xv = positive_mod(x[i], PERIOD_F);
    const float yv = positive_mod(y[j], PERIOD_F);
    const float offset = PI_F * tan(radians(90.0f - clamp(angle, 50.0f, 75.0f)));
    const float lower = PI_F-offset, upper = PI_F+offset;
    const float2 center = (float2)(PI_F, PI_F);
    float value = periodic_segment_distance(
        xv, yv, (float2)(0.0f, lower), (float2)(0.0f, upper)
    );
    value = fmin(value, periodic_segment_distance(
        xv, yv, (float2)(0.0f, lower), center
    ));
    value = fmin(value, periodic_segment_distance(
        xv, yv, (float2)(0.0f, upper), center
    ));
    value = fmin(value, periodic_segment_distance(
        xv, yv, center, (float2)(PERIOD_F, lower)
    ));
    value = fmin(value, periodic_segment_distance(
        xv, yv, center, (float2)(PERIOD_F, upper)
    ));
    output[(i*ny+j)*nz+k] = value;
}
"""

