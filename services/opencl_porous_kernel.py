OPENCL_POROUS_KERNEL = r"""
__kernel void voronoi_field(
    __global const float* x,
    __global const float* y,
    __global const float* z,
    __global const float* seeds,
    __global float* output,
    const int seed_count
) {
    const int index = get_global_id(0);
    float nearest = INFINITY, second = INFINITY;
    for (int seed = 0; seed < seed_count; ++seed) {
        const float dx = x[index] - seeds[seed*3];
        const float dy = y[index] - seeds[seed*3+1];
        const float dz = z[index] - seeds[seed*3+2];
        const float distance = sqrt(dx*dx + dy*dy + dz*dz);
        if (distance < nearest) {
            second = nearest;
            nearest = distance;
        } else {
            second = fmin(second, distance);
        }
    }
    output[index] = second - nearest;
}

int reflected_index(int index, const int size) {
    while (index < 0 || index >= size) {
        if (index < 0) index = -index - 1;
        if (index >= size) index = 2*size - index - 1;
    }
    return index;
}

__kernel void gaussian_axis(
    __global const float* source,
    __global float* output,
    __global const float* weights,
    const int radius,
    const int nx,
    const int ny,
    const int nz,
    const int axis
) {
    const int index = get_global_id(0);
    const int i = index / (ny*nz);
    const int j = (index / nz) % ny;
    const int k = index % nz;
    float value = 0.0f;
    for (int offset = -radius; offset <= radius; ++offset) {
        const int si = axis == 0 ? reflected_index(i+offset, nx) : i;
        const int sj = axis == 1 ? reflected_index(j+offset, ny) : j;
        const int sk = axis == 2 ? reflected_index(k+offset, nz) : k;
        value += weights[offset+radius] * source[(si*ny+sj)*nz+sk];
    }
    output[index] = value;
}
"""

