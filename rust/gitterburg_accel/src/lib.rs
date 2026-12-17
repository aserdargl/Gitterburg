use ndarray::{Array2, Array3, Ix3};
use numpy::{
    IntoPyArray, PyArray1, PyArray2, PyArray3, PyReadonlyArray1, PyReadonlyArray2,
    PyReadonlyArrayDyn, PyUntypedArrayMethods,
};
use pyo3::prelude::*;
use rayon::prelude::*;

mod advanced_voronoi;
mod lattice;
mod mesh;
mod research_lattice;
mod surface_stats;
mod tpms;
mod tpms_morph;
mod morph_grid;
mod topology;

use surface_stats::{surface_area_value, MeshVertices};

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

/// Evaluate one supported TPMS field on contiguous phase-space grids.
#[pyfunction]
fn evaluate_tpms_field<'py>(
    py: Python<'py>,
    name: &str,
    x_grid: PyReadonlyArrayDyn<'py, f32>,
    y_grid: PyReadonlyArrayDyn<'py, f32>,
    z_grid: PyReadonlyArrayDyn<'py, f32>,
) -> PyResult<&'py PyArray3<f32>> {
    let shape = matching_field_shape(&x_grid, &y_grid, &z_grid)?;
    let (x, y, z) = (x_grid.as_slice()?, y_grid.as_slice()?, z_grid.as_slice()?);
    let values = py
        .allow_threads(|| tpms::evaluate_field(name, x, y, z))
        .ok_or_else(|| value_error("Unsupported TPMS field."))?;
    Ok(field_array(shape, values, "TPMS")?.into_pyarray(py))
}

/// Evaluate one supported strut-lattice field on contiguous phase-space grids.
#[pyfunction]
fn evaluate_lattice_field<'py>(
    py: Python<'py>,
    name: &str,
    x_grid: PyReadonlyArrayDyn<'py, f32>,
    y_grid: PyReadonlyArrayDyn<'py, f32>,
    z_grid: PyReadonlyArrayDyn<'py, f32>,
) -> PyResult<&'py PyArray3<f32>> {
    let shape = matching_field_shape(&x_grid, &y_grid, &z_grid)?;
    let (x, y, z) = (x_grid.as_slice()?, y_grid.as_slice()?, z_grid.as_slice()?);
    let values = py
        .allow_threads(|| lattice::evaluate_field(name, x, y, z))
        .ok_or_else(|| value_error("Unsupported lattice field."))?;
    Ok(field_array(shape, values, "Lattice")?.into_pyarray(py))
}

/// Evaluate an exact weighted power-distance Voronoi field.
#[pyfunction]
fn evaluate_weighted_voronoi_field<'py>(
    py: Python<'py>,
    points: PyReadonlyArray2<'py, f32>,
    seeds: PyReadonlyArray2<'py, f32>,
    weights: PyReadonlyArray1<'py, f32>,
) -> PyResult<&'py PyArray1<f32>> {
    let point_values = points.as_slice()?;
    let seed_values = seeds.as_slice()?;
    let weight_values = weights.as_slice()?;
    let values = py.allow_threads(|| {
        advanced_voronoi::evaluate_field(point_values, seed_values, weight_values)
            .map_err(|message| value_error(&message))
    })?;
    Ok(values.into_pyarray(py))
}

/// Build a Cartesian density-gradient threshold field from normalized axes.
#[pyfunction]
fn build_cartesian_gradient_field<'py>(
    py: Python<'py>,
    x_normalized: PyReadonlyArray1<'py, f32>,
    y_normalized: PyReadonlyArray1<'py, f32>,
    z_normalized: PyReadonlyArray1<'py, f32>,
    start_thresholds: PyReadonlyArray1<'py, f32>,
    middle_thresholds: PyReadonlyArray1<'py, f32>,
    end_thresholds: PyReadonlyArray1<'py, f32>,
    active_axes: PyReadonlyArray1<'py, bool>,
) -> PyResult<&'py PyArray3<f32>> {
    let axes = [
        x_normalized.as_slice()?,
        y_normalized.as_slice()?,
        z_normalized.as_slice()?,
    ];
    let starts = read_axis_f32(start_thresholds.as_slice()?)?;
    let middles = read_axis_f32(middle_thresholds.as_slice()?)?;
    let ends = read_axis_f32(end_thresholds.as_slice()?)?;
    let active = read_axis_bool(active_axes.as_slice()?)?;
    let shape = (axes[0].len(), axes[1].len(), axes[2].len());
    let values = cartesian_gradient_values(axes, starts, middles, ends, active);
    Ok(Array3::from_shape_vec(shape, values)
        .map_err(|_| value_error("Gradient field shape is invalid."))?
        .into_pyarray(py))
}

/// Build signed Cartesian Gradient values without materializing a threshold volume.
#[pyfunction]
fn build_cartesian_gradient_signed_field<'py>(
    py: Python<'py>,
    field_values: PyReadonlyArrayDyn<'py, f32>,
    boundary_field: PyReadonlyArrayDyn<'py, f32>,
    x_normalized: PyReadonlyArray1<'py, f32>,
    y_normalized: PyReadonlyArray1<'py, f32>,
    z_normalized: PyReadonlyArray1<'py, f32>,
    start_thresholds: PyReadonlyArray1<'py, f32>,
    middle_thresholds: PyReadonlyArray1<'py, f32>,
    end_thresholds: PyReadonlyArray1<'py, f32>,
    active_axes: PyReadonlyArray1<'py, bool>,
    morphology: &str,
    phase: &str,
) -> PyResult<&'py PyArray3<f32>> {
    let shape = read_shape3(field_values.shape())?;
    same_shape(field_values.shape(), boundary_field.shape())?;
    let axes = [
        x_normalized.as_slice()?,
        y_normalized.as_slice()?,
        z_normalized.as_slice()?,
    ];
    validate_gradient_axes(shape, axes)?;
    let starts = read_axis_f32(start_thresholds.as_slice()?)?;
    let middles = read_axis_f32(middle_thresholds.as_slice()?)?;
    let ends = read_axis_f32(end_thresholds.as_slice()?)?;
    let active = read_axis_bool(active_axes.as_slice()?)?;
    let field = field_values.as_slice()?;
    let boundary = boundary_field.as_slice()?;
    let values = py.allow_threads(|| {
        cartesian_gradient_signed_values(
            field, boundary, axes, starts, middles, ends, active, morphology, phase,
        )
    });
    Ok(Array3::from_shape_vec(shape, values)
        .map_err(|_| value_error("Gradient signed-field shape is invalid."))?
        .into_pyarray(py))
}

/// Subdivide selected triangle faces while sharing edge midpoints.
#[pyfunction]
fn subdivide_triangles<'py>(
    py: Python<'py>,
    vertices: PyReadonlyArray2<'py, f32>,
    faces: PyReadonlyArray2<'py, i32>,
    selected_faces: PyReadonlyArray1<'py, i64>,
) -> PyResult<(&'py PyArray2<f32>, &'py PyArray2<i32>, &'py PyArray1<i64>)> {
    let result = mesh::subdivide_triangles(
        vertices.as_slice()?,
        faces.as_slice()?,
        selected_faces.as_slice()?,
    )
    .map_err(|message| value_error(&message))?;
    Ok((
        vertex_array(result.0)?.into_pyarray(py),
        face_array(result.1)?.into_pyarray(py),
        result.2.into_pyarray(py),
    ))
}

/// Select edge-connected faces whose adjacent normals meet a dot threshold.
#[pyfunction]
fn select_smooth_faces<'py>(
    py: Python<'py>,
    faces: PyReadonlyArray2<'py, i32>,
    normals: PyReadonlyArray2<'py, f64>,
    seed: i64,
    minimum_dot: f64,
) -> PyResult<&'py PyArray1<i64>> {
    let selected =
        mesh::select_smooth_faces(faces.as_slice()?, normals.as_slice()?, seed, minimum_dot)
            .map_err(|message| value_error(&message))?;
    Ok(selected.into_pyarray(py))
}

/// Crop one partition mesh to its owned cell bounds.
#[pyfunction]
fn crop_partition_surface<'py>(
    py: Python<'py>,
    vertices: PyReadonlyArray2<'py, f32>,
    faces: PyReadonlyArray2<'py, i32>,
    lower: PyReadonlyArray1<'py, f32>,
    upper: PyReadonlyArray1<'py, f32>,
    lower_active: PyReadonlyArray1<'py, bool>,
    upper_active: PyReadonlyArray1<'py, bool>,
) -> PyResult<(&'py PyArray2<f32>, &'py PyArray2<i32>)> {
    let result = mesh::crop_partition_surface(
        vertices.as_slice()?,
        faces.as_slice()?,
        read_axis_f32(lower.as_slice()?)?,
        read_axis_f32(upper.as_slice()?)?,
        read_axis_bool(lower_active.as_slice()?)?,
        read_axis_bool(upper_active.as_slice()?)?,
    )
    .map_err(|message| value_error(&message))?;
    Ok((
        vertex_array(result.0)?.into_pyarray(py),
        face_array(result.1)?.into_pyarray(py),
    ))
}

fn cartesian_gradient_values(
    axes: [&[f32]; AXIS_COUNT],
    starts: [f32; AXIS_COUNT],
    middles: [f32; AXIS_COUNT],
    ends: [f32; AXIS_COUNT],
    active: [bool; AXIS_COUNT],
) -> Vec<f32> {
    let ny = axes[1].len();
    let nz = axes[2].len();
    let count = axes[0].len() * ny * nz;
    let active_count = active.iter().filter(|enabled| **enabled).count();
    (0..count)
        .into_par_iter()
        .map(|index| {
            gradient_value(
                index,
                ny,
                nz,
                axes,
                starts,
                middles,
                ends,
                active,
                active_count,
            )
        })
        .collect()
}

fn gradient_value(
    index: usize,
    ny: usize,
    nz: usize,
    axes: [&[f32]; AXIS_COUNT],
    starts: [f32; AXIS_COUNT],
    middles: [f32; AXIS_COUNT],
    ends: [f32; AXIS_COUNT],
    active: [bool; AXIS_COUNT],
    active_count: usize,
) -> f32 {
    if active_count == 0 {
        return starts[0];
    }
    let coordinates = [index / (ny * nz), (index / nz) % ny, index % nz];
    let total: f32 = (0..AXIS_COUNT)
        .filter(|axis| active[*axis])
        .map(|axis| {
            piecewise_gradient(
                axes[axis][coordinates[axis]],
                starts[axis],
                middles[axis],
                ends[axis],
            )
        })
        .sum();
    total / active_count as f32
}

fn piecewise_gradient(position: f32, start: f32, middle: f32, end: f32) -> f32 {
    if position <= 0.5 {
        start + (middle - start) * position * 2.0
    } else {
        middle + (end - middle) * (position - 0.5) * 2.0
    }
}

fn cartesian_gradient_signed_values(
    field: &[f32],
    boundary: &[f32],
    axes: [&[f32]; AXIS_COUNT],
    starts: [f32; AXIS_COUNT],
    middles: [f32; AXIS_COUNT],
    ends: [f32; AXIS_COUNT],
    active: [bool; AXIS_COUNT],
    morphology: &str,
    phase: &str,
) -> Vec<f32> {
    let ny = axes[1].len();
    let nz = axes[2].len();
    let active_count = active.iter().filter(|enabled| **enabled).count();
    field
        .par_iter()
        .zip(boundary.par_iter())
        .enumerate()
        .map(|(index, (value, limit))| {
            let threshold = gradient_value(
                index,
                ny,
                nz,
                axes,
                starts,
                middles,
                ends,
                active,
                active_count,
            );
            signed_gradient_value(*value, threshold, *limit, morphology, phase)
        })
        .collect()
}

fn signed_gradient_value(
    field: f32,
    threshold: f32,
    boundary: f32,
    morphology: &str,
    phase: &str,
) -> f32 {
    let signed = if morphology == "Sheet" {
        field.abs() - threshold
    } else if phase == "Phase B" {
        threshold - field
    } else {
        field - threshold
    };
    signed.max(boundary)
}

fn validate_gradient_axes(
    shape: (usize, usize, usize),
    axes: [&[f32]; AXIS_COUNT],
) -> PyResult<()> {
    if (axes[0].len(), axes[1].len(), axes[2].len()) != shape {
        return Err(value_error("Gradient axis lengths must match field shape."));
    }
    Ok(())
}

/// Merge coincident mesh vertices and reindex triangle faces.
#[pyfunction]
fn weld_vertices<'py>(
    py: Python<'py>,
    vertices: PyReadonlyArray2<'py, f32>,
    faces: PyReadonlyArray2<'py, i32>,
    decimals: u32,
) -> PyResult<(&'py PyArray2<f32>, &'py PyArray2<i32>)> {
    let result = mesh::weld_vertices(vertices.as_slice()?, faces.as_slice()?, decimals)
        .map_err(|message| value_error(&message))?;
    Ok((
        vertex_array(result.0)?.into_pyarray(py),
        face_array(result.1)?.into_pyarray(py),
    ))
}

/// Remove exact generated-mesh degeneracies without changing valid coordinates.
#[pyfunction]
fn clean_generated_mesh<'py>(
    py: Python<'py>,
    vertices: PyReadonlyArray2<'py, f32>,
    faces: PyReadonlyArray2<'py, i32>,
) -> PyResult<(Option<&'py PyArray2<f32>>, Option<&'py PyArray2<i32>>, bool)> {
    let cleaned = mesh::clean_generated_mesh(vertices.as_slice()?, faces.as_slice()?)
        .map_err(|message| value_error(&message))?;
    let Some(cleaned) = cleaned else {
        return Ok((None, None, false));
    };
    Ok((
        Some(vertex_array(cleaned.vertices)?.into_pyarray(py)),
        Some(face_array(cleaned.faces)?.into_pyarray(py)),
        cleaned.requires_precise_contour,
    ))
}

/// Merge near-coincident mesh vertices and clean triangle faces.
#[pyfunction]
fn weld_vertices_by_tolerance<'py>(
    py: Python<'py>,
    vertices: PyReadonlyArray2<'py, f32>,
    faces: PyReadonlyArray2<'py, i32>,
    tolerance: f32,
) -> PyResult<(&'py PyArray2<f32>, &'py PyArray2<i32>)> {
    let result =
        mesh::weld_vertices_by_tolerance(vertices.as_slice()?, faces.as_slice()?, tolerance)
            .map_err(|message| value_error(&message))?;
    Ok((
        vertex_array(result.0)?.into_pyarray(py),
        face_array(result.1)?.into_pyarray(py),
    ))
}

/// Measure solid validity from triangle topology.
#[pyfunction]
fn analyze_mesh_topology(
    vertices: PyReadonlyArray2<'_, f32>,
    faces: PyReadonlyArray2<'_, i32>,
    minimum_volume: f64,
    relative_tolerance: f64,
) -> PyResult<(bool, bool, bool, usize)> {
    let result = mesh::analyze_topology(
        vertices.as_slice()?,
        faces.as_slice()?,
        minimum_volume,
        relative_tolerance,
    )
    .map_err(|message| value_error(&message))?;
    Ok((
        result.is_watertight,
        result.is_manifold,
        result.has_volume,
        result.body_count,
    ))
}

/// Calculate triangle surface area with parallel native accumulation.
#[pyfunction]
fn calculate_surface_area(
    vertices: MeshVertices<'_>,
    faces: PyReadonlyArrayDyn<'_, i32>,
) -> PyResult<f64> {
    surface_area_value(faces, vertices)
}

/// Return triangle faces with outward winding.
#[pyfunction]
fn outward_faces<'py>(
    py: Python<'py>,
    vertices: PyReadonlyArray2<'py, f32>,
    faces: PyReadonlyArray2<'py, i32>,
) -> PyResult<&'py PyArray2<i32>> {
    let values = mesh::outward_faces(vertices.as_slice()?, faces.as_slice()?)
        .map_err(|message| value_error(&message))?;
    Ok(face_array(values)?.into_pyarray(py))
}

fn vertex_array(values: Vec<f32>) -> PyResult<Array2<f32>> {
    Array2::from_shape_vec((values.len() / AXIS_COUNT, AXIS_COUNT), values)
        .map_err(|_| value_error("Mesh vertex array is invalid."))
}

fn face_array(values: Vec<i32>) -> PyResult<Array2<i32>> {
    Array2::from_shape_vec((values.len() / AXIS_COUNT, AXIS_COUNT), values)
        .map_err(|_| value_error("Mesh face array is invalid."))
}

fn matching_field_shape(
    x_grid: &PyReadonlyArrayDyn<'_, f32>,
    y_grid: &PyReadonlyArrayDyn<'_, f32>,
    z_grid: &PyReadonlyArrayDyn<'_, f32>,
) -> PyResult<(usize, usize, usize)> {
    let shape = read_shape3(x_grid.shape())?;
    same_shape(x_grid.shape(), y_grid.shape())?;
    same_shape(x_grid.shape(), z_grid.shape())?;
    Ok(shape)
}

fn field_array(
    shape: (usize, usize, usize),
    values: Vec<f32>,
    family: &str,
) -> PyResult<Array3<f32>> {
    Array3::from_shape_vec(shape, values)
        .map_err(|_| value_error(&format!("{family} field shape is invalid.")))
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
    vertices: MeshVertices<'_>,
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
                    let gx = axis_derivative(
                        field[[i.saturating_sub(1), j, k]],
                        value,
                        neighbor_hi(field, i, nx, |m| [m, j, k]),
                        i,
                        nx,
                        xs,
                    );
                    let gy = axis_derivative(
                        field[[i, j.saturating_sub(1), k]],
                        value,
                        neighbor_hi(field, j, ny, |m| [i, m, k]),
                        j,
                        ny,
                        ys,
                    );
                    let gz = axis_derivative(
                        field[[i, j, k.saturating_sub(1)]],
                        value,
                        neighbor_hi(field, k, nz, |m| [i, j, m]),
                        k,
                        nz,
                        zs,
                    );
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

fn neighbor_hi<F>(
    field: &ndarray::ArrayView3<'_, f32>,
    index: usize,
    count: usize,
    locate: F,
) -> f32
where
    F: Fn(usize) -> [usize; AXIS_COUNT],
{
    let hi = if index + 1 < count { index + 1 } else { index };
    field[locate(hi)]
}

/// First-order (boundary) / non-uniform second-order (interior) derivative,
/// matching ``numpy.gradient(..., edge_order=1)`` with coordinate spacing.
fn axis_derivative(
    f_lo: f32,
    f_mid: f32,
    f_hi: f32,
    index: usize,
    count: usize,
    coords: &[f32],
) -> f32 {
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
        .filter_map(|(value, grad)| ((*value as f64) <= limit).then_some(*grad))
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
    module.add_function(wrap_pyfunction!(topology::topology_hex_stiffness, module)?)?;
    module.add_function(wrap_pyfunction!(topology::topology_analyze, module)?)?;
    module.add_function(wrap_pyfunction!(topology::topology_update, module)?)?;
    module.add_function(wrap_pyfunction!(build_boundary_field, module)?)?;
    module.add_function(wrap_pyfunction!(evaluate_tpms_field, module)?)?;
    module.add_function(wrap_pyfunction!(morph_grid::sample_tpms_morph_grid, module)?)?;
    module.add_function(wrap_pyfunction!(evaluate_lattice_field, module)?)?;
    module.add_function(wrap_pyfunction!(evaluate_weighted_voronoi_field, module)?)?;
    module.add_function(wrap_pyfunction!(build_cartesian_gradient_field, module)?)?;
    module.add_function(wrap_pyfunction!(
        build_cartesian_gradient_signed_field,
        module
    )?)?;
    module.add_function(wrap_pyfunction!(subdivide_triangles, module)?)?;
    module.add_function(wrap_pyfunction!(select_smooth_faces, module)?)?;
    module.add_function(wrap_pyfunction!(crop_partition_surface, module)?)?;
    module.add_function(wrap_pyfunction!(clean_generated_mesh, module)?)?;
    module.add_function(wrap_pyfunction!(weld_vertices, module)?)?;
    module.add_function(wrap_pyfunction!(weld_vertices_by_tolerance, module)?)?;
    module.add_function(wrap_pyfunction!(analyze_mesh_topology, module)?)?;
    module.add_function(wrap_pyfunction!(calculate_surface_area, module)?)?;
    module.add_function(wrap_pyfunction!(outward_faces, module)?)?;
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

fn read_axis_f32(values: &[f32]) -> PyResult<[f32; AXIS_COUNT]> {
    if values.len() != AXIS_COUNT {
        return Err(value_error("Expected three axis values."));
    }
    Ok([values[0], values[1], values[2]])
}

fn read_axis_bool(values: &[bool]) -> PyResult<[bool; AXIS_COUNT]> {
    if values.len() != AXIS_COUNT {
        return Err(value_error("Expected three axis flags."));
    }
    Ok([values[0], values[1], values[2]])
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
    let step = f64::from(length) / ((count - 1) as f64);
    (0..count)
        .map(|index| (step * (index as f64)) as f32)
        .collect()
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

fn same_len(left: usize, right: usize) -> PyResult<()> {
    if left != right {
        return Err(value_error("Array sizes must match."));
    }
    Ok(())
}

fn same_shape(left: &[usize], right: &[usize]) -> PyResult<()> {
    if left != right {
        return Err(value_error("Array shapes must match."));
    }
    Ok(())
}

fn value_error(message: &str) -> PyErr {
    pyo3::exceptions::PyValueError::new_err(message.to_string())
}
