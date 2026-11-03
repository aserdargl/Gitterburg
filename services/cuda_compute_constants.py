CUDA_THREADS_PER_BLOCK = 256
CUDA_GRADIENT_KERNEL_NAME = "evaluate_gradient_gyroid"

CUDA_GRADIENT_KERNEL = r"""
extern "C" __global__
void evaluate_gradient_gyroid(
    const float* x, const float* y, const float* z,
    const float* gx, const float* gy, const float* gz,
    const float* starts, const float* middles, const float* ends, const int* active,
    const float* boundary, float* field_output, float* signed_output,
    const int nx, const int ny, const int nz,
    const int is_sheet, const int is_phase_b
) {
    const int index = blockDim.x * blockIdx.x + threadIdx.x;
    const int count = nx * ny * nz;
    if (index >= count) return;
    const int k = index % nz;
    const int j = (index / nz) % ny;
    const int i = index / (ny * nz);
    const float coords[3] = {gx[i], gy[j], gz[k]};
    float threshold = 0.0f;
    int active_count = 0;
    for (int axis = 0; axis < 3; ++axis) {
        if (active[axis]) {
            const float position = coords[axis];
            threshold += position <= 0.5f
                ? starts[axis] + (middles[axis] - starts[axis]) * position * 2.0f
                : middles[axis] + (ends[axis] - middles[axis]) * (position - 0.5f) * 2.0f;
            ++active_count;
        }
    }
    threshold = active_count ? threshold / active_count : starts[0];
    const float value = sinf(x[i]) * cosf(y[j])
        + sinf(y[j]) * cosf(z[k]) + sinf(z[k]) * cosf(x[i]);
    const float signed_value = is_sheet
        ? fabsf(value) - threshold
        : (is_phase_b ? threshold - value : value - threshold);
    field_output[index] = value;
    signed_output[index] = fmaxf(signed_value, boundary[index]);
}
"""
