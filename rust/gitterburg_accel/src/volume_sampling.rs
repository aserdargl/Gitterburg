use gitterburg_core::volume_sampling::{self, Boundary, Sampling};
use ndarray::{ArrayView3, Ix2, Ix3};
use numpy::{IntoPyArray, PyArrayDyn, PyReadonlyArrayDyn};
use pyo3::prelude::*;

use crate::field_merge::aligned_view;
use crate::merge_geometry::{volume_axes, FloatAxes};
use crate::value_error;

fn field_view<'a>(field: &'a PyReadonlyArrayDyn<'_, f32>) -> PyResult<ArrayView3<'a, f32>> {
    aligned_view(field)?
        .into_dimensionality::<Ix3>()
        .map_err(|_| value_error("Scalar volume must be three-dimensional."))
}

#[pyfunction]
pub fn sample_mesh_scalar_field<'py>(
    py: Python<'py>,
    field: PyReadonlyArrayDyn<'py, f32>,
    vertices: PyReadonlyArrayDyn<'py, f32>,
    lower: [f32; 3],
    upper: [f32; 3],
) -> PyResult<Option<Bound<'py, PyArrayDyn<f32>>>> {
    let field = field_view(&field)?;
    let vertices = aligned_view(&vertices)?
        .into_dimensionality::<Ix2>()
        .map_err(|_| value_error("Expected a matrix of mesh vertices."))?;
    let samples = py
        .allow_threads(|| volume_sampling::sample_mesh_scalar_field(field, vertices, lower, upper))
        .map_err(value_error)?;
    Ok(samples.map(|samples| samples.into_pyarray_bound(py)))
}

#[pyfunction]
pub fn sample_scalar_volume<'py>(
    py: Python<'py>,
    field: PyReadonlyArrayDyn<'py, f32>,
    coordinates: FloatAxes<'py>,
    mode: &str,
    cval: f64,
    disk: bool,
) -> PyResult<Option<Bound<'py, PyArrayDyn<f32>>>> {
    let boundary = match mode {
        "nearest" => Boundary::Nearest,
        "constant" => Boundary::Constant(cval as f32),
        _ => return Err(value_error("Unsupported scalar volume boundary mode.")),
    };
    let sampling = if disk {
        Sampling::Disk
    } else {
        Sampling::Dense
    };
    let field = field_view(&field)?;
    let samples = match coordinates {
        FloatAxes::Single(axes) => {
            let axes = volume_axes(&axes)?;
            py.allow_threads(|| volume_sampling::sample_volume(field, axes, boundary, sampling))
        }
        FloatAxes::Double(axes) => {
            let axes = volume_axes(&axes)?;
            py.allow_threads(|| volume_sampling::sample_volume(field, axes, boundary, sampling))
        }
    }
    .map_err(value_error)?;
    Ok(samples.map(|samples| samples.into_pyarray_bound(py)))
}

type PyPlacedFields<'py> = (
    Bound<'py, PyArrayDyn<f32>>,
    Bound<'py, PyArrayDyn<f32>>,
    Bound<'py, PyArrayDyn<f32>>,
);

#[pyfunction]
pub fn sample_placed_fields<'py>(
    py: Python<'py>,
    fields: [PyReadonlyArrayDyn<'py, f32>; 3],
    coordinates: FloatAxes<'py>,
    origin: [f64; 3],
    lengths: [f64; 3],
) -> PyResult<Option<PyPlacedFields<'py>>> {
    let [raw, threshold, signed] = &fields;
    let fields = [
        field_view(raw)?,
        field_view(threshold)?,
        field_view(signed)?,
    ];
    let samples = match coordinates {
        FloatAxes::Single(axes) => {
            let axes = volume_axes(&axes)?;
            py.allow_threads(|| {
                volume_sampling::sample_placed_fields(fields, axes, origin, lengths)
            })
        }
        FloatAxes::Double(axes) => {
            let axes = volume_axes(&axes)?;
            py.allow_threads(|| {
                volume_sampling::sample_placed_fields(fields, axes, origin, lengths)
            })
        }
    }
    .map_err(value_error)?;
    Ok(samples.map(|[raw, threshold, signed]| {
        (
            raw.into_pyarray_bound(py),
            threshold.into_pyarray_bound(py),
            signed.into_pyarray_bound(py),
        )
    }))
}
