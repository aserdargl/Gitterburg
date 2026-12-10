use gitterburg_core::porous_tile;
use ndarray::{ArrayView3, Ix3};
use numpy::{
    Element, IntoPyArray, PyArray3, PyArrayDyn, PyReadonlyArray2, PyReadonlyArrayDyn,
    PyUntypedArrayMethods,
};
use pyo3::prelude::*;

use crate::{
    field_merge::{aligned_view, FloatMergeArray},
    fusion_tile::morphology,
    tpms_tile::{contour_and_clean, Tile},
    value_error,
};

fn view3<'a, T: Element>(array: &'a PyReadonlyArrayDyn<'_, T>) -> PyResult<ArrayView3<'a, T>> {
    aligned_view(array)?
        .into_dimensionality::<Ix3>()
        .map_err(|_| value_error("Expected a three-dimensional Porous field."))
}

#[pyfunction]
pub fn porous_voronoi_gap<'py>(
    py: Python<'py>,
    coordinates: [PyReadonlyArrayDyn<'py, f32>; 3],
    seeds: PyReadonlyArray2<'py, f32>,
) -> PyResult<Bound<'py, PyArray3<f32>>> {
    if seeds.shape()[1] != 3 {
        return Err(value_error("Expected three coordinates per Voronoi seed."));
    }
    let [x, y, z] = &coordinates;
    let coordinates = [view3(x)?, view3(y)?, view3(z)?];
    let (seeds, _) = seeds.as_slice()?.as_chunks::<3>();
    let field = py
        .allow_threads(|| porous_tile::voronoi_gap(coordinates, seeds))
        .map_err(value_error)?;
    Ok(field.into_pyarray_bound(py))
}

#[pyfunction]
pub fn finish_porous_tile<'py>(
    py: Python<'py>,
    field: PyReadonlyArrayDyn<'py, f32>,
    boundary: PyReadonlyArrayDyn<'py, f32>,
    threshold: f32,
    kind: &str,
    contour: &Bound<'py, PyAny>,
) -> PyResult<Tile<'py>> {
    let field = aligned_view(&field)?;
    let boundary = aligned_view(&boundary)?;
    let kind = morphology(kind)?;
    let signed = py
        .allow_threads(|| porous_tile::signed_field(field, boundary, threshold, kind))
        .map_err(value_error)?
        .into_dimensionality::<Ix3>()
        .map_err(|_| value_error("Invalid signed Porous field."))?
        .into_pyarray_bound(py);
    contour_and_clean(py, signed, contour)
}

#[pyfunction]
pub fn porous_threshold_binary<'py>(
    py: Python<'py>,
    field: FloatMergeArray<'py>,
    mask: PyReadonlyArrayDyn<'py, bool>,
    threshold: f64,
) -> PyResult<Bound<'py, PyArrayDyn<bool>>> {
    let mask = aligned_view(&mask)?;
    let binary = match &field {
        FloatMergeArray::Single(field) => {
            let field = aligned_view(field)?;
            py.allow_threads(|| porous_tile::threshold_binary(field, mask, threshold as f32))
        }
        FloatMergeArray::Double(field) => {
            let field = aligned_view(field)?;
            py.allow_threads(|| porous_tile::threshold_binary(field, mask, threshold))
        }
    }
    .map_err(value_error)?;
    Ok(binary.into_pyarray_bound(py))
}

#[pyfunction]
pub fn finish_binary_porous_tile<'py>(
    py: Python<'py>,
    core: PyReadonlyArrayDyn<'py, bool>,
    mask: PyReadonlyArrayDyn<'py, bool>,
    layer: PyReadonlyArrayDyn<'py, bool>,
    contour: &Bound<'py, PyAny>,
) -> PyResult<(Bound<'py, PyArray3<bool>>, Tile<'py>)> {
    let core = view3(&core)?;
    let mask = view3(&mask)?;
    let layer = view3(&layer)?;
    let (valid, signed) = py
        .allow_threads(|| porous_tile::binary_surface(core, mask, layer))
        .map_err(value_error)?;
    let tile = contour_and_clean(py, signed.into_pyarray_bound(py), contour)?;
    Ok((valid.into_pyarray_bound(py), tile))
}
