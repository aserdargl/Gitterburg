use gitterburg_core::disk_filter::{self, BoundaryMode};
use ndarray::Ix3;
use numpy::{IntoPyArray, PyReadonlyArrayDyn};
use pyo3::prelude::*;

use crate::{
    field_merge::{aligned_view, FloatMergeArray},
    value_error,
};

#[pyfunction]
pub fn gaussian_voxel_tile(
    py: Python<'_>,
    volume: FloatMergeArray<'_>,
    origin: [usize; 3],
    shape: [usize; 3],
    axis: usize,
    weights: PyReadonlyArrayDyn<'_, f64>,
    mode: &str,
) -> PyResult<PyObject> {
    let boundary = match mode {
        "wrap" => BoundaryMode::Wrap,
        "reflect" => BoundaryMode::Reflect,
        "nearest" => BoundaryMode::Nearest,
        "constant" => BoundaryMode::Constant,
        _ => return Err(value_error("Unsupported Gaussian boundary mode.")),
    };
    let weights = aligned_view(&weights)?;
    if weights.ndim() != 1 {
        return Err(value_error("Gaussian weights must be one-dimensional."));
    }
    let weights = weights
        .as_slice()
        .ok_or_else(|| value_error("Gaussian weights must be contiguous."))?;
    match volume {
        FloatMergeArray::Single(volume) => {
            let volume = aligned_view(&volume)?
                .into_dimensionality::<Ix3>()
                .map_err(|_| {
                    value_error("Gaussian filtering requires a three-dimensional volume.")
                })?;
            let core = py
                .allow_threads(|| {
                    disk_filter::gaussian_tile(volume, origin, shape, axis, weights, boundary)
                })
                .map_err(value_error)?;
            Ok(core.into_pyarray_bound(py).into_py(py))
        }
        FloatMergeArray::Double(volume) => {
            let volume = aligned_view(&volume)?
                .into_dimensionality::<Ix3>()
                .map_err(|_| {
                    value_error("Gaussian filtering requires a three-dimensional volume.")
                })?;
            let core = py
                .allow_threads(|| {
                    disk_filter::gaussian_tile(volume, origin, shape, axis, weights, boundary)
                })
                .map_err(value_error)?;
            Ok(core.into_pyarray_bound(py).into_py(py))
        }
    }
}
