use std::fs::File;
use std::io::{BufWriter, Write};
use std::path::PathBuf;

use gitterburg_core::fea_export::{select_packed_cells, write_deck, Element, Solver};
use ndarray::Array2;
use numpy::{IntoPyArray, PyArray2, PyReadonlyArray1, PyReadonlyArray2, PyUntypedArrayMethods};
use pyo3::prelude::*;

use crate::value_error;

#[pyfunction]
pub fn write_fea_mesh(
    py: Python<'_>,
    path: PathBuf,
    solver: &str,
    heading: &str,
    points: PyReadonlyArray2<'_, f64>,
    cells: PyReadonlyArray2<'_, i64>,
) -> PyResult<()> {
    let solver = match solver {
        "abaqus" => Solver::Abaqus,
        "ansys" => Solver::Ansys,
        _ => return Err(value_error("Unsupported FEA solver.")),
    };
    if points.shape()[1] != 3 {
        return Err(value_error("FEA points must have three coordinates."));
    }
    if matches!(solver, Solver::Abaqus) && !heading.is_ascii() {
        return Err(value_error("Abaqus headings must be ASCII."));
    }
    let element = Element::from_width(cells.shape()[1])
        .ok_or_else(|| value_error("Unsupported FEA element width."))?;
    let (points, _) = points.as_slice()?.as_chunks::<3>();
    let cells = cells.as_slice()?;
    py.allow_threads(|| {
        let mut output = BufWriter::new(File::create(path)?);
        write_deck(&mut output, solver, element, heading, points, cells)?;
        output.flush()
    })?;
    Ok(())
}

#[pyfunction]
pub fn select_fea_cells<'py>(
    py: Python<'py>,
    cell_types: PyReadonlyArray1<'py, i64>,
    packed: PyReadonlyArray1<'py, i64>,
    target: i64,
    width: usize,
) -> PyResult<Bound<'py, PyArray2<i64>>> {
    if Element::from_width(width).is_none() {
        return Err(value_error("Unsupported FEA element width."));
    }
    let cell_types = cell_types.as_slice()?;
    let packed = packed.as_slice()?;
    let selected = py
        .allow_threads(|| select_packed_cells(cell_types, packed, target, width))
        .map_err(value_error)?;
    let rows = Array2::from_shape_vec((selected.len() / width, width), selected)
        .map_err(|_| value_error("Invalid FEA connectivity shape."))?;
    Ok(rows.into_pyarray_bound(py))
}
