use gitterburg_core::sample_matrix::CartesianSampleMatrix;
use pyo3::{exceptions::PyIndexError, prelude::*};

use crate::value_error;

#[pyclass(frozen, name = "CartesianSampleMatrix")]
pub struct PyCartesianSampleMatrix {
    matrix: CartesianSampleMatrix,
}

#[pymethods]
impl PyCartesianSampleMatrix {
    #[new]
    fn new(level_counts: Vec<usize>, max_rows: usize) -> PyResult<Self> {
        let matrix = CartesianSampleMatrix::new(level_counts, max_rows)
            .map_err(|message| value_error(&message))?;
        Ok(Self { matrix })
    }

    #[getter]
    fn row_count(&self) -> usize {
        self.matrix.row_count()
    }

    fn levels(&self, row: usize) -> PyResult<Vec<usize>> {
        self.matrix
            .levels(row)
            .ok_or_else(|| PyIndexError::new_err(row))
    }
}
