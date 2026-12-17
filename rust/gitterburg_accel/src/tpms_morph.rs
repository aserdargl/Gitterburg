use gitterburg_core::marching_cubes::extract_precise_triangle_grid;
use gitterburg_core::mesh::precise;
use gitterburg_core::tpms_morph::{solve_thickness, MorphField, MorphTransition, MorphVariant};
use ndarray::Array2;
use numpy::{
    IntoPyArray, PyArray2, PyArray3, PyReadonlyArray1, PyReadonlyArray2, PyReadonlyArray3,
    PyUntypedArrayMethods,
};
use pyo3::prelude::*;

use crate::value_error;

type Mesh<'py> = (Bound<'py, PyArray2<f64>>, Bound<'py, PyArray2<i32>>);

fn mesh_arrays(py: Python<'_>, (vertices, faces): (Vec<f64>, Vec<i32>)) -> PyResult<Mesh<'_>> {
    let vertices = Array2::from_shape_vec((vertices.len() / 3, 3), vertices)
        .map_err(|_| value_error("Invalid precise mesh vertices."))?;
    let faces = Array2::from_shape_vec((faces.len() / 3, 3), faces)
        .map_err(|_| value_error("Invalid precise mesh faces."))?;
    Ok((
        vertices.into_pyarray_bound(py),
        faces.into_pyarray_bound(py),
    ))
}

fn mesh_slices<'a>(
    vertices: &'a PyReadonlyArray2<'_, f64>,
    faces: &'a PyReadonlyArray2<'_, i32>,
) -> PyResult<(&'a [f64], &'a [i32])> {
    if vertices.shape()[1] != 3 || faces.shape()[1] != 3 {
        return Err(value_error("Mesh arrays must contain XYZ rows."));
    }
    Ok((vertices.as_slice()?, faces.as_slice()?))
}

#[pyfunction]
pub fn extract_morph_contour<'py>(
    py: Python<'py>,
    padded: PyReadonlyArray3<'_, f32>,
    origin: [f64; 3],
    spacing: [f64; 3],
) -> PyResult<Mesh<'py>> {
    if !padded.is_c_contiguous() {
        return Err(value_error("Morph contour field must be in C order."));
    }
    let (nx, ny, nz) = crate::read_shape3(padded.shape())?;
    let values = padded.as_slice()?;
    let mesh = py
        .allow_threads(|| extract_precise_triangle_grid(values, [nx, ny, nz], origin, spacing))
        .map_err(|message| value_error(&message))?;
    mesh_arrays(py, mesh)
}

#[pyfunction]
pub fn clip_morph_mesh<'py>(
    py: Python<'py>,
    vertices: PyReadonlyArray2<'_, f64>,
    faces: PyReadonlyArray2<'_, i32>,
    dimensions: [f64; 3],
) -> PyResult<Mesh<'py>> {
    let (vertices, faces) = mesh_slices(&vertices, &faces)?;
    let mesh = py
        .allow_threads(|| precise::clip_morph_mesh(vertices, faces, dimensions))
        .map_err(|message| value_error(&message))?;
    mesh_arrays(py, mesh)
}

#[pyfunction]
pub fn crop_morph_partition<'py>(
    py: Python<'py>,
    vertices: PyReadonlyArray2<'_, f64>,
    faces: PyReadonlyArray2<'_, i32>,
    lower: [f64; 3],
    upper: [f64; 3],
    lower_active: [bool; 3],
    upper_active: [bool; 3],
) -> PyResult<Mesh<'py>> {
    let (vertices, faces) = mesh_slices(&vertices, &faces)?;
    let mesh = py
        .allow_threads(|| {
            precise::crop_partition_surface(
                vertices,
                faces,
                lower,
                upper,
                lower_active,
                upper_active,
            )
        })
        .map_err(|message| value_error(&message))?;
    mesh_arrays(py, mesh)
}

#[pyfunction]
pub fn morph_signed_volume(
    py: Python<'_>,
    vertices: PyReadonlyArray2<'_, f64>,
    faces: PyReadonlyArray2<'_, i32>,
) -> PyResult<f64> {
    let (vertices, faces) = mesh_slices(&vertices, &faces)?;
    py.allow_threads(|| precise::signed_volume(vertices, faces))
        .map_err(|message| value_error(&message))
}

#[pyfunction]
pub fn retain_morph_body<'py>(
    py: Python<'py>,
    vertices: PyReadonlyArray2<'_, f64>,
    faces: PyReadonlyArray2<'_, i32>,
) -> PyResult<Option<(Mesh<'py>, usize)>> {
    let (vertices, faces) = mesh_slices(&vertices, &faces)?;
    let retained = py
        .allow_threads(|| precise::retain_morph_body(vertices, faces))
        .map_err(|message| value_error(&message))?;
    retained
        .map(|(mesh, removed)| Ok((mesh_arrays(py, mesh)?, removed)))
        .transpose()
}

#[pyfunction]
pub fn solve_morph_thickness(
    sample: &Bound<'_, PyAny>,
    estimate: &Bound<'_, PyAny>,
    thickness: f64,
    cell: f64,
    target: Option<f64>,
) -> PyResult<(PyObject, PyObject, f64, f64, usize)> {
    let ((mesh, field), density, thickness, iterations) = solve_thickness(
        thickness,
        cell,
        target,
        |trial| {
            let (mesh, field, density): (PyObject, PyObject, f64) =
                sample.call1((trial,))?.extract()?;
            Ok(((mesh, field), density))
        },
        || estimate.call0()?.extract(),
        |message| value_error(&message),
    )?;
    Ok((mesh, field, density, thickness, iterations))
}

type MorphGrid<'py> = (
    Bound<'py, PyArray3<f64>>,
    Bound<'py, PyArray3<f64>>,
    Bound<'py, PyArray3<f64>>,
);

#[pyfunction]
pub fn sample_tpms_morph_grid<'py>(
    py: Python<'py>,
    axes: [PyReadonlyArray1<'py, f64>; 3],
    materials: [String; 2],
    cells: [f64; 2],
    variant: &str,
    axis: usize,
    interval: [f64; 2],
    amplitude: f64,
    phase_target: usize,
    phase_shift: [f64; 3],
    fixed_blend: Option<f64>,
    periods: Option<[f64; 3]>,
    geometry: Option<([f64; 5], bool)>,
) -> PyResult<MorphGrid<'py>> {
    let variant = match variant {
        "Normal" => MorphVariant::Normal,
        "Phased" => MorphVariant::Phased,
        "TransitionPhase" => MorphVariant::TransitionPhase,
        "Gyroid" => MorphVariant::FirstMaterial,
        "Diamond" => MorphVariant::SecondMaterial,
        _ => return Err(value_error("Unknown Morph variant.")),
    };
    let phase_material = phase_target
        .checked_sub(1)
        .ok_or_else(|| value_error("Unknown phase target."))?;
    let field = MorphField::with_periods(
        [&materials[0], &materials[1]],
        [cells[0]; 3],
        periods.unwrap_or([cells[1]; 3]),
        MorphTransition {
            axis,
            variant,
            interval,
            fixed_blend,
            amplitude,
            phase_material,
            phase_shift,
        },
        geometry,
    )
    .map_err(value_error)?;
    let [x, y, z] = &axes;
    let axes = [x.as_slice()?, y.as_slice()?, z.as_slice()?];
    let grid = py
        .allow_threads(|| field.sample_grid(axes))
        .map_err(value_error)?;
    Ok((
        grid.distance.into_pyarray_bound(py),
        grid.blend.into_pyarray_bound(py),
        grid.phase.into_pyarray_bound(py),
    ))
}
