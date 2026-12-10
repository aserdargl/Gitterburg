use gitterburg_core::fusion_tile::{self, FieldViews, Morphology};
use numpy::{IntoPyArray, PyArrayDyn, PyReadonlyArrayDyn};
use pyo3::prelude::*;

use crate::{
    field_merge::{aligned_view, FloatMergeArray},
    value_error,
};

type PythonFields<'py> = [Bound<'py, PyArrayDyn<f32>>; 3];

pub(crate) fn morphology(kind: &str) -> PyResult<Morphology> {
    match kind {
        "Surface" => Ok(Morphology::Surface),
        "Sheet" => Ok(Morphology::Sheet),
        "Phase A" => Ok(Morphology::PhaseA),
        "Phase B" => Ok(Morphology::PhaseB),
        _ => Err(value_error("Unknown Fusion morphology.")),
    }
}

fn views<'a>(
    [raw, threshold, signed]: &'a [PyReadonlyArrayDyn<'_, f32>; 3],
) -> PyResult<FieldViews<'a>> {
    Ok([
        aligned_view(raw)?,
        aligned_view(threshold)?,
        aligned_view(signed)?,
    ])
}

#[pyfunction]
pub fn fusion_component_signed<'py>(
    py: Python<'py>,
    field: PyReadonlyArrayDyn<'py, f32>,
    threshold: f32,
    kind: &str,
    negative: bool,
) -> PyResult<Bound<'py, PyArrayDyn<f32>>> {
    let field = aligned_view(&field)?;
    let kind = morphology(kind)?;
    let signed =
        py.allow_threads(|| fusion_tile::component_signed(field, threshold, kind, negative));
    Ok(signed.into_pyarray_bound(py))
}

#[pyfunction]
pub fn interpolate_fusion_fields<'py>(
    py: Python<'py>,
    left: [PyReadonlyArrayDyn<'py, f32>; 3],
    right: [PyReadonlyArrayDyn<'py, f32>; 3],
    weight: FloatMergeArray<'py>,
) -> PyResult<PythonFields<'py>> {
    let left = views(&left)?;
    let right = views(&right)?;
    let fields = match &weight {
        FloatMergeArray::Single(weight) => {
            let weight = aligned_view(weight)?;
            py.allow_threads(|| fusion_tile::interpolate_single(left, right, weight))
        }
        FloatMergeArray::Double(weight) => {
            let weight = aligned_view(weight)?;
            py.allow_threads(|| fusion_tile::interpolate_double(left, right, weight))
        }
    }
    .map_err(value_error)?;
    Ok(fields.map(|field| field.into_pyarray_bound(py)))
}

#[pyfunction]
pub fn mask_fusion_fields<'py>(
    py: Python<'py>,
    fields: [PyReadonlyArrayDyn<'py, f32>; 3],
    mask: PyReadonlyArrayDyn<'py, bool>,
    kind: Option<&str>,
) -> PyResult<PythonFields<'py>> {
    let fields = views(&fields)?;
    let mask = aligned_view(&mask)?;
    let kind = kind.map(morphology).transpose()?;
    let fields = py
        .allow_threads(|| fusion_tile::mask_fields(fields, mask, kind))
        .map_err(value_error)?;
    Ok(fields.map(|field| field.into_pyarray_bound(py)))
}
