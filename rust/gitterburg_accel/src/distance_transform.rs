use gitterburg_core::distance_transform;
use ndarray::{ArrayView3, Ix3};
use numpy::{Element, IntoPyArray, PyArray3, PyReadonlyArrayDyn};
use pyo3::prelude::*;

use crate::{field_merge::aligned_view, value_error};

type PyDistanceBatch<'py> = (Bound<'py, PyArray3<f64>>, Option<Bound<'py, PyArray3<i64>>>);

#[pyfunction]
#[pyo3(signature = (cost, axis, weight, source_ids=None))]
pub fn distance_axis_batch<'py>(
    py: Python<'py>,
    cost: PyReadonlyArrayDyn<'py, f64>,
    axis: usize,
    weight: f64,
    source_ids: Option<PyReadonlyArrayDyn<'py, i64>>,
) -> PyResult<Option<PyDistanceBatch<'py>>> {
    let cost = volume_view(&cost)?;
    let source_ids = source_ids.as_ref().map(volume_view).transpose()?;
    let transformed = py
        .allow_threads(|| distance_transform::transform_axis(cost, source_ids, axis, weight))
        .map_err(value_error)?;
    Ok(transformed.map(|(distance, nearest)| {
        (
            distance.into_pyarray_bound(py),
            nearest.map(|ids| ids.into_pyarray_bound(py)),
        )
    }))
}

fn volume_view<'a, T: Element>(
    array: &'a PyReadonlyArrayDyn<'_, T>,
) -> PyResult<ArrayView3<'a, T>> {
    aligned_view(array)?
        .into_dimensionality::<Ix3>()
        .map_err(|_| value_error("Distance transform batches must be three-dimensional."))
}
