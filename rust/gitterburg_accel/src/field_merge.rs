use gitterburg_core::field_merge::{self, VoxelBoolean, WeightedMerge};
use gitterburg_core::merge_transition::{self, TransitionProfile};
use ndarray::ArrayViewD;
use numpy::npyffi::NPY_ARRAY_ALIGNED;
use numpy::{
    Element, IntoPyArray, PyArrayDescrMethods, PyArrayDyn, PyReadonlyArrayDyn,
    PyUntypedArrayMethods,
};
use pyo3::prelude::*;

use crate::value_error;

#[derive(FromPyObject)]
pub enum FloatMergeArray<'py> {
    Single(PyReadonlyArrayDyn<'py, f32>),
    Double(PyReadonlyArrayDyn<'py, f64>),
}

pub(crate) fn aligned_view<'a, T: Element>(
    array: &'a PyReadonlyArrayDyn<'_, T>,
) -> PyResult<ArrayViewD<'a, T>> {
    // The readonly array owns a reference to this NumPy object for this view's lifetime.
    let flags = unsafe { (*array.as_array_ptr()).flags };
    if flags & NPY_ARRAY_ALIGNED == 0 || array.dtype().is_native_byteorder() == Some(false) {
        return Err(value_error(
            "Merge arrays must be aligned and use native byte order.",
        ));
    }
    Ok(array.as_array())
}

#[pyfunction]
#[pyo3(signature = (method, left, right, weight, parameter=0.0, other=0.0, intersection=false))]
pub fn blend_merge_fields<'py>(
    py: Python<'py>,
    method: &str,
    left: PyReadonlyArrayDyn<'py, f32>,
    right: PyReadonlyArrayDyn<'py, f32>,
    weight: FloatMergeArray<'py>,
    parameter: f64,
    other: f64,
    intersection: bool,
) -> PyResult<Bound<'py, PyArrayDyn<f32>>> {
    let method = match method {
        "linear" => WeightedMerge::Linear,
        "iq_smin" => WeightedMerge::SmoothUnion {
            smoothing: parameter as f32,
            envelope_scale: other as f32,
        },
        "r_function" => WeightedMerge::RFunction {
            power: parameter,
            emphasis: other,
            intersection,
        },
        _ => return Err(value_error("Unsupported weighted merge method.")),
    };
    let left = aligned_view(&left)?;
    let right = aligned_view(&right)?;
    let merged = match weight {
        FloatMergeArray::Single(weight) => {
            let weight = aligned_view(&weight)?;
            py.allow_threads(|| field_merge::merge_weighted(left, right, weight, method))
        }
        FloatMergeArray::Double(weight) if matches!(method, WeightedMerge::Linear) => {
            let weight = aligned_view(&weight)?;
            py.allow_threads(|| field_merge::merge_wide_weights(left, right, weight))
        }
        FloatMergeArray::Double(_) => {
            return Err(value_error("Float64 weights require linear interpolation."));
        }
    }
    .map_err(value_error)?;
    Ok(merged.into_pyarray_bound(py))
}

#[pyfunction]
pub fn merge_transition_weights(
    py: Python<'_>,
    coordinate: FloatMergeArray<'_>,
    start: f64,
    width: f64,
    profile: &str,
    parameters: (f64, f64, f64),
) -> PyResult<PyObject> {
    let (first, second, third) = parameters;
    if profile == "periodic" {
        let weights = match coordinate {
            FloatMergeArray::Single(coordinate) => {
                let view = aligned_view(&coordinate)?;
                py.allow_threads(|| {
                    merge_transition::periodic_weights(view, start, width, first, second, third)
                })
            }
            FloatMergeArray::Double(coordinate) => {
                let view = aligned_view(&coordinate)?;
                py.allow_threads(|| {
                    merge_transition::periodic_weights(view, start, width, first, second, third)
                })
            }
        };
        return Ok(weights.into_pyarray_bound(py).into_py(py));
    }
    let profile = match profile {
        "linear" => TransitionProfile::Linear,
        "smoothstep" => TransitionProfile::Smoothstep,
        "smootherstep" => TransitionProfile::Smootherstep { exponent: first },
        "cosine" => TransitionProfile::Cosine,
        "wendland" => TransitionProfile::Wendland { epsilon: first },
        _ => return Err(value_error("Unsupported transition profile.")),
    };
    match coordinate {
        FloatMergeArray::Single(coordinate) => {
            let view = aligned_view(&coordinate)?;
            let weights = py.allow_threads(|| {
                merge_transition::transition_weights(view, start, width, profile)
            });
            Ok(weights.into_pyarray_bound(py).into_py(py))
        }
        FloatMergeArray::Double(coordinate) => {
            let view = aligned_view(&coordinate)?;
            let weights = py.allow_threads(|| {
                merge_transition::transition_weights(view, start, width, profile)
            });
            Ok(weights.into_pyarray_bound(py).into_py(py))
        }
    }
}

#[pyfunction]
pub fn merge_gaussian_mask<'py>(
    py: Python<'py>,
    x: FloatMergeArray<'py>,
    y: FloatMergeArray<'py>,
    z: FloatMergeArray<'py>,
    lengths: [f64; 3],
    center: [f64; 3],
    anisotropy: [f64; 3],
    sigma_sq: f64,
) -> PyResult<Bound<'py, PyArrayDyn<f32>>> {
    let mask = match (x, y, z) {
        (FloatMergeArray::Single(x), FloatMergeArray::Single(y), FloatMergeArray::Single(z)) => {
            let xyz = [aligned_view(&x)?, aligned_view(&y)?, aligned_view(&z)?];
            py.allow_threads(|| {
                merge_transition::gaussian_mask(xyz, lengths, center, anisotropy, sigma_sq)
            })
        }
        (FloatMergeArray::Double(x), FloatMergeArray::Double(y), FloatMergeArray::Double(z)) => {
            let xyz = [aligned_view(&x)?, aligned_view(&y)?, aligned_view(&z)?];
            py.allow_threads(|| {
                merge_transition::gaussian_mask(xyz, lengths, center, anisotropy, sigma_sq)
            })
        }
        _ => {
            return Err(value_error(
                "Gaussian coordinates must have matching data types.",
            ))
        }
    }
    .map_err(value_error)?;
    Ok(mask.into_pyarray_bound(py))
}

#[pyfunction]
pub fn merge_coordinate_spacing(
    py: Python<'_>,
    coordinate: FloatMergeArray<'_>,
    epsilon: f64,
) -> PyResult<f64> {
    let spacing = match coordinate {
        FloatMergeArray::Single(coordinate) => {
            let view = aligned_view(&coordinate)?;
            py.allow_threads(|| merge_transition::coordinate_spacing(view, epsilon))
        }
        FloatMergeArray::Double(coordinate) => {
            let view = aligned_view(&coordinate)?;
            py.allow_threads(|| merge_transition::coordinate_spacing(view, epsilon))
        }
    };
    Ok(spacing)
}

#[pyfunction]
pub fn merge_pseudo_distance<'py>(
    py: Python<'py>,
    field: PyReadonlyArrayDyn<'py, f32>,
    lengths: Vec<f64>,
    floor: f64,
) -> PyResult<Bound<'py, PyArrayDyn<f32>>> {
    let field = aligned_view(&field)?;
    let distance = py.allow_threads(|| field_merge::pseudo_distance(field, &lengths, floor));
    Ok(distance.into_pyarray_bound(py))
}

#[pyfunction]
pub fn merge_owned_values<'py>(
    py: Python<'py>,
    merged: PyReadonlyArrayDyn<'py, f32>,
    left: PyReadonlyArrayDyn<'py, f32>,
    right: PyReadonlyArrayDyn<'py, f32>,
    left_mask: PyReadonlyArrayDyn<'py, bool>,
    right_mask: PyReadonlyArrayDyn<'py, bool>,
) -> PyResult<Bound<'py, PyArrayDyn<f32>>> {
    let merged = aligned_view(&merged)?;
    let left = aligned_view(&left)?;
    let right = aligned_view(&right)?;
    let left_mask = aligned_view(&left_mask)?;
    let right_mask = aligned_view(&right_mask)?;
    let values = py
        .allow_threads(|| field_merge::owned_values(merged, left, right, left_mask, right_mask))
        .map_err(value_error)?;
    Ok(values.into_pyarray_bound(py))
}

type PyBooleanFields<'py> = (Bound<'py, PyArrayDyn<f32>>, Bound<'py, PyArrayDyn<f32>>);

#[pyfunction]
pub fn merge_voxel_fields<'py>(
    py: Python<'py>,
    method: &str,
    left: PyReadonlyArrayDyn<'py, f32>,
    right: PyReadonlyArrayDyn<'py, f32>,
    left_threshold: PyReadonlyArrayDyn<'py, f32>,
    right_threshold: PyReadonlyArrayDyn<'py, f32>,
) -> PyResult<Option<PyBooleanFields<'py>>> {
    let method = match method {
        "union" => VoxelBoolean::Union,
        "intersection" => VoxelBoolean::Intersection,
        "difference" => VoxelBoolean::Difference,
        _ => return Err(value_error("Unsupported voxel Boolean method.")),
    };
    let left = aligned_view(&left)?;
    let right = aligned_view(&right)?;
    let left_threshold = aligned_view(&left_threshold)?;
    let right_threshold = aligned_view(&right_threshold)?;
    let fields = py
        .allow_threads(|| {
            field_merge::merge_boolean(left, right, left_threshold, right_threshold, method)
        })
        .map_err(value_error)?;
    Ok(fields.map(|(signed, threshold)| {
        (
            signed.into_pyarray_bound(py),
            threshold.into_pyarray_bound(py),
        )
    }))
}
