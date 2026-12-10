//! Parallel, topologically watertight Marching Cubes isosurface extractor.

use std::collections::HashMap;

use rayon::prelude::*;

use crate::marching_cubes_lut::{EDGE_TABLE, TRI_TABLE};

mod precise;
pub use precise::extract_precise_triangle_grid;

const PERTURBATION: f32 = 1.0e-7;
// Three i32 edge slots per grid point. Larger grids use the sparse path.
const INDEXED_GRID_POINT_LIMIT: usize = 1_000_000;

/// Indexed triangle mesh with smooth outward-pointing vertex normals.
#[derive(Clone, Debug, Default)]
pub struct IsosurfaceMesh {
    pub vertices: Vec<f32>,
    pub normals: Vec<f32>,
    pub faces: Vec<i32>,
}

// Distinct crossing edges must stay distinct after f32 rounding and the
// seven-decimal topology weld, even when a quantile lies on a sampled corner.
fn interpolate_edge_axis(start: f32, end: f32, t: f32) -> f32 {
    if start == end {
        return start;
    }
    let lo = start.min(end);
    let hi = start.max(end);
    let margin = (2.0 * f32::EPSILON * lo.abs().max(hi.abs()).max(1.0)).min((hi - lo) * 0.25);
    (start + t * (end - start)).clamp(lo + margin, hi - margin)
}

const CORNER_OFFSETS: [[usize; 3]; 8] = [
    [0, 0, 0],
    [1, 0, 0],
    [1, 1, 0],
    [0, 1, 0],
    [0, 0, 1],
    [1, 0, 1],
    [1, 1, 1],
    [0, 1, 1],
];

const EDGE_CORNERS: [(usize, usize); 12] = [
    (0, 1),
    (1, 2),
    (2, 3),
    (3, 0),
    (4, 5),
    (5, 6),
    (6, 7),
    (7, 4),
    (0, 4),
    (1, 5),
    (2, 6),
    (3, 7),
];

const EDGE_SLOTS: [(usize, usize, usize, usize); 12] = [
    (0, 0, 0, 0),
    (1, 0, 0, 1),
    (0, 1, 0, 0),
    (0, 0, 0, 1),
    (0, 0, 1, 0),
    (1, 0, 1, 1),
    (0, 1, 1, 0),
    (0, 0, 1, 1),
    (0, 0, 0, 2),
    (1, 0, 0, 2),
    (1, 1, 0, 2),
    (0, 1, 0, 2),
];

/// Map a local cube edge `0..12` at cell `(ix, iy, iz)` to its canonical global `(gx, gy, gz, axis)` key.
#[inline]
pub fn pack_grid_edge(ix: usize, iy: usize, iz: usize, local_edge: usize) -> u64 {
    let (dx, dy, dz, axis) = EDGE_SLOTS[local_edge];
    grid_edge_key(ix + dx, iy + dy, iz + dz, axis)
}

#[inline]
fn grid_edge_key(x: usize, y: usize, z: usize, axis: usize) -> u64 {
    ((x as u64) << 42) | ((y as u64) << 22) | ((z as u64) << 2) | axis as u64
}

#[inline]
fn shifted_value(value: f32, iso_level: f32) -> f32 {
    let shifted = value - iso_level;
    if shifted == 0.0 {
        PERTURBATION
    } else {
        shifted
    }
}

#[inline]
fn edge_fraction(first: f32, second: f32) -> f32 {
    let difference = first - second;
    if difference.abs() > 1.0e-12 {
        (first / difference).clamp(0.0, 1.0)
    } else {
        0.5
    }
}

struct Grid<'a> {
    axes: [&'a [f32]; 3],
    values: &'a [f32],
    iso_level: f32,
}

impl<'a> Grid<'a> {
    fn new(axes: [&'a [f32]; 3], values: &'a [f32], iso_level: f32) -> Result<Self, String> {
        let [nx, ny, nz] = axes.map(|axis| axis.len());
        if [nx, ny, nz].into_iter().any(|length| length < 2) {
            return Err("Axis coordinate arrays must contain at least two points.".to_string());
        }
        if nx.checked_mul(ny).and_then(|plane| plane.checked_mul(nz)) != Some(values.len()) {
            return Err("Scalar field length does not match grid dimensions.".to_string());
        }
        Ok(Self {
            axes,
            values,
            iso_level,
        })
    }
}

struct IndexedSurface {
    vertices: Vec<f32>,
    faces: Vec<i32>,
    edge_keys: Vec<u64>,
}

/// Index crossings once and look up triangle corners by their grid edge.
fn extract_indexed_grid(grid: &Grid<'_>, global_z_offset: Option<usize>) -> IndexedSurface {
    let [xs, ys, zs] = grid.axes;
    let ny = ys.len();
    let nz = zs.len();
    let plane_size = ny * nz;
    let offsets = [plane_size, nz, 1];
    let mut edge_indices = vec![[-1; 3]; grid.values.len()];
    let planes: Vec<_> = edge_indices
        .par_chunks_exact_mut(plane_size)
        .enumerate()
        .map(|(ix, plane)| {
            let mut vertices = Vec::new();
            let mut keys = Vec::new();
            for (local, indices) in plane.iter_mut().enumerate() {
                let iy = local / nz;
                let iz = local % nz;
                let point = [ix, iy, iz];
                let index = ix * plane_size + local;
                let first = shifted_value(grid.values[index], grid.iso_level);
                for (axis, (&offset, slot)) in offsets.iter().zip(indices).enumerate() {
                    let start = point[axis];
                    if start + 1 == grid.axes[axis].len() {
                        continue;
                    }
                    let second = shifted_value(grid.values[index + offset], grid.iso_level);
                    if (first < 0.0) == (second < 0.0) {
                        continue;
                    }
                    // Match the direction of the first incident cell in Z/X/Y traversal.
                    // Reversing an edge can round its interpolation differently.
                    let reversed = (axis == 0 && iy > 0) || (axis == 1 && ix == 0);
                    let [a, b] = if reversed {
                        [start + 1, start]
                    } else {
                        [start, start + 1]
                    };
                    let fraction = if reversed {
                        edge_fraction(second, first)
                    } else {
                        edge_fraction(first, second)
                    };
                    let axis_values = grid.axes[axis];
                    let mut vertex = [xs[ix], ys[iy], zs[iz]];
                    vertex[axis] = interpolate_edge_axis(axis_values[a], axis_values[b], fraction);
                    *slot = (vertices.len() / 3) as i32;
                    vertices.extend(vertex);
                    if let Some(z_offset) = global_z_offset {
                        keys.push(grid_edge_key(ix, iy, iz + z_offset, axis));
                    }
                }
            }
            (vertices, keys)
        })
        .collect();

    let vertex_values = planes.iter().map(|(vertices, _)| vertices.len()).sum();
    let mut vertices = Vec::with_capacity(vertex_values);
    let mut edge_keys = Vec::with_capacity(if global_z_offset.is_some() {
        vertex_values / 3
    } else {
        0
    });
    let mut plane_bases = Vec::with_capacity(xs.len());
    for (plane, mut keys) in planes {
        plane_bases.push((vertices.len() / 3) as i32);
        vertices.extend(plane);
        edge_keys.append(&mut keys);
    }

    let slabs: Vec<Vec<i32>> = (0..nz - 1)
        .into_par_iter()
        .map(|iz| {
            let mut faces = Vec::new();
            for ix in 0..xs.len() - 1 {
                for iy in 0..ny - 1 {
                    let index = ix * plane_size + iy * nz + iz;
                    let mut cube = 0;
                    for (corner, &[dx, dy, dz]) in CORNER_OFFSETS.iter().enumerate() {
                        let value = grid.values[index + dx * plane_size + dy * nz + dz];
                        if shifted_value(value, grid.iso_level) < 0.0 {
                            cube |= 1 << corner;
                        }
                    }
                    for &edge in &TRI_TABLE[cube] {
                        if edge < 0 {
                            break;
                        }
                        let (dx, dy, dz, axis) = EDGE_SLOTS[edge as usize];
                        let slot = edge_indices[index + dx * plane_size + dy * nz + dz][axis];
                        debug_assert!(slot >= 0);
                        faces.push(plane_bases[ix + dx] + slot);
                    }
                }
            }
            faces
        })
        .collect();
    drop(edge_indices);
    let mut faces = Vec::with_capacity(slabs.iter().map(Vec::len).sum());
    for slab in slabs {
        faces.extend(slab);
    }
    IndexedSurface {
        vertices,
        faces,
        edge_keys,
    }
}

/// Intermediate chunk output storing deduplicated vertices keyed by global grid edge IDs.
#[derive(Default)]
pub struct SlabPatch {
    pub edge_keys: Vec<u64>,
    pub vertices: Vec<[f32; 3]>,
    pub tri_edges: Vec<[u64; 3]>,
}

/// Extract isosurface triangles (`value <= iso_level` is solid) for a Z-slice of slabs.
///
/// `values` has shape `[xs.len(), ys.len(), zs_local.len()]` in row-major `(ix, iy, iz_local)` order,
/// where `iz_local = 0` corresponds to global Z index `global_z_offset`.
pub fn extract_slab_range(
    xs: &[f32],
    ys: &[f32],
    zs_local: &[f32],
    values: &[f32],
    iso_level: f32,
    global_z_offset: usize,
) -> Result<SlabPatch, String> {
    let grid = Grid::new([xs, ys, zs_local], values, iso_level)?;
    if values.len() <= INDEXED_GRID_POINT_LIMIT {
        let IndexedSurface {
            vertices,
            faces,
            edge_keys,
        } = extract_indexed_grid(&grid, Some(global_z_offset));
        let tri_edges = faces
            .chunks_exact(3)
            .map(|face| [face[0], face[1], face[2]].map(|index| edge_keys[index as usize]))
            .collect();
        drop(faces);
        let vertices = vertices
            .chunks_exact(3)
            .map(|point| [point[0], point[1], point[2]])
            .collect();
        return Ok(SlabPatch {
            edge_keys,
            vertices,
            tri_edges,
        });
    }
    Ok(extract_sparse_slab(&grid, global_z_offset))
}

fn extract_sparse_slab(grid: &Grid<'_>, global_z_offset: usize) -> SlabPatch {
    let [xs, ys, zs_local] = grid.axes;
    let values = grid.values;
    let iso_level = grid.iso_level;
    let nx = xs.len();
    let ny = ys.len();
    let nz = zs_local.len();

    let stride_x = ny * nz;
    let stride_y = nz;

    let per_slab: Vec<(Vec<(u64, [f32; 3])>, Vec<[u64; 3]>)> = (0..(nz - 1))
        .into_par_iter()
        .map(|iz| {
            let gz = global_z_offset + iz;
            let mut local_edges: HashMap<u64, [f32; 3]> = HashMap::new();
            let mut tris: Vec<[u64; 3]> = Vec::new();

            for ix in 0..(nx - 1) {
                for iy in 0..(ny - 1) {
                    let mut corner_vals = [0.0_f32; 8];
                    let mut cube_index = 0_usize;
                    for (corner, &[dx, dy, dz]) in CORNER_OFFSETS.iter().enumerate() {
                        let shifted = shifted_value(
                            values[(ix + dx) * stride_x + (iy + dy) * stride_y + (iz + dz)],
                            iso_level,
                        );
                        corner_vals[corner] = shifted;
                        if shifted < 0.0 {
                            cube_index |= 1 << corner;
                        }
                    }

                    let edge_mask = EDGE_TABLE[cube_index];
                    if edge_mask == 0 {
                        continue;
                    }

                    let mut cell_edge_keys = [0_u64; 12];
                    for edge in 0..12 {
                        if (edge_mask & (1 << edge)) == 0 {
                            continue;
                        }
                        let key = pack_grid_edge(ix, iy, gz, edge);
                        cell_edge_keys[edge] = key;
                        local_edges.entry(key).or_insert_with(|| {
                            let (c0, c1) = EDGE_CORNERS[edge];
                            let v0 = corner_vals[c0];
                            let v1 = corner_vals[c1];
                            let t = edge_fraction(v0, v1);
                            let [dx0, dy0, dz0] = CORNER_OFFSETS[c0];
                            let [dx1, dy1, dz1] = CORNER_OFFSETS[c1];
                            let p0 = [xs[ix + dx0], ys[iy + dy0], zs_local[iz + dz0]];
                            let p1 = [xs[ix + dx1], ys[iy + dy1], zs_local[iz + dz1]];
                            std::array::from_fn(|a| interpolate_edge_axis(p0[a], p1[a], t))
                        });
                    }

                    let row = &TRI_TABLE[cube_index];
                    let mut k = 0;
                    while k < 15 && row[k] >= 0 {
                        let e0 = cell_edge_keys[row[k] as usize];
                        let e1 = cell_edge_keys[row[k + 1] as usize];
                        let e2 = cell_edge_keys[row[k + 2] as usize];
                        tris.push([e0, e1, e2]);
                        k += 3;
                    }
                }
            }
            (local_edges.into_iter().collect(), tris)
        })
        .collect();

    let mut merged_map: HashMap<u64, [f32; 3]> = HashMap::new();
    let mut tri_edges = Vec::new();
    for (edges, tris) in per_slab {
        for (key, pos) in edges {
            merged_map.entry(key).or_insert(pos);
        }
        tri_edges.extend(tris);
    }

    let mut sorted_edges: Vec<(u64, [f32; 3])> = merged_map.into_iter().collect();
    sorted_edges.par_sort_unstable_by_key(|(key, _)| *key);

    let mut edge_keys = Vec::with_capacity(sorted_edges.len());
    let mut vertices = Vec::with_capacity(sorted_edges.len());
    for (key, pos) in sorted_edges {
        edge_keys.push(key);
        vertices.push(pos);
    }

    SlabPatch {
        edge_keys,
        vertices,
        tri_edges,
    }
}

/// Assemble one or more `SlabPatch` blocks into a welded `IsosurfaceMesh` with smooth normals.
pub fn assemble_patches(patches: Vec<SlabPatch>) -> IsosurfaceMesh {
    let (vertices, faces) = assemble_patch_triangles(patches);
    let normals = compute_vertex_normals(&vertices, &faces);
    IsosurfaceMesh {
        vertices,
        normals,
        faces,
    }
}

fn assemble_patch_triangles(patches: Vec<SlabPatch>) -> (Vec<f32>, Vec<i32>) {
    let mut global_map: HashMap<u64, [f32; 3]> = HashMap::new();
    let total_tris: usize = patches.iter().map(|patch| patch.tri_edges.len()).sum();
    for patch in &patches {
        for (&key, &pos) in patch.edge_keys.iter().zip(patch.vertices.iter()) {
            global_map.entry(key).or_insert(pos);
        }
    }

    let mut ordered: Vec<(u64, [f32; 3])> = global_map.into_iter().collect();
    ordered.par_sort_unstable_by_key(|(key, _)| *key);

    let mut key_to_index: HashMap<u64, i32> = HashMap::with_capacity(ordered.len());
    let mut vertices = Vec::with_capacity(ordered.len() * 3);
    for (idx, &(key, pos)) in ordered.iter().enumerate() {
        key_to_index.insert(key, idx as i32);
        vertices.extend_from_slice(&pos);
    }

    let mut faces = Vec::with_capacity(total_tris * 3);
    for patch in &patches {
        for &[e0, e1, e2] in &patch.tri_edges {
            let i0 = key_to_index[&e0];
            let i1 = key_to_index[&e1];
            let i2 = key_to_index[&e2];
            if i0 != i1 && i1 != i2 && i2 != i0 {
                faces.push(i0);
                faces.push(i1);
                faces.push(i2);
            }
        }
    }

    (vertices, faces)
}

/// Extract a complete isosurface in one pass over `[xs.len(), ys.len(), zs.len()]`.
pub fn extract_isosurface_grid(
    xs: &[f32],
    ys: &[f32],
    zs: &[f32],
    values: &[f32],
    iso_level: f32,
) -> Result<IsosurfaceMesh, String> {
    let (vertices, faces) = extract_triangle_grid(xs, ys, zs, values, iso_level)?;
    let normals = compute_vertex_normals(&vertices, &faces);
    Ok(IsosurfaceMesh {
        vertices,
        normals,
        faces,
    })
}

/// Extract positions and triangle indices for callers that compute their own normals.
pub fn extract_triangle_grid(
    xs: &[f32],
    ys: &[f32],
    zs: &[f32],
    values: &[f32],
    iso_level: f32,
) -> Result<(Vec<f32>, Vec<i32>), String> {
    let grid = Grid::new([xs, ys, zs], values, iso_level)?;
    if values.len() <= INDEXED_GRID_POINT_LIMIT {
        let IndexedSurface {
            vertices, faces, ..
        } = extract_indexed_grid(&grid, None);
        return Ok((vertices, faces));
    }
    let patch = extract_sparse_slab(&grid, 0);
    Ok(assemble_patch_triangles(vec![patch]))
}

/// Compute area-weighted smooth vertex normals.
pub fn compute_vertex_normals(vertices: &[f32], faces: &[i32]) -> Vec<f32> {
    let vertex_count = vertices.len() / 3;
    let mut accum = vec![0.0_f32; vertex_count * 3];

    for face in faces.chunks_exact(3) {
        let i0 = face[0] as usize * 3;
        let i1 = face[1] as usize * 3;
        let i2 = face[2] as usize * 3;

        let ax = vertices[i1] - vertices[i0];
        let ay = vertices[i1 + 1] - vertices[i0 + 1];
        let az = vertices[i1 + 2] - vertices[i0 + 2];

        let bx = vertices[i2] - vertices[i0];
        let by = vertices[i2 + 1] - vertices[i0 + 1];
        let bz = vertices[i2 + 2] - vertices[i0 + 2];

        let nx = ay * bz - az * by;
        let ny = az * bx - ax * bz;
        let nz = ax * by - ay * bx;

        for &idx in &[i0, i1, i2] {
            accum[idx] += nx;
            accum[idx + 1] += ny;
            accum[idx + 2] += nz;
        }
    }

    accum.par_chunks_exact_mut(3).for_each(|n| {
        let len = (n[0] * n[0] + n[1] * n[1] + n[2] * n[2]).sqrt();
        if len > 1.0e-12 {
            for value in n {
                *value /= len;
            }
        } else {
            n.copy_from_slice(&[0.0, 0.0, 1.0]);
        }
    });
    accum
}

/// Wrap axis coordinates with a tiny outer halo so `values <= iso` solids cap cleanly on domain faces.
pub fn build_capped_axis(length: f32, count: usize) -> Vec<f32> {
    let count = count.max(2);
    let step = length / ((count - 1) as f32);
    let halo = (step * 1.0e-3).max(1.0e-5);
    let mut axis = Vec::with_capacity(count + 2);
    axis.push(-halo);
    for i in 0..count {
        axis.push((i as f32) * step);
    }
    axis.push(length + halo);
    axis
}

#[cfg(test)]
mod tests {
    use super::{
        assemble_patches, build_capped_axis, extract_isosurface_grid, extract_slab_range,
        extract_sparse_slab, Grid,
    };
    use crate::mesh::analyze_topology;

    #[test]
    fn indexed_edges_match_sparse_order_and_interpolation() {
        let xs = [-1.0, -0.21, 0.13, 0.79, 1.1, 2.3];
        let ys = [0.1, 0.31, 0.44, 0.72, 0.9];
        let zs = [0.0, 0.17, 0.23, 0.81];
        let iso = 0.18;
        let field = (0..xs.len() * ys.len() * zs.len())
            .map(|index| {
                if index % 8 == 0 {
                    iso
                } else {
                    (index * 37 % 43) as f32 * 0.03 - 0.4
                }
            })
            .collect::<Vec<_>>();
        let grid = Grid::new([&xs, &ys, &zs], &field, iso).unwrap();

        let indexed = extract_slab_range(&xs, &ys, &zs, &field, iso, 19).unwrap();
        let sparse = extract_sparse_slab(&grid, 19);
        assert_eq!(indexed.edge_keys, sparse.edge_keys);
        assert_eq!(indexed.tri_edges, sparse.tri_edges);
        assert_eq!(
            indexed
                .vertices
                .iter()
                .map(|point| point.map(f32::to_bits))
                .collect::<Vec<_>>(),
            sparse
                .vertices
                .iter()
                .map(|point| point.map(f32::to_bits))
                .collect::<Vec<_>>()
        );

        let direct = extract_isosurface_grid(&xs, &ys, &zs, &field, iso).unwrap();
        let assembled = assemble_patches(vec![sparse]);
        assert_eq!(direct.vertices, assembled.vertices);
        assert_eq!(direct.faces, assembled.faces);
        assert_eq!(direct.normals, assembled.normals);
    }

    #[test]
    fn sphere_isosurface_is_watertight_and_manifold() {
        let n = 24;
        let xs = build_capped_axis(10.0, n);
        let ys = build_capped_axis(10.0, n);
        let zs = build_capped_axis(10.0, n);
        let nx = xs.len();
        let ny = ys.len();
        let nz = zs.len();
        let mut values = vec![1.0_f32; nx * ny * nz];
        for ix in 1..(nx - 1) {
            for iy in 1..(ny - 1) {
                for iz in 1..(nz - 1) {
                    let dx = xs[ix] - 5.0;
                    let dy = ys[iy] - 5.0;
                    let dz = zs[iz] - 5.0;
                    values[(ix * ny + iy) * nz + iz] = (dx * dx + dy * dy + dz * dz).sqrt() - 3.5;
                }
            }
        }
        let mesh = extract_isosurface_grid(&xs, &ys, &zs, &values, 0.0).unwrap();
        assert!(!mesh.faces.is_empty());
        let topo = analyze_topology(&mesh.vertices, &mesh.faces, 1.0e-6, 1.0e-6).unwrap();
        assert!(topo.is_watertight);
        assert!(topo.is_manifold);
        assert!(topo.has_volume);
    }
}
