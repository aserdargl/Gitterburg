use gitterburg_core::merge_geometry::{self, Projection, Volume, VolumeShape};
use ndarray::ArrayViewD;
use numpy::{Element, IntoPyArray, PyArrayDyn, PyReadonlyArrayDyn};
use pyo3::prelude::*;

use crate::field_merge::{aligned_view, FloatMergeArray};
use crate::value_error;

#[derive(FromPyObject)]
pub enum FloatAxes<'py> {
    Single(Vec<PyReadonlyArrayDyn<'py, f32>>),
    Double(Vec<PyReadonlyArrayDyn<'py, f64>>),
}

type VolumeParameters = (String, [f64; 3], [f64; 3]);

fn volume_from_parameters((shape, center, half_size): VolumeParameters) -> PyResult<Volume> {
    let shape = match shape.as_str() {
        "Box" => VolumeShape::Box,
        "Cylinder" => VolumeShape::Cylinder,
        "Sphere" => VolumeShape::Sphere,
        _ => return Err(value_error("Unsupported volume shape.")),
    };
    Ok(Volume {
        shape,
        center,
        half_size,
    })
}

pub(crate) fn volume_axes<'a, T: Element>(
    coordinates: &'a [PyReadonlyArrayDyn<'_, T>],
) -> PyResult<[ArrayViewD<'a, T>; 3]> {
    let [x, y, z] = coordinates else {
        return Err(value_error(
            "Volume geometry needs three coordinate arrays.",
        ));
    };
    Ok([aligned_view(x)?, aligned_view(y)?, aligned_view(z)?])
}

#[pyfunction]
pub fn merge_axial_coordinate(
    py: Python<'_>,
    values: FloatMergeArray<'_>,
    start: f64,
    span: f64,
    reversed: bool,
) -> PyResult<PyObject> {
    match values {
        FloatMergeArray::Single(values) => {
            let view = aligned_view(&values)?;
            let result =
                py.allow_threads(|| merge_geometry::axial_coordinate(view, start, span, reversed));
            Ok(result.into_pyarray_bound(py).into_py(py))
        }
        FloatMergeArray::Double(values) => {
            let view = aligned_view(&values)?;
            let result =
                py.allow_threads(|| merge_geometry::axial_coordinate(view, start, span, reversed));
            Ok(result.into_pyarray_bound(py).into_py(py))
        }
    }
}

#[pyfunction]
pub fn merge_projected_coordinate(
    py: Python<'_>,
    axes: FloatAxes<'_>,
    center: [f64; 3],
    span: [f64; 3],
    projection: &str,
) -> PyResult<PyObject> {
    let projection = match projection {
        "cartesian" => Projection::Cartesian,
        "cylindrical" => Projection::Cylindrical,
        "spherical" => Projection::Spherical,
        _ => return Err(value_error("Unsupported merge coordinate projection.")),
    };
    match axes {
        FloatAxes::Single(axes) => {
            let views = axes
                .iter()
                .map(aligned_view)
                .collect::<PyResult<Vec<_>>>()?;
            let result = py
                .allow_threads(|| {
                    merge_geometry::projected_coordinate(&views, center, span, projection)
                })
                .map_err(value_error)?;
            Ok(result.into_pyarray_bound(py).into_py(py))
        }
        FloatAxes::Double(axes) => {
            let views = axes
                .iter()
                .map(aligned_view)
                .collect::<PyResult<Vec<_>>>()?;
            let result = py
                .allow_threads(|| {
                    merge_geometry::projected_coordinate(&views, center, span, projection)
                })
                .map_err(value_error)?;
            Ok(result.into_pyarray_bound(py).into_py(py))
        }
    }
}

#[pyfunction]
pub fn merge_volume_coordinate<'py>(
    py: Python<'py>,
    axes: FloatAxes<'py>,
    volume: VolumeParameters,
    minimum_span: f64,
) -> PyResult<Bound<'py, PyArrayDyn<f32>>> {
    let volume = volume_from_parameters(volume)?;
    let result = match axes {
        FloatAxes::Single(axes) => {
            let views = volume_axes(&axes)?;
            py.allow_threads(|| merge_geometry::volume_coordinate(views, volume, minimum_span))
        }
        FloatAxes::Double(axes) => {
            let views = volume_axes(&axes)?;
            py.allow_threads(|| merge_geometry::volume_coordinate(views, volume, minimum_span))
        }
    }
    .map_err(value_error)?;
    Ok(result.into_pyarray_bound(py))
}

#[pyfunction]
pub fn merge_volume_mask<'py>(
    py: Python<'py>,
    axes: FloatAxes<'py>,
    volume: VolumeParameters,
    subtract: Option<VolumeParameters>,
) -> PyResult<Bound<'py, PyArrayDyn<bool>>> {
    let volume = volume_from_parameters(volume)?;
    let subtract = subtract.map(volume_from_parameters).transpose()?;
    let result = match axes {
        FloatAxes::Single(axes) => {
            let views = volume_axes(&axes)?;
            py.allow_threads(|| merge_geometry::volume_mask(views, volume, subtract))
        }
        FloatAxes::Double(axes) => {
            let views = volume_axes(&axes)?;
            py.allow_threads(|| merge_geometry::volume_mask(views, volume, subtract))
        }
    }
    .map_err(value_error)?;
    Ok(result.into_pyarray_bound(py))
}

#[pyfunction]
pub fn merge_range_mask<'py>(
    py: Python<'py>,
    axes: FloatAxes<'py>,
    center: [f64; 3],
    range: (f64, f64),
    half_height: f64,
) -> PyResult<Bound<'py, PyArrayDyn<bool>>> {
    let result = match axes {
        FloatAxes::Single(axes) => {
            let views = volume_axes(&axes)?;
            py.allow_threads(|| merge_geometry::range_mask(views, center, range, half_height))
        }
        FloatAxes::Double(axes) => {
            let views = volume_axes(&axes)?;
            py.allow_threads(|| merge_geometry::range_mask(views, center, range, half_height))
        }
    }
    .map_err(value_error)?;
    Ok(result.into_pyarray_bound(py))
}
