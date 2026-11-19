from services.tpms_kernel_catalog import TPMS_NODAL_KERNEL_CASES


CUDA_TPMS_KERNEL_NAME = "evaluate_tpms"

CUDA_TPMS_KERNEL = r"""
extern "C" __global__
void evaluate_tpms(
    const float* x, const float* y, const float* z,
    float* output, const int nx, const int ny, const int nz,
    const int structure
) {
    const int index = blockDim.x * blockIdx.x + threadIdx.x;
    const int size = nx * ny * nz;
    if (index >= size) return;
    const int i = index / (ny * nz);
    const int j = (index / nz) % ny;
    const int k = index % nz;
    const float xv = x[i], yv = y[j], zv = z[k];
    const float sx = sinf(xv), sy = sinf(yv), sz = sinf(zv);
    const float cx = cosf(xv), cy = cosf(yv), cz = cosf(zv);
    const float s2x = sinf(2.0f*xv), s2y = sinf(2.0f*yv), s2z = sinf(2.0f*zv);
    const float c2x = cosf(2.0f*xv), c2y = cosf(2.0f*yv), c2z = cosf(2.0f*zv);
    const float g = sx*cy + sy*cz + sz*cx;
    float value = g;
    switch (structure) {
        case 1: value = cx + cy + cz; break;
        case 2: value = cx*cy*cz - sx*sy*sz; break;
        case 3: value = sx*sy*sz + sx*cy*cz + cx*sy*cz + cx*cy*sz; break;
        case 4: value = 3.0f*(cx+cy+cz) + 4.0f*cx*cy*cz; break;
        case 5: value = sx*s2y*cz + s2x*cy*sz + cx*sy*s2z
            - c2x*c2y - c2x*c2z - c2y*c2z + 0.3f; break;
        case 6: value = 2.0f*(cx*cy + cy*cz + cz*cx) - c2x-c2y-c2z; break;
        case 7: value = 4.0f*cx*cy*cz - c2x*c2y-c2y*c2z-c2z*c2x; break;
        case 8: value = 2.0f*cx*cy*cz + s2x*sy + s2y*sz + s2z*sx; break;
        case 9: value = c2x*sy*cz + cx*c2y*sz + sx*cy*c2z; break;
        case 10: value = cx*cy*cz + sx*sy*sz + s2x*sy + cx*s2y
            + sx*s2z + s2x*cz + s2y*sz + cy*s2z; break;
        case 11: value = 1.1f*(s2x*cy*sz + s2y*cz*sx + s2z*cx*sy)
            - 0.2f*(c2x*c2y + c2y*c2z + c2z*c2x)
            - 0.4f*(c2x+c2y+c2z); break;
        case 12: value = cx+cy+cz - 0.5f*(cx*cy + cy*cz + cz*cx); break;
        case 13: value = g - 0.2f*(c2x+c2y+c2z); break;
        case 14: value = g + 0.3f*(c2x*c2y + c2y*c2z + c2z*c2x); break;
        case 15: value = cx*cy + cy*cz + cz*cx + 0.5f*(cx+cy+cz); break;
        case 16: value = 4.0f*(cx*cy + cy*cz + cz*cx) - 3.0f*cx*cy*cz; break;
        case 17: value = cx+cy+cz + cx*cy + cy*cz + cz*cx; break;
        case 18: value = 0.5f*(cx+cy+cz) + cx*cy*cz; break;
""" + TPMS_NODAL_KERNEL_CASES + """
    }
    output[index] = value;
}
"""

