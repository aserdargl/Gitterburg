use gitterburg_core::disk_fft::AxisFft;
use ndarray::{ArrayView3, Ix3};
use numpy::{Complex32, Complex64, Element, IntoPyArray, PyReadonlyArrayDyn};
use pyo3::prelude::*;

use crate::{field_merge::aligned_view, value_error};

enum FftPlan {
    Single(AxisFft<f32>),
    Double(AxisFft<f64>),
}

#[derive(FromPyObject)]
enum FftValues<'py> {
    RealSingle(PyReadonlyArrayDyn<'py, f32>),
    RealDouble(PyReadonlyArrayDyn<'py, f64>),
    ComplexSingle(PyReadonlyArrayDyn<'py, Complex32>),
    ComplexDouble(PyReadonlyArrayDyn<'py, Complex64>),
}

#[pyclass(module = "gitterburg_accel", name = "DiskFftPlan")]
pub struct PyDiskFftPlan {
    plan: FftPlan,
}

#[pymethods]
impl PyDiskFftPlan {
    #[new]
    fn new(py: Python<'_>, length: usize, component_bytes: usize, inverse: bool) -> PyResult<Self> {
        let plan = match component_bytes {
            4 => py
                .allow_threads(|| AxisFft::new(length, inverse))
                .map(FftPlan::Single),
            8 => py
                .allow_threads(|| AxisFft::new(length, inverse))
                .map(FftPlan::Double),
            _ => {
                return Err(value_error(
                    "Disk FFT precision must be float32 or float64.",
                ))
            }
        }
        .map_err(value_error)?;
        Ok(Self { plan })
    }

    fn transform(&self, py: Python<'_>, values: FftValues<'_>, axis: usize) -> PyResult<PyObject> {
        match (&self.plan, values) {
            (FftPlan::Single(plan), FftValues::RealSingle(values)) => {
                let view = volume_view(&values)?;
                let output = py
                    .allow_threads(|| plan.transform_real(view, axis))
                    .map_err(value_error)?;
                Ok(output.into_pyarray_bound(py).into_py(py))
            }
            (FftPlan::Double(plan), FftValues::RealDouble(values)) => {
                let view = volume_view(&values)?;
                let output = py
                    .allow_threads(|| plan.transform_real(view, axis))
                    .map_err(value_error)?;
                Ok(output.into_pyarray_bound(py).into_py(py))
            }
            (FftPlan::Single(plan), FftValues::ComplexSingle(values)) => {
                let view = volume_view(&values)?;
                let output = py
                    .allow_threads(|| plan.transform_complex(view, axis))
                    .map_err(value_error)?;
                Ok(output.into_pyarray_bound(py).into_py(py))
            }
            (FftPlan::Double(plan), FftValues::ComplexDouble(values)) => {
                let view = volume_view(&values)?;
                let output = py
                    .allow_threads(|| plan.transform_complex(view, axis))
                    .map_err(value_error)?;
                Ok(output.into_pyarray_bound(py).into_py(py))
            }
            _ => Err(value_error("FFT batch precision does not match the plan.")),
        }
    }
}

fn volume_view<'a, T: Element>(
    array: &'a PyReadonlyArrayDyn<'_, T>,
) -> PyResult<ArrayView3<'a, T>> {
    aligned_view(array)?
        .into_dimensionality::<Ix3>()
        .map_err(|_| value_error("FFT batches must be three-dimensional."))
}
