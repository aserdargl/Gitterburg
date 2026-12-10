mod geometry;

use geometry::section_cap;
use ndarray::Array2;
use numpy::{IntoPyArray, PyArray2, PyReadonlyArray2, PyUntypedArrayMethods};
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;

type Mesh<'py> = (PyReadonlyArray2<'py, f64>, PyReadonlyArray2<'py, i64>);
type Cap<'py> = (Bound<'py, PyArray2<f64>>, Bound<'py, PyArray2<u32>>, bool);

#[pyfunction]
pub fn build_section_cap<'py>(
    py: Python<'py>,
    meshes: Vec<Mesh<'py>>,
    axis: usize,
    position: f64,
) -> PyResult<Cap<'py>> {
    let mut inputs = Vec::with_capacity(meshes.len());
    for (points, faces) in &meshes {
        if points.shape()[1] != 3 || faces.shape()[1] != 3 {
            return Err(PyValueError::new_err(
                "Expected 3D points and triangle indices.",
            ));
        }
        inputs.push((points.as_slice()?, faces.as_slice()?));
    }
    let cap = py
        .allow_threads(|| section_cap(&inputs, axis, position))
        .map_err(PyValueError::new_err)?;
    let points = Array2::from_shape_vec((cap.points.len(), 3), cap.points.into_flattened())
        .map_err(|error| PyValueError::new_err(error.to_string()))?;
    let faces = Array2::from_shape_vec((cap.faces.len() / 3, 3), cap.faces)
        .map_err(|error| PyValueError::new_err(error.to_string()))?;
    Ok((
        points.into_pyarray_bound(py),
        faces.into_pyarray_bound(py),
        cap.complete,
    ))
}
