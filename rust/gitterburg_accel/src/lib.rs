use gitterburg_core::gradient::{cartesian_gradient_signed_values, cartesian_gradient_values};
use gitterburg_core::{advanced_voronoi, density, edge_incidence, grid, lattice, mesh, tpms};
use ndarray::{Array2, Array3, Ix3};
use numpy::{
    IntoPyArray, PyArray1, PyArray2, PyArray3, PyReadonlyArray1, PyReadonlyArray2,
    PyReadonlyArrayDyn, PyUntypedArrayMethods,
};
use pyo3::prelude::*;

mod binary_stl;
mod cahn_hilliard;
mod contact_fields;
mod disk_fft;
mod disk_filter;
mod disk_quantile;
mod distance_transform;
mod fea_export;
mod field_merge;
mod fusion_tile;
mod indexed_mesh;
mod merge_geometry;
mod mesh_block;
mod porous_tile;
mod sample_matrix;
mod section_cap;
mod surface_stats;
mod tpms_tile;
mod tpms_morph;
mod volume_sampling;
mod voxel_connectivity;

use surface_stats::{surface_area_value, MeshVertices};

const AXIS_COUNT: usize = 3;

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
    let [phase_x, phase_y, phase_z, real_x, real_y, real_z] =
        grid::uniform_grid(cells, dims, counts).map_err(value_error)?;
    Ok((
        phase_x.into_pyarray(py),
        phase_y.into_pyarray(py),
        phase_z.into_pyarray(py),
        real_x.into_pyarray(py),
        real_y.into_pyarray(py),
        real_z.into_pyarray(py),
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
    Ok(grid::boundary_field(
        arrays.0,
        arrays.1,
        arrays.2,
        lens,
        boundary_type,
        radius_value as f32,
    )
    .map_err(value_error)?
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
    density::find_density_threshold(field_values.as_array(), mask.as_array(), density_pct)
        .map_err(value_error)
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
    let total_valid = density::count_valid(mask.as_array());
    let solid_count = density::count_solid_voxels(
        field_values.as_array(),
        thickness_array.as_ref().map(|values| values.as_array()),
        thickness_scalar,
        mask.as_array(),
        signed_field_override
            .as_ref()
            .map(|values| values.as_array()),
    )
    .map_err(value_error)?;
    let relative_density = density::density_value(solid_count, total_valid);
    let surface_area = surface_area_value(faces, vertices)?;
    Ok((
        relative_density,
        1.0 - relative_density,
        density::solid_volume(solid_count, cells, dims, counts),
        surface_area,
    ))
}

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
    gitterburg_core::surface_gradient::surface_gradient_median(
        field,
        mask,
        [ax.as_slice()?, ay.as_slice()?, az.as_slice()?],
    )
    .map_err(value_error)
}

#[pymodule]
fn gitterburg_accel(_py: Python<'_>, module: &PyModule) -> PyResult<()> {
    module.add_function(wrap_pyfunction!(section_cap::build_section_cap, module)?)?;
    module.add_class::<binary_stl::PyBinaryStlWriter>()?;
    module.add_class::<disk_fft::PyDiskFftPlan>()?;
    module.add_class::<indexed_mesh::PyIndexedMeshEncoder>()?;
    module.add_class::<sample_matrix::PyCartesianSampleMatrix>()?;
    module.add_function(wrap_pyfunction!(fea_export::write_fea_mesh, module)?)?;
    module.add_function(wrap_pyfunction!(fea_export::select_fea_cells, module)?)?;
    module.add_function(wrap_pyfunction!(field_merge::blend_merge_fields, module)?)?;
    module.add_function(wrap_pyfunction!(field_merge::merge_voxel_fields, module)?)?;
    module.add_function(wrap_pyfunction!(field_merge::merge_transition_weights, module)?)?;
    module.add_function(wrap_pyfunction!(field_merge::merge_gaussian_mask, module)?)?;
    module.add_function(wrap_pyfunction!(field_merge::merge_coordinate_spacing, module)?)?;
    module.add_function(wrap_pyfunction!(field_merge::merge_pseudo_distance, module)?)?;
    module.add_function(wrap_pyfunction!(field_merge::merge_owned_values, module)?)?;
    module.add_function(wrap_pyfunction!(merge_geometry::merge_axial_coordinate, module)?)?;
    module.add_function(wrap_pyfunction!(merge_geometry::merge_projected_coordinate, module)?)?;
    module.add_function(wrap_pyfunction!(merge_geometry::merge_volume_coordinate, module)?)?;
    module.add_function(wrap_pyfunction!(merge_geometry::merge_volume_mask, module)?)?;
    module.add_function(wrap_pyfunction!(merge_geometry::merge_range_mask, module)?)?;
    module.add_function(wrap_pyfunction!(volume_sampling::sample_scalar_volume, module)?)?;
    module.add_function(wrap_pyfunction!(volume_sampling::sample_mesh_scalar_field, module)?)?;
    module.add_function(wrap_pyfunction!(volume_sampling::sample_placed_fields, module)?)?;
    module.add_function(wrap_pyfunction!(contact_fields::normalize_contact_field, module)?)?;
    module.add_function(wrap_pyfunction!(contact_fields::minimum_contact_field, module)?)?;
    module.add_function(wrap_pyfunction!(contact_fields::closest_region_indices, module)?)?;
    module.add_function(wrap_pyfunction!(contact_fields::extend_contact_field, module)?)?;
    module.add_function(wrap_pyfunction!(disk_quantile::disk_volume_quantile, module)?)?;
    module.add_function(wrap_pyfunction!(disk_filter::gaussian_voxel_tile, module)?)?;
    module.add_function(wrap_pyfunction!(cahn_hilliard::cahn_hilliard_chemical_bulk, module)?)?;
    module.add_function(wrap_pyfunction!(cahn_hilliard::cahn_hilliard_step_spectrum, module)?)?;
    module.add_function(wrap_pyfunction!(distance_transform::distance_axis_batch, module)?)?;
    module.add_function(wrap_pyfunction!(voxel_connectivity::label_voxel_tile, module)?)?;
    module.add_function(wrap_pyfunction!(voxel_connectivity::voxel_seam_pairs, module)?)?;
    module.add_function(wrap_pyfunction!(voxel_connectivity::voxel_bridge_candidates, module)?)?;
    module.add_function(wrap_pyfunction!(voxel_connectivity::add_voxel_bridge_halo, module)?)?;
    module.add_function(wrap_pyfunction!(build_uniform_grid, module)?)?;
    module.add_function(wrap_pyfunction!(build_boundary_field, module)?)?;
    module.add_function(wrap_pyfunction!(evaluate_tpms_field, module)?)?;
    module.add_function(wrap_pyfunction!(tpms_morph::sample_tpms_morph_grid, module)?)?;
    module.add_function(wrap_pyfunction!(tpms_morph::extract_morph_contour, module)?)?;
    module.add_function(wrap_pyfunction!(tpms_morph::clip_morph_mesh, module)?)?;
    module.add_function(wrap_pyfunction!(tpms_morph::crop_morph_partition, module)?)?;
    module.add_function(wrap_pyfunction!(tpms_morph::morph_signed_volume, module)?)?;
    module.add_function(wrap_pyfunction!(tpms_morph::retain_morph_body, module)?)?;
    module.add_function(wrap_pyfunction!(tpms_morph::solve_morph_thickness, module)?)?;
    module.add_function(wrap_pyfunction!(tpms_tile::generate_tpms_tile, module)?)?;
    module.add_function(wrap_pyfunction!(tpms_tile::extract_tpms_contour, module)?)?;
    module.add("TPMS_TILE_PER_VOXEL_THRESHOLDS", true)?;
    module.add_function(wrap_pyfunction!(fusion_tile::fusion_component_signed, module)?)?;
    module.add_function(wrap_pyfunction!(fusion_tile::interpolate_fusion_fields, module)?)?;
    module.add_function(wrap_pyfunction!(fusion_tile::mask_fusion_fields, module)?)?;
    module.add_function(wrap_pyfunction!(tpms_tile::finish_fusion_tile, module)?)?;
    module.add_function(wrap_pyfunction!(porous_tile::porous_voronoi_gap, module)?)?;
    module.add_function(wrap_pyfunction!(porous_tile::finish_porous_tile, module)?)?;
    module.add_function(wrap_pyfunction!(porous_tile::porous_threshold_binary, module)?)?;
    module.add_function(wrap_pyfunction!(porous_tile::finish_binary_porous_tile, module)?)?;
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
    module.add_function(wrap_pyfunction!(packed_edge_counts, module)?)?;
    module.add_function(wrap_pyfunction!(mesh_block::group_mesh_block_vertices, module)?)?;
    module.add_function(wrap_pyfunction!(mesh_block::compact_welded_mesh_block, module)?)?;
    module.add_function(wrap_pyfunction!(mesh_block::mesh_block_face_topology, module)?)?;
    module.add_function(wrap_pyfunction!(mesh_block::mesh_block_seam_edge_routes, module)?)?;
    module.add_function(wrap_pyfunction!(surface_stats::triangle_batch_metrics, module)?)?;
    module.add_function(wrap_pyfunction!(
        surface_stats::zero_area_triangle_mask,
        module
    )?)?;
    Ok(())
}

#[pyfunction]
fn packed_edge_counts<'py>(
    py: Python<'py>,
    edges: PyReadonlyArray2<'py, u32>,
) -> PyResult<(&'py PyArray1<u64>, &'py PyArray1<isize>)> {
    if edges.shape()[1] != 2 {
        return Err(value_error("Each edge must have two endpoints."));
    }
    let values = edges.as_slice()?;
    let (keys, counts) = py
        .allow_threads(|| edge_incidence::packed_edge_counts(values))
        .map_err(value_error)?;
    Ok((keys.into_pyarray(py), counts.into_pyarray(py)))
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

fn same_shape(left: &[usize], right: &[usize]) -> PyResult<()> {
    if left != right {
        return Err(value_error("Array shapes must match."));
    }
    Ok(())
}

fn value_error(message: &str) -> PyErr {
    pyo3::exceptions::PyValueError::new_err(message.to_string())
}
