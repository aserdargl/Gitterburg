CUDA_CLASSIC_MARCHING_KERNEL = r"""
__constant__ int DX[8] = {0,1,1,0,0,1,1,0};
__constant__ int DY[8] = {0,0,1,1,0,0,1,1};
__constant__ int DZ[8] = {0,0,0,0,1,1,1,1};
__constant__ int EDGE_A[12] = {0,1,2,3,4,5,6,7,0,1,2,3};
__constant__ int EDGE_B[12] = {1,2,3,0,5,6,7,4,4,5,6,7};

__device__ long long at(int i, int j, int k, int ny, int nz) {
    return ((long long)i * ny + j) * nz + k;
}

__device__ int cube_case(
    const float* field, int i, int j, int k, int ny, int nz
) {
    int value = 0;
    for (int corner = 0; corner < 8; ++corner) {
        const long long index = at(
            i + DX[corner], j + DY[corner], k + DZ[corner], ny, nz
        );
        value |= (field[index] > 0.0f) << corner;
    }
    return value;
}

extern "C" __global__
void count_marching_triangles(
    const float* field, const signed char* table, int* counts,
    int nx, int ny, int nz
) {
    const int cube = blockDim.x * blockIdx.x + threadIdx.x;
    const int cy = ny - 1, cz = nz - 1;
    if (cube >= (nx - 1) * cy * cz) return;
    const int i = cube / (cy * cz);
    const int j = (cube / cz) % cy;
    const int k = cube % cz;
    const int row = 16 * cube_case(field, i, j, k, ny, nz);
    int entries = 0;
    while (entries < 16 && table[row + entries] >= 0) ++entries;
    counts[cube] = entries / 3;
}

extern "C" __global__
void mark_active_edges(
    const float* field, unsigned char* flags, int nx, int ny, int nz
) {
    const long long point = (long long)blockDim.x * blockIdx.x + threadIdx.x;
    const long long point_count = (long long)nx * ny * nz;
    if (point >= point_count) return;
    const int i = point / (ny * nz);
    const int j = (point / nz) % ny;
    const int k = point % nz;
    const bool sign = field[point] > 0.0f;
    flags[3*point] = i+1 < nx && sign != (field[at(i+1,j,k,ny,nz)] > 0.0f);
    flags[3*point+1] = j+1 < ny && sign != (field[at(i,j+1,k,ny,nz)] > 0.0f);
    flags[3*point+2] = k+1 < nz && sign != (field[at(i,j,k+1,ny,nz)] > 0.0f);
}

extern "C" __global__
void generate_active_vertices(
    const float* field, const unsigned char* flags, const long long* offsets,
    float* vertices, int nx, int ny, int nz,
    float ox, float oy, float oz, float sx, float sy, float sz
) {
    const long long edge = (long long)blockDim.x * blockIdx.x + threadIdx.x;
    const long long edge_count = 3LL * nx * ny * nz;
    if (edge >= edge_count || !flags[edge]) return;
    const long long point = edge / 3;
    const int axis = edge % 3;
    const int i = point / (ny * nz);
    const int j = (point / nz) % ny;
    const int k = point % nz;
    const long long neighbor = axis == 0 ? at(i+1,j,k,ny,nz)
        : (axis == 1 ? at(i,j+1,k,ny,nz) : at(i,j,k+1,ny,nz));
    const float denominator = field[point] - field[neighbor];
    const float t = fabsf(denominator) > 1.0e-20f
        ? field[point] / denominator : 0.5f;
    const long long target = 3LL * offsets[edge];
    vertices[target] = ox + sx * (i + (axis == 0 ? t : 0.0f));
    vertices[target+1] = oy + sy * (j + (axis == 1 ? t : 0.0f));
    vertices[target+2] = oz + sz * (k + (axis == 2 ? t : 0.0f));
}

__device__ long long edge_slot(
    int edge, int i, int j, int k, int ny, int nz
) {
    const int a = EDGE_A[edge], b = EDGE_B[edge];
    const int li = i + min(DX[a], DX[b]);
    const int lj = j + min(DY[a], DY[b]);
    const int lk = k + min(DZ[a], DZ[b]);
    const int axis = DX[a] != DX[b] ? 0 : (DY[a] != DY[b] ? 1 : 2);
    return 3LL * at(li, lj, lk, ny, nz) + axis;
}

extern "C" __global__
void generate_marching_triangles(
    const float* field, const signed char* table,
    const long long* triangle_offsets, const long long* edge_offsets,
    int* faces, int nx, int ny, int nz
) {
    const int cube = blockDim.x * blockIdx.x + threadIdx.x;
    const int cy = ny - 1, cz = nz - 1;
    if (cube >= (nx - 1) * cy * cz) return;
    const int i = cube / (cy * cz);
    const int j = (cube / cz) % cy;
    const int k = cube % cz;
    const int row = 16 * cube_case(field, i, j, k, ny, nz);
    const long long first = 3LL * triangle_offsets[cube];
    for (int entry = 0; entry < 16 && table[row + entry] >= 0; ++entry) {
        const long long slot = edge_slot(table[row + entry], i,j,k,ny,nz);
        faces[first + entry] = (int)edge_offsets[slot];
    }
}
"""

