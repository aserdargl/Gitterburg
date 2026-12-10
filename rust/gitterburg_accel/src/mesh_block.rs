use gitterburg_core::mesh_block;
use numpy::{
    IntoPyArray, PyArray1, PyArray2, PyReadonlyArray1, PyReadonlyArray2, PyReadonlyArray3,
    PyUntypedArrayMethods,
};
use pyo3::prelude::*;

use crate::value_error;

#[pyfunction]
pub fn group_mesh_block_vertices<'py>(
    py: Python<'py>,
    keys: PyReadonlyArray2<'py, u8>,
) -> PyResult<(Bound<'py, PyArray1<usize>>, Bound<'py, PyArray1<i32>>)> {
    if keys.shape()[1] != 3 * size_of::<f64>() {
        return Err(value_error("Invalid mesh block keys."));
    }
    let keys = keys.as_slice()?;
    let groups = py
        .allow_threads(|| mesh_block::group_vertices(keys))
        .map_err(value_error)?;
    Ok((
        groups.first.into_pyarray_bound(py),
        groups.inverse.into_pyarray_bound(py),
    ))
}

#[pyfunction]
pub fn compact_welded_mesh_block<'py>(
    py: Python<'py>,
    vertices: PyReadonlyArray2<'py, f64>,
    faces: PyReadonlyArray2<'py, i32>,
    inverse: PyReadonlyArray1<'py, i32>,
) -> PyResult<(Bound<'py, PyArray1<usize>>, Bound<'py, PyArray2<i32>>)> {
    if vertices.shape()[1] != 3 || faces.shape()[1] != 3 {
        return Err(value_error(
            "Expected three coordinates and three indices per triangle.",
        ));
    }
    let (vertices, _) = vertices.as_slice()?.as_chunks::<3>();
    let (faces, _) = faces.as_slice()?.as_chunks::<3>();
    let inverse = inverse.as_slice()?;
    let result = py
        .allow_threads(|| mesh_block::compact_welded_block(vertices, faces, inverse))
        .map_err(value_error)?;
    let faces = ndarray::Array2::from_shape_vec((result.faces.len() / 3, 3), result.faces)
        .map_err(|_| value_error("Invalid mesh block faces."))?;
    Ok((
        result.used.into_pyarray_bound(py),
        faces.into_pyarray_bound(py),
    ))
}

type FaceTopology<'py> = (
    Bound<'py, PyArray2<i32>>,
    Bound<'py, PyArray1<i32>>,
    Bound<'py, PyArray1<i32>>,
    Bound<'py, PyArray1<i32>>,
    usize,
);

#[pyfunction]
pub fn mesh_block_face_topology<'py>(
    py: Python<'py>,
    faces: PyReadonlyArray2<'py, i32>,
) -> PyResult<FaceTopology<'py>> {
    if faces.shape()[1] != 3 {
        return Err(value_error("Each mesh block face must have three indices."));
    }
    let faces = faces.as_slice()?;
    let result = py
        .allow_threads(|| mesh_block::face_topology(faces))
        .map_err(value_error)?;
    let edges = ndarray::Array2::from_shape_vec((result.counts.len(), 2), result.edges)
        .map_err(|_| value_error("Invalid mesh block edges."))?;
    Ok((
        edges.into_pyarray_bound(py),
        result.counts.into_pyarray_bound(py),
        result.balances.into_pyarray_bound(py),
        result.components.into_pyarray_bound(py),
        result.component_count,
    ))
}

#[pyfunction]
pub fn mesh_block_seam_edge_routes<'py>(
    py: Python<'py>,
    vertices: PyReadonlyArray2<'py, f64>,
    edges: PyReadonlyArray2<'py, i32>,
    can_match_previous: PyReadonlyArray1<'py, bool>,
    previous_bounds: PyReadonlyArray3<'py, f64>,
    future_bounds: PyReadonlyArray3<'py, f64>,
) -> PyResult<(Bound<'py, PyArray1<bool>>, Bound<'py, PyArray1<bool>>)> {
    if vertices.shape()[1] != 3
        || edges.shape()[1] != 2
        || previous_bounds.shape()[1..] != [2, 3]
        || future_bounds.shape()[1..] != [2, 3]
    {
        return Err(value_error("Invalid mesh block seam geometry."));
    }
    let (vertices, _) = vertices.as_slice()?.as_chunks::<3>();
    let (edges, _) = edges.as_slice()?.as_chunks::<2>();
    let flags = can_match_previous.as_slice()?;
    let (previous, _) = previous_bounds.as_slice()?.as_chunks::<3>();
    let (previous, _) = previous.as_chunks::<2>();
    let (future, _) = future_bounds.as_slice()?.as_chunks::<3>();
    let (future, _) = future.as_chunks::<2>();
    let (previous, future) = py
        .allow_threads(|| mesh_block::seam_edge_routes(vertices, edges, flags, previous, future))
        .map_err(value_error)?;
    Ok((
        previous.into_pyarray_bound(py),
        future.into_pyarray_bound(py),
    ))
}
