use gitterburg_core::contact_fields;
use numpy::{IntoPyArray, PyArrayDyn, PyReadonlyArrayDyn};
use pyo3::prelude::*;

use crate::{field_merge::aligned_view, value_error};

#[pyfunction]
#[pyo3(signature = (field, scale, minimum_scale))]
pub fn normalize_contact_field<'py>(
    py: Python<'py>,
    field: PyReadonlyArrayDyn<'py, f32>,
    scale: Option<f64>,
    minimum_scale: f64,
) -> PyResult<Bound<'py, PyArrayDyn<f32>>> {
    let field = aligned_view(&field)?;
    let result =
        py.allow_threads(|| contact_fields::normalize_contact_field(field, scale, minimum_scale));
    Ok(result.into_pyarray_bound(py))
}

#[pyfunction]
pub fn minimum_contact_field<'py>(
    py: Python<'py>,
    fields: Vec<PyReadonlyArrayDyn<'py, f32>>,
) -> PyResult<Bound<'py, PyArrayDyn<f32>>> {
    let views = fields
        .iter()
        .map(aligned_view)
        .collect::<PyResult<Vec<_>>>()?;
    let result = py
        .allow_threads(|| contact_fields::minimum_contact_field(&views))
        .map_err(value_error)?;
    Ok(result.into_pyarray_bound(py))
}

#[pyfunction]
pub fn closest_region_indices<'py>(
    py: Python<'py>,
    fields: Vec<PyReadonlyArrayDyn<'py, f32>>,
) -> PyResult<Bound<'py, PyArrayDyn<i64>>> {
    let views = fields
        .iter()
        .map(aligned_view)
        .collect::<PyResult<Vec<_>>>()?;
    let result = py
        .allow_threads(|| contact_fields::closest_region_indices(&views))
        .map_err(value_error)?;
    Ok(result.into_pyarray_bound(py))
}

#[pyfunction]
pub fn extend_contact_field<'py>(
    py: Python<'py>,
    field: PyReadonlyArrayDyn<'py, f32>,
    axis: usize,
    voxels: f64,
) -> PyResult<Option<Bound<'py, PyArrayDyn<f32>>>> {
    let field = aligned_view(&field)?;
    let result = py
        .allow_threads(|| contact_fields::extend_contact_field(field, axis, voxels))
        .map_err(value_error)?;
    Ok(result.map(|values| values.into_pyarray_bound(py)))
}
