use gitterburg_core::voxel_connectivity::{self, LabeledTile};
use ndarray::{Array2, ArrayView, Dimension};
use numpy::{Element, IntoPyArray, PyArray2, PyArray3, PyReadonlyArrayDyn};
use pyo3::prelude::*;

use crate::{field_merge::aligned_view, value_error};

type PyLabeledTile<'py> = (Bound<'py, PyArray3<i64>>, Bound<'py, PyArray2<i64>>);

#[pyfunction]
pub fn label_voxel_tile<'py>(
    py: Python<'py>,
    solid: PyReadonlyArrayDyn<'py, bool>,
    origin: [usize; 3],
    volume_shape: [usize; 3],
    first_id: i64,
    plate_axis: usize,
    plate: usize,
) -> PyResult<PyLabeledTile<'py>> {
    let solid = voxel_view(&solid)?;
    let LabeledTile { labels, components } = py
        .allow_threads(|| {
            voxel_connectivity::label_tile(solid, origin, volume_shape, first_id, plate_axis, plate)
        })
        .map_err(value_error)?;
    let count = components.len();
    let properties = Array2::from_shape_vec(
        (count, 3),
        components
            .into_iter()
            .flat_map(|component| {
                [
                    component.size,
                    i64::from(component.on_plate),
                    component.first_voxel,
                ]
            })
            .collect(),
    )
    .map_err(|_| value_error("Invalid voxel component properties."))?;
    Ok((
        labels.into_pyarray_bound(py),
        properties.into_pyarray_bound(py),
    ))
}

#[pyfunction]
pub fn voxel_seam_pairs<'py>(
    py: Python<'py>,
    previous: PyReadonlyArrayDyn<'py, i64>,
    current: PyReadonlyArrayDyn<'py, i64>,
) -> PyResult<Bound<'py, PyArray2<i64>>> {
    let previous = voxel_view(&previous)?;
    let current = voxel_view(&current)?;
    let pairs = py
        .allow_threads(|| voxel_connectivity::seam_pairs(previous, current))
        .map_err(value_error)?;
    let rows = Array2::from_shape_vec((pairs.len(), 2), pairs.into_iter().flatten().collect())
        .map_err(|_| value_error("Invalid voxel seam pairs."))?;
    Ok(rows.into_pyarray_bound(py))
}

type BridgeRow = (i64, f64, i64, i64);

#[pyfunction]
pub fn voxel_bridge_candidates(
    py: Python<'_>,
    labels: PyReadonlyArrayDyn<'_, i64>,
    distances: PyReadonlyArrayDyn<'_, f64>,
    destinations: PyReadonlyArrayDyn<'_, i64>,
    origin: [usize; 3],
    volume_shape: [usize; 3],
    anchor: i64,
) -> PyResult<Vec<BridgeRow>> {
    let labels = voxel_view(&labels)?;
    let distances = voxel_view(&distances)?;
    let destinations = voxel_view(&destinations)?;
    let rows = py
        .allow_threads(|| {
            voxel_connectivity::bridge_candidates(
                labels,
                distances,
                destinations,
                origin,
                volume_shape,
                anchor,
            )
        })
        .map_err(value_error)?;
    Ok(rows
        .into_iter()
        .map(|row| (row.component, row.distance, row.start, row.end))
        .collect())
}

#[pyfunction]
pub fn add_voxel_bridge_halo<'py>(
    py: Python<'py>,
    solid: PyReadonlyArrayDyn<'py, bool>,
    halo: PyReadonlyArrayDyn<'py, bool>,
) -> PyResult<(Bound<'py, PyArray3<bool>>, usize)> {
    let solid = voxel_view(&solid)?;
    let halo = voxel_view(&halo)?;
    let (solid, added) = py
        .allow_threads(|| voxel_connectivity::add_bridge_halo(solid, halo))
        .map_err(value_error)?;
    Ok((solid.into_pyarray_bound(py), added))
}

fn voxel_view<'a, T: Element, D: Dimension>(
    array: &'a PyReadonlyArrayDyn<'_, T>,
) -> PyResult<ArrayView<'a, T, D>> {
    aligned_view(array)?
        .into_dimensionality::<D>()
        .map_err(|_| value_error("Unexpected voxel connectivity input rank."))
}
