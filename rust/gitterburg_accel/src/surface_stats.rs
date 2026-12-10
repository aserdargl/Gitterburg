use gitterburg_core::surface_stats::{
    area_sum, triangle_batch_metrics as core_batch_metrics, zero_area_triangle_mask as core_zero_area_mask,
};
use numpy::{IntoPyArray, PyArray1, PyReadonlyArray2, PyReadonlyArrayDyn, PyUntypedArrayMethods};
use pyo3::prelude::*;

use crate::field_merge::aligned_view;
use crate::value_error;

/// Mesh coordinates accepted without reducing double precision inputs.
#[derive(FromPyObject)]
pub enum MeshVertices<'py> {
    Single(PyReadonlyArrayDyn<'py, f32>),
    Double(PyReadonlyArrayDyn<'py, f64>),
}

#[derive(FromPyObject)]
pub enum MeshFaces<'py> {
    I32(PyReadonlyArray2<'py, i32>),
    I64(PyReadonlyArray2<'py, i64>),
}

#[pyfunction]
pub fn triangle_batch_metrics(
    py: Python<'_>,
    vertices: PyReadonlyArrayDyn<'_, f64>,
    faces: PyReadonlyArrayDyn<'_, i32>,
) -> PyResult<(f64, usize)> {
    if vertices.ndim() != 2 || faces.ndim() != 2 || vertices.shape()[1] != 3 || faces.shape()[1] != 3 {
        return Err(value_error("Expected three coordinates and three indices per triangle."));
    }
    let vertices = aligned_view(&vertices)?;
    let faces = aligned_view(&faces)?;
    let vertices = vertices.as_slice().ok_or_else(|| value_error("Expected contiguous vertices."))?;
    let faces = faces.as_slice().ok_or_else(|| value_error("Expected contiguous faces."))?;
    py.allow_threads(|| core_batch_metrics(vertices, faces))
        .map_err(value_error)
}

#[pyfunction]
pub fn zero_area_triangle_mask<'py>(
    py: Python<'py>,
    vertices: MeshVertices<'py>,
    faces: MeshFaces<'py>,
) -> PyResult<&'py PyArray1<bool>> {
    let values = match &faces {
        MeshFaces::I32(faces) if faces.shape()[1] == 3 => {
            zero_area(py, vertices, faces.as_slice()?)
        }
        MeshFaces::I64(faces) if faces.shape()[1] == 3 => {
            zero_area(py, vertices, faces.as_slice()?)
        }
        _ => Err(value_error("Expected three indices per triangle.")),
    }?;
    Ok(values.into_pyarray(py))
}

fn zero_area<I: Copy + Into<i64> + Sync>(
    py: Python<'_>,
    vertices: MeshVertices<'_>,
    faces: &[I],
) -> PyResult<Vec<bool>> {
    let result = match vertices {
        MeshVertices::Single(values) if values.shape().get(1) == Some(&3) && values.ndim() == 2 => {
            let vertices = values.as_slice()?;
            py.allow_threads(|| core_zero_area_mask(vertices, faces))
        }
        MeshVertices::Double(values) if values.shape().get(1) == Some(&3) && values.ndim() == 2 => {
            let vertices = values.as_slice()?;
            py.allow_threads(|| core_zero_area_mask(vertices, faces))
        }
        _ => return Err(value_error("Expected three coordinates per vertex.")),
    };
    result.map_err(value_error)
}

/// Calculate surface area with double precision edge and cross products.
pub fn surface_area_value(
    faces: PyReadonlyArrayDyn<'_, i32>,
    vertices: MeshVertices<'_>,
) -> PyResult<f64> {
    let faces = faces.as_slice()?;
    match vertices {
        MeshVertices::Single(values) => area_sum(faces, values.as_slice()?).map_err(value_error),
        MeshVertices::Double(values) => area_sum(faces, values.as_slice()?).map_err(value_error),
    }
}
