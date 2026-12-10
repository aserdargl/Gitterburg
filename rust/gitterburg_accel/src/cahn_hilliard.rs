use gitterburg_core::cahn_hilliard::{self, SpectralStep, WaveNumbers};
use ndarray::{ArrayView1, Ix1};
use numpy::{Complex64, IntoPyArray, PyArrayDyn, PyReadonlyArrayDyn};
use pyo3::prelude::*;

use crate::{field_merge::aligned_view, value_error};

#[pyfunction]
pub fn cahn_hilliard_chemical_bulk<'py>(
    py: Python<'py>,
    field: PyReadonlyArrayDyn<'py, f64>,
) -> PyResult<Option<(Bound<'py, PyArrayDyn<f64>>, f64)>> {
    let field = aligned_view(&field)?;
    let chemical = py.allow_threads(|| cahn_hilliard::chemical_bulk(field));
    Ok(chemical.map(|(bulk, curvature)| (bulk.into_pyarray_bound(py), curvature)))
}

#[derive(FromPyObject)]
pub enum WaveGrid<'py> {
    Dense(PyReadonlyArrayDyn<'py, f64>),
    Separable([PyReadonlyArrayDyn<'py, f64>; 3]),
}

#[pyfunction]
pub fn cahn_hilliard_step_spectrum<'py>(
    py: Python<'py>,
    field: PyReadonlyArrayDyn<'py, Complex64>,
    bulk: PyReadonlyArrayDyn<'py, Complex64>,
    waves: WaveGrid<'py>,
    time_mobility: f64,
    epsilon_squared: f64,
    stabilization: f64,
) -> PyResult<Option<Bound<'py, PyArrayDyn<Complex64>>>> {
    let step = SpectralStep {
        time_mobility,
        epsilon_squared,
        stabilization,
    };
    let field = aligned_view(&field)?;
    let bulk = aligned_view(&bulk)?;
    let spectrum = match waves {
        WaveGrid::Dense(waves) => {
            let grid = WaveNumbers::Dense(aligned_view(&waves)?);
            py.allow_threads(|| cahn_hilliard::step_spectrum(field, bulk, grid, step))
        }
        WaveGrid::Separable([x, y, z]) => {
            let grid = WaveNumbers::Separable([wave_axis(&x)?, wave_axis(&y)?, wave_axis(&z)?]);
            py.allow_threads(|| cahn_hilliard::step_spectrum(field, bulk, grid, step))
        }
    }
    .map_err(value_error)?;
    Ok(spectrum.map(|values| values.into_pyarray_bound(py)))
}

fn wave_axis<'a>(axis: &'a PyReadonlyArrayDyn<'_, f64>) -> PyResult<ArrayView1<'a, f64>> {
    aligned_view(axis)?
        .into_dimensionality::<Ix1>()
        .map_err(|_| value_error("Wave axes must be one-dimensional."))
}
