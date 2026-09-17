use numpy::PyReadonlyArrayDyn;
use pyo3::prelude::*;
use rayon::prelude::*;

use crate::AXIS_COUNT;

/// Mesh coordinates accepted without reducing double precision inputs.
#[derive(FromPyObject)]
pub enum MeshVertices<'py> {
    Single(PyReadonlyArrayDyn<'py, f32>),
    Double(PyReadonlyArrayDyn<'py, f64>),
}

/// Calculate surface area with double precision edge and cross products.
pub fn surface_area_value(
    faces: PyReadonlyArrayDyn<'_, i32>,
    vertices: MeshVertices<'_>,
) -> PyResult<f64> {
    let faces = faces.as_slice()?;
    match vertices {
        MeshVertices::Single(values) => area_sum(faces, values.as_slice()?),
        MeshVertices::Double(values) => area_sum(faces, values.as_slice()?),
    }
}

fn area_sum<T: Copy + Into<f64> + Sync>(faces: &[i32], vertices: &[T]) -> PyResult<f64> {
    if faces
        .iter()
        .any(|&index| index < 0 || index as usize >= vertices.len() / AXIS_COUNT)
    {
        return Err(crate::value_error(
            "Face index is outside the vertex array.",
        ));
    }
    Ok(faces
        .par_chunks_exact(AXIS_COUNT)
        .map(|face| triangle_area(face, vertices))
        .sum())
}

fn triangle_area<T: Copy + Into<f64>>(face: &[i32], vertices: &[T]) -> f64 {
    let a = vertex(face[0], vertices);
    let b = vertex(face[1], vertices);
    let c = vertex(face[2], vertices);
    let edge_a = [b[0] - a[0], b[1] - a[1], b[2] - a[2]];
    let edge_b = [c[0] - a[0], c[1] - a[1], c[2] - a[2]];
    let cross = cross(edge_a, edge_b);
    0.5 * (cross[0].powi(2) + cross[1].powi(2) + cross[2].powi(2)).sqrt()
}

fn vertex<T: Copy + Into<f64>>(index: i32, vertices: &[T]) -> [f64; AXIS_COUNT] {
    let start = index as usize * AXIS_COUNT;
    [
        vertices[start].into(),
        vertices[start + 1].into(),
        vertices[start + 2].into(),
    ]
}

fn cross(a: [f64; AXIS_COUNT], b: [f64; AXIS_COUNT]) -> [f64; AXIS_COUNT] {
    [
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    ]
}
