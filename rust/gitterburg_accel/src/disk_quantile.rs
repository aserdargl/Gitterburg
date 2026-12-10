use gitterburg_core::disk_quantile::{self, BatchVisitor, QuantileMethod, RadixFloat, ScanError};
use ndarray::{ArrayView1, Ix1};
use numpy::{Element, PyReadonlyArrayDyn};
use pyo3::prelude::*;

use crate::{field_merge::aligned_view, value_error};

#[pyfunction]
pub fn disk_volume_quantile(
    py: Python<'_>,
    item_size: usize,
    size: usize,
    target: usize,
    fraction: f64,
    method: &str,
    reader: &Bound<'_, PyAny>,
) -> PyResult<f64> {
    if target == 0 {
        return Err(value_error("The quantile batch size must be positive."));
    }
    let method = match method {
        "linear" => QuantileMethod::Linear,
        "inverted_cdf" => QuantileMethod::InvertedCdf,
        _ => return Err(value_error("Unsupported disk quantile method.")),
    };
    let result = match item_size {
        4 => disk_quantile::quantile::<f32, PyErr>(fraction, method, |visit| {
            read_batches(py, size, target, reader, visit)
        }),
        8 => disk_quantile::quantile::<f64, PyErr>(fraction, method, |visit| {
            read_batches(py, size, target, reader, visit)
        }),
        _ => {
            return Err(value_error(
                "Disk quantiles require float32 or float64 values.",
            ))
        }
    };
    result.map_err(|error| match error {
        ScanError::Read(error) => error,
        ScanError::InvalidInput(message) => value_error(message),
    })
}

type Batch<'py, T> = (
    PyReadonlyArrayDyn<'py, T>,
    Option<PyReadonlyArrayDyn<'py, bool>>,
);

fn read_batches<T: RadixFloat + Element + Sync>(
    py: Python<'_>,
    size: usize,
    target: usize,
    reader: &Bound<'_, PyAny>,
    visit: &mut BatchVisitor<'_, T>,
) -> Result<(), ScanError<PyErr>> {
    for start in (0..size).step_by(target) {
        let stop = start.saturating_add(target).min(size);
        let (batch, mask): Batch<'_, T> = reader
            .call1((start, stop))
            .and_then(|result| result.extract())
            .map_err(ScanError::Read)?;
        let values = batch_view(&batch).map_err(ScanError::Read)?;
        let mask = mask
            .as_ref()
            .map(batch_view)
            .transpose()
            .map_err(ScanError::Read)?;
        let values = batch_slice(&values).map_err(ScanError::InvalidInput)?;
        let mask = mask
            .as_ref()
            .map(batch_slice)
            .transpose()
            .map_err(ScanError::InvalidInput)?;
        if values.len() != stop - start {
            return Err(ScanError::InvalidInput(
                "Unexpected disk quantile batch length.",
            ));
        }
        if !py
            .allow_threads(|| visit(values, mask))
            .map_err(ScanError::InvalidInput)?
        {
            break;
        }
    }
    Ok(())
}

fn batch_view<'a, T: Element>(array: &'a PyReadonlyArrayDyn<'_, T>) -> PyResult<ArrayView1<'a, T>> {
    aligned_view(array)?
        .into_dimensionality::<Ix1>()
        .map_err(|_| value_error("Disk quantile batches must be one-dimensional."))
}

fn batch_slice<'a, T>(array: &'a ArrayView1<'_, T>) -> Result<&'a [T], &'static str> {
    array
        .as_slice()
        .ok_or("Disk quantile batches must be contiguous.")
}
