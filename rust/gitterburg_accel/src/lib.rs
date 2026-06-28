use ndarray::{Array3, Ix3};
use numpy::{
    IntoPyArray, PyArray1, PyArray3, PyReadonlyArray1, PyReadonlyArrayDyn, PyUntypedArrayMethods,
};
use pyo3::prelude::*;
use rayon::prelude::*;

const AXIS_COUNT: usize = 3;
const TWO_PI: f32 = std::f32::consts::PI * 2.0;

#[pyfunction]
fn build_uniform_grid<'py>(
    py: Python<'py>,
    cell_size: PyReadonlyArray1<'py, f64>,
    dims: PyReadonlyArray1<'py, f64>,
    point_counts: PyReadonlyArray1<'py, i32>,
) -> PyResult<(
    &'py PyArray3<f32>,
    &'py PyArray3<f32>,
    &'py PyArray3<f32>,
    &'py PyArray3<f32>,
    &'py PyArray3<f32>,
    &'py PyArray3<f32>,
    &'py PyArray1<i32>,
)> {
    let cells = read_axis3(cell_size.as_slice()?)?;
    let dims = read_axis3(dims.as_slice()?)?;
    let counts = read_counts(point_counts.as_slice()?)?;
    let lengths = axis_lengths(cells, dims);
    let axes = build_axes(cells, lengths, counts);
    let grids = build_meshgrids(&axes, counts);
    Ok((
        grids.0.into_pyarray(py),
        grids.1.into_pyarray(py),
        grids.2.into_pyarray(py),
        grids.3.into_pyarray(py),
        grids.4.into_pyarray(py),
        grids.5.into_pyarray(py),
        vec![counts[0] as i32, counts[1] as i32, counts[2] as i32].into_pyarray(py),
    ))
}

#[pyfunction]
fn build_boundary_field<'py>(
    py: Python<'py>,
    real_x: PyReadonlyArrayDyn<'py, f32>,
    real_y: PyReadonlyArrayDyn<'py, f32>,
    real_z: PyReadonlyArrayDyn<'py, f32>,
    lengths: PyReadonlyArray1<'py, f64>,
    boundary_type: &str,
    radius_value: f64,
) -> PyResult<&'py PyArray3<f32>> {
    let shape = read_shape3(real_x.shape())?;
    let lens = read_axis3(lengths.as_slice()?)?;
    let arrays = (
        real_x
            .as_array()
            .into_dimensionality::<Ix3>()
            .map_err(|_| value_error("Expected a 3D X array."))?,
        real_y
            .as_array()
            .into_dimensionality::<Ix3>()
            .map_err(|_| value_error("Expected a 3D Y array."))?,
        real_z
            .as_array()
            .into_dimensionality::<Ix3>()
            .map_err(|_| value_error("Expected a 3D Z array."))?,
    );
    Ok(Array3::from_shape_fn(shape, |index| {
        boundary_value(
            arrays.0[index],
            arrays.1[index],
            arrays.2[index],
            lens,
            boundary_type,
            radius_value as f32,
        )
    })
    .into_pyarray(py))
}

#[pyfunction]
fn find_density_threshold(
    field_values: PyReadonlyArrayDyn<'_, f32>,
    mask: PyReadonlyArrayDyn<'_, bool>,
    density_pct: f64,
) -> PyResult<f32> {
    if density_pct <= 0.0 || density_pct >= 100.0 {
        return Err(value_error("Relative density must be between 0 and 100."));
    }
    let mut values = masked_abs_values(field_values, mask)?;
    if values.is_empty() {
        return Err(value_error("Boundary mask contains no valid voxels."));
    }
    let target = ((density_pct / 100.0) * values.len() as f64).ceil() as usize;
    let index = target.saturating_sub(1).min(values.len() - 1);
    let (_, value, _) = values.select_nth_unstable_by(index, compare_f32);
    Ok(*value)
}

#[pyfunction]
#[pyo3(signature = (
    field_values,
    thickness_array,
    thickness_scalar,
    mask,
    cell_size,
    dims,
    point_counts,
    faces,
    vertices,
    signed_field_override
))]
fn calculate_mesh_stats(
    field_values: PyReadonlyArrayDyn<'_, f32>,
    thickness_array: Option<PyReadonlyArrayDyn<'_, f32>>,
    thickness_scalar: Option<f64>,
    mask: PyReadonlyArrayDyn<'_, bool>,
    cell_size: PyReadonlyArray1<'_, f64>,
    dims: PyReadonlyArray1<'_, f64>,
    point_counts: PyReadonlyArray1<'_, i32>,
    faces: PyReadonlyArrayDyn<'_, i32>,
    vertices: PyReadonlyArrayDyn<'_, f32>,
    signed_field_override: Option<PyReadonlyArrayDyn<'_, f32>>,
) -> PyResult<(f64, f64, f64, f64)> {
    let counts = read_counts(point_counts.as_slice()?)?;
    let cells = read_axis3(cell_size.as_slice()?)?;
    let dims = read_axis3(dims.as_slice()?)?;
    let total_valid = count_valid(mask.as_array());
    let solid_count = count_solid_voxels(
        field_values,
        thickness_array,
        thickness_scalar,
        mask,
        signed_field_override,
    )?;
    let relative_density = density_value(solid_count, total_valid);
    let surface_area = surface_area_value(faces, vertices)?;
    Ok((
        relative_density,
        1.0 - relative_density,
        solid_volume(solid_count, cells, dims, counts),
        surface_area,
    ))
}

const MIN_GRADIENT: f32 = 1e-9;
const NEAR_SURFACE_PERCENTILE: f64 = 20.0;
const MIN_SURFACE_SAMPLES: usize = 16;

/// Robust median of the field-gradient magnitude near the implicit surface.
///
/// Single-pass equivalent of the NumPy fallback: derivatives are evaluated only
/// at masked voxels (using their in-grid neighbours), so no full-volume gradient
/// arrays are allocated. Returns ``None`` when no usable gradient exists, which
/// lets the caller fall back to its own estimate.
#[pyfunction]
#[pyo3(signature = (field_values, mask, ax, ay, az))]
fn surface_gradient_median(
    field_values: PyReadonlyArrayDyn<'_, f32>,
    mask: PyReadonlyArrayDyn<'_, bool>,
    ax: PyReadonlyArray1<'_, f32>,
    ay: PyReadonlyArray1<'_, f32>,
    az: PyReadonlyArray1<'_, f32>,
) -> PyResult<Option<f64>> {
    let field = field_values
        .as_array()
        .into_dimensionality::<Ix3>()
        .map_err(|_| value_error("Field values must be a 3D array."))?;
    let mask = mask
        .as_array()
        .into_dimensionality::<Ix3>()
        .map_err(|_| value_error("Mask must be a 3D array."))?;
    let (nx, ny, nz) = field.dim();
    if mask.dim() != (nx, ny, nz) {
        return Err(value_error("Field and mask shapes must match."));
    }
    let xs = ax.as_slice()?;
    let ys = ay.as_slice()?;
    let zs = az.as_slice()?;
    if xs.len() != nx || ys.len() != ny || zs.len() != nz {
        return Err(value_error("Axis lengths must match the field shape."));
    }
    if nx < 2 || ny < 2 || nz < 2 {
        return Ok(None);
    }

    let samples: Vec<(f32, f32)> = (0..nx)
        .into_par_iter()
        .flat_map_iter(|i| {
            let field = &field;
            let mask = &mask;
            (0..ny).flat_map(move |j| {
                (0..nz).filter_map(move |k| {
                    if !mask[[i, j, k]] {
                        return None;
                    }
                    let value = field[[i, j, k]];
                    if !value.is_finite() {
                        return None;
                    }
                    let gx = axis_derivative(field[[i.saturating_sub(1), j, k]], value, neighbor_hi(field, i, nx, |m| [m, j, k]), i, nx, xs);
                    let gy = axis_derivative(field[[i, j.saturating_sub(1), k]], value, neighbor_hi(field, j, ny, |m| [i, m, k]), j, ny, ys);
                    let gz = axis_derivative(field[[i, j, k.saturating_sub(1)]], value, neighbor_hi(field, k, nz, |m| [i, j, m]), k, nz, zs);
                    let magnitude = (gx * gx + gy * gy + gz * gz).sqrt();
                    if magnitude.is_finite() && magnitude > MIN_GRADIENT {
                        Some((value.abs(), magnitude))
                    } else {
                        None
                    }
                })
            })
        })
        .collect();

    Ok(robust_median(samples))
}

fn neighbor_hi<F>(field: &ndarray::ArrayView3<'_, f32>, index: usize, count: usize, locate: F) -> f32
where
    F: Fn(usize) -> [usize; AXIS_COUNT],
{
    let hi = if index + 1 < count { index + 1 } else { index };
    field[locate(hi)]
}

/// First-order (boundary) / non-uniform second-order (interior) derivative,
/// matching ``numpy.gradient(..., edge_order=1)`` with coordinate spacing.
fn axis_derivative(f_lo: f32, f_mid: f32, f_hi: f32, index: usize, count: usize, coords: &[f32]) -> f32 {
    if index == 0 {
        return (f_hi - f_mid) / (coords[1] - coords[0]);
    }
    if index == count - 1 {
        return (f_mid - f_lo) / (coords[count - 1] - coords[count - 2]);
    }
    let dx1 = coords[index] - coords[index - 1];
    let dx2 = coords[index + 1] - coords[index];
    let a = -dx2 / (dx1 * (dx1 + dx2));
    let b = (dx2 - dx1) / (dx1 * dx2);
    let c = dx1 / (dx2 * (dx1 + dx2));
    a * f_lo + b * f_mid + c * f_hi
}

fn robust_median(samples: Vec<(f32, f32)>) -> Option<f64> {
    if samples.is_empty() {
        return None;
    }
    let mut abs_values: Vec<f32> = samples.iter().map(|(value, _)| *value).collect();
    abs_values.sort_by(compare_f32);
    let limit = percentile_linear(&abs_values, NEAR_SURFACE_PERCENTILE).max(1e-6);

    let mut near: Vec<f32> = samples
        .iter()
        .filter_map(|(value, grad)| (*value <= limit).then_some(*grad))
        .collect();
    if near.len() < MIN_SURFACE_SAMPLES {
        near = samples.iter().map(|(_, grad)| *grad).collect();
    }
    near.sort_by(compare_f32);
    let robust = percentile_linear(&near, 50.0);
    if robust.is_finite() && robust > MIN_GRADIENT as f64 {
        Some(robust)
    } else {
        None
    }
}

/// Linear-interpolated percentile over a pre-sorted slice (NumPy default).
fn percentile_linear(sorted: &[f32], q: f64) -> f64 {
    let n = sorted.len();
    if n == 0 {
        return 0.0;
    }
    if n == 1 {
        return sorted[0] as f64;
    }
    let rank = q / 100.0 * (n - 1) as f64;
    let lower = rank.floor() as usize;
    let upper = rank.ceil() as usize;
    let frac = rank - lower as f64;
    let lo = sorted[lower] as f64;
    let hi = sorted[upper] as f64;
    lo + (hi - lo) * frac
}

#[pymodule]
fn gitterburg_accel(_py: Python<'_>, module: &PyModule) -> PyResult<()> {
    module.add_function(wrap_pyfunction!(build_uniform_grid, module)?)?;
    module.add_function(wrap_pyfunction!(build_boundary_field, module)?)?;
    module.add_function(wrap_pyfunction!(find_density_threshold, module)?)?;
    module.add_function(wrap_pyfunction!(calculate_mesh_stats, module)?)?;
    module.add_function(wrap_pyfunction!(surface_gradient_median, module)?)?;
    Ok(())
}

fn read_axis3(values: &[f64]) -> PyResult<[f32; AXIS_COUNT]> {
    if values.len() != AXIS_COUNT {
        return Err(value_error("Expected three axis values."));
    }
    Ok([values[0] as f32, values[1] as f32, values[2] as f32])
}

fn read_counts(values: &[i32]) -> PyResult<[usize; AXIS_COUNT]> {
    if values.len() != AXIS_COUNT {
        return Err(value_error("Expected three point counts."));
    }
    Ok([
        valid_count(values[0])?,
        valid_count(values[1])?,
        valid_count(values[2])?,
    ])
}

fn read_shape3(shape: &[usize]) -> PyResult<(usize, usize, usize)> {
    if shape.len() != AXIS_COUNT {
        return Err(value_error("Expected a 3D array."));
    }
    Ok((shape[0], shape[1], shape[2]))
}

fn valid_count(value: i32) -> PyResult<usize> {
    if value < 2 {
        return Err(value_error("Point counts must be at least two."));
    }
    Ok(value as usize)
}

fn axis_lengths(cells: [f32; AXIS_COUNT], dims: [f32; AXIS_COUNT]) -> [f32; AXIS_COUNT] {
    [cells[0] * dims[0], cells[1] * dims[1], cells[2] * dims[2]]
}

fn build_axes(
    cells: [f32; AXIS_COUNT],
    lengths: [f32; AXIS_COUNT],
    counts: [usize; AXIS_COUNT],
) -> ([Vec<f32>; AXIS_COUNT], [Vec<f32>; AXIS_COUNT]) {
    let real = [
        linspace(lengths[0], counts[0]),
        linspace(lengths[1], counts[1]),
        linspace(lengths[2], counts[2]),
    ];
    let phase = [
        phase_axis(&real[0], cells[0]),
        phase_axis(&real[1], cells[1]),
        phase_axis(&real[2], cells[2]),
    ];
    (phase, real)
}

fn linspace(length: f32, count: usize) -> Vec<f32> {
    let step = length / ((count - 1) as f32);
    (0..count).map(|index| step * (index as f32)).collect()
}

fn phase_axis(axis: &[f32], cell: f32) -> Vec<f32> {
    axis.iter().map(|value| TWO_PI * *value / cell).collect()
}

fn build_meshgrids(
    axes: &([Vec<f32>; AXIS_COUNT], [Vec<f32>; AXIS_COUNT]),
    counts: [usize; AXIS_COUNT],
) -> (
    Array3<f32>,
    Array3<f32>,
    Array3<f32>,
    Array3<f32>,
    Array3<f32>,
    Array3<f32>,
) {
    let shape = (counts[0], counts[1], counts[2]);
    (
        Array3::from_shape_fn(shape, |(i, _, _)| axes.0[0][i]),
        Array3::from_shape_fn(shape, |(_, j, _)| axes.0[1][j]),
        Array3::from_shape_fn(shape, |(_, _, k)| axes.0[2][k]),
        Array3::from_shape_fn(shape, |(i, _, _)| axes.1[0][i]),
        Array3::from_shape_fn(shape, |(_, j, _)| axes.1[1][j]),
        Array3::from_shape_fn(shape, |(_, _, k)| axes.1[2][k]),
    )
}

fn boundary_value(
    x: f32,
    y: f32,
    z: f32,
    lengths: [f32; AXIS_COUNT],
    boundary_type: &str,
    radius: f32,
) -> f32 {
    let center = [lengths[0] / 2.0, lengths[1] / 2.0, lengths[2] / 2.0];
    if boundary_type == "Cylindrical" {
        let r = if radius > 0.0 {
            radius
        } else {
            lengths[0].min(lengths[1]) / 2.0
        };
        return ((x - center[0]).powi(2) + (y - center[1]).powi(2)).sqrt() - r;
    }
    if boundary_type == "Spherical" {
        let r = if radius > 0.0 {
            radius
        } else {
            lengths[0].min(lengths[1]).min(lengths[2]) / 2.0
        };
        return ((x - center[0]).powi(2) + (y - center[1]).powi(2) + (z - center[2]).powi(2))
            .sqrt()
            - r;
    }
    -1.0
}

fn masked_abs_values(
    field_values: PyReadonlyArrayDyn<'_, f32>,
    mask: PyReadonlyArrayDyn<'_, bool>,
) -> PyResult<Vec<f32>> {
    same_len(field_values.len(), mask.len())?;
    Ok(field_values
        .as_array()
        .iter()
        .zip(mask.as_array().iter())
        .filter_map(|(value, inside)| inside.then_some(value.abs()))
        .collect())
}

fn compare_f32(left: &f32, right: &f32) -> std::cmp::Ordering {
    left.partial_cmp(right).unwrap_or(std::cmp::Ordering::Equal)
}

fn count_valid(mask: ndarray::ArrayViewD<'_, bool>) -> usize {
    mask.iter().filter(|inside| **inside).count()
}

fn count_solid_voxels(
    field_values: PyReadonlyArrayDyn<'_, f32>,
    thickness_array: Option<PyReadonlyArrayDyn<'_, f32>>,
    thickness_scalar: Option<f64>,
    mask: PyReadonlyArrayDyn<'_, bool>,
    signed_field_override: Option<PyReadonlyArrayDyn<'_, f32>>,
) -> PyResult<usize> {
    same_len(field_values.len(), mask.len())?;
    if let Some(signed_field) = signed_field_override {
        return count_signed_solid(signed_field, mask);
    }
    match thickness_array {
        Some(thickness) => count_array_thickness_solid(field_values, thickness, mask),
        None => {
            count_scalar_thickness_solid(field_values, thickness_scalar.unwrap_or(0.0) as f32, mask)
        }
    }
}

fn count_signed_solid(
    signed_field: PyReadonlyArrayDyn<'_, f32>,
    mask: PyReadonlyArrayDyn<'_, bool>,
) -> PyResult<usize> {
    same_len(signed_field.len(), mask.len())?;
    Ok(signed_field
        .as_array()
        .iter()
        .zip(mask.as_array().iter())
        .filter(|(value, inside)| **inside && **value <= 0.0)
        .count())
}

fn count_array_thickness_solid(
    field_values: PyReadonlyArrayDyn<'_, f32>,
    thickness: PyReadonlyArrayDyn<'_, f32>,
    mask: PyReadonlyArrayDyn<'_, bool>,
) -> PyResult<usize> {
    same_len(field_values.len(), thickness.len())?;
    Ok(field_values
        .as_array()
        .iter()
        .zip(thickness.as_array().iter())
        .zip(mask.as_array().iter())
        .filter(|((value, limit), inside)| **inside && value.abs() <= **limit)
        .count())
}

fn count_scalar_thickness_solid(
    field_values: PyReadonlyArrayDyn<'_, f32>,
    thickness: f32,
    mask: PyReadonlyArrayDyn<'_, bool>,
) -> PyResult<usize> {
    Ok(field_values
        .as_array()
        .iter()
        .zip(mask.as_array().iter())
        .filter(|(value, inside)| **inside && value.abs() <= thickness)
        .count())
}

fn density_value(solid_count: usize, total_valid: usize) -> f64 {
    if total_valid == 0 {
        0.0
    } else {
        solid_count as f64 / total_valid as f64
    }
}

fn solid_volume(
    solid_count: usize,
    cells: [f32; AXIS_COUNT],
    dims: [f32; AXIS_COUNT],
    counts: [usize; AXIS_COUNT],
) -> f64 {
    let voxel = (cells[0] * dims[0] / counts[0] as f32)
        * (cells[1] * dims[1] / counts[1] as f32)
        * (cells[2] * dims[2] / counts[2] as f32);
    solid_count as f64 * voxel as f64
}

fn surface_area_value(
    faces: PyReadonlyArrayDyn<'_, i32>,
    vertices: PyReadonlyArrayDyn<'_, f32>,
) -> PyResult<f64> {
    let faces = faces.as_slice()?;
    let vertices = vertices.as_slice()?;
    Ok(faces
        .par_chunks_exact(3)
        .map(|face| triangle_area(face, vertices))
        .sum())
}

fn triangle_area(face: &[i32], vertices: &[f32]) -> f64 {
    let a = vertex(face[0], vertices);
    let b = vertex(face[1], vertices);
    let c = vertex(face[2], vertices);
    let edge_a = [b[0] - a[0], b[1] - a[1], b[2] - a[2]];
    let edge_b = [c[0] - a[0], c[1] - a[1], c[2] - a[2]];
    let cross = cross(edge_a, edge_b);
    (0.5 * (cross[0].powi(2) + cross[1].powi(2) + cross[2].powi(2)).sqrt()) as f64
}

fn vertex(index: i32, vertices: &[f32]) -> [f32; AXIS_COUNT] {
    let start = index as usize * AXIS_COUNT;
    [vertices[start], vertices[start + 1], vertices[start + 2]]
}

fn cross(a: [f32; AXIS_COUNT], b: [f32; AXIS_COUNT]) -> [f32; AXIS_COUNT] {
    [
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    ]
}

fn same_len(left: usize, right: usize) -> PyResult<()> {
    if left != right {
        return Err(value_error("Array sizes must match."));
    }
    Ok(())
}

fn value_error(message: &str) -> PyErr {
    pyo3::exceptions::PyValueError::new_err(message.to_string())
}
