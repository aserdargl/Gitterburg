use rayon::prelude::*;

use crate::AXIS_COUNT;

pub fn area_sum<T: Copy + Into<f64> + Sync>(
    faces: &[i32],
    vertices: &[T],
) -> Result<f64, &'static str> {
    if faces
        .iter()
        .any(|&index| index < 0 || index as usize >= vertices.len() / AXIS_COUNT)
    {
        return Err("Face index is outside the vertex array.");
    }
    Ok(faces
        .par_chunks_exact(AXIS_COUNT)
        .map(|face| triangle_area(face, vertices))
        .sum())
}

fn triangle_area<T: Copy + Into<f64>>(face: &[i32], vertices: &[T]) -> f64 {
    normal_area(face_normal(face, vertices))
}

fn face_normal<T: Copy + Into<f64>>(face: &[i32], vertices: &[T]) -> [f64; AXIS_COUNT] {
    let [a, b, c] = [face[0], face[1], face[2]].map(|index| vertex(index as usize, vertices));
    triangle_normal(a, b, c)
}

fn normal_area(normal: [f64; AXIS_COUNT]) -> f64 {
    0.5 * (normal[0].powi(2) + normal[1].powi(2) + normal[2].powi(2)).sqrt()
}

/// Accumulate one validation batch without allocating per-face working arrays.
pub fn triangle_batch_metrics(vertices: &[f64], faces: &[i32]) -> Result<(f64, usize), &'static str> {
    if vertices.len() % AXIS_COUNT != 0 || faces.len() % AXIS_COUNT != 0 {
        return Err("Expected three coordinates and three indices per triangle.");
    }
    let vertex_count = vertices.len() / AXIS_COUNT;
    let mut area = 0.0;
    let mut degenerate = 0;
    for face in faces.chunks_exact(AXIS_COUNT) {
        if face
            .iter()
            .any(|&index| index < 0 || index as usize >= vertex_count)
        {
            return Err("Face index is outside the vertex array.");
        }
        let normal = face_normal(face, vertices);
        area += normal_area(normal);
        degenerate += usize::from(normal == [0.0; AXIS_COUNT]);
    }
    Ok((area, degenerate))
}

pub(crate) fn triangle_normal(
    a: [f64; AXIS_COUNT],
    b: [f64; AXIS_COUNT],
    c: [f64; AXIS_COUNT],
) -> [f64; AXIS_COUNT] {
    let edge_a = [b[0] - a[0], b[1] - a[1], b[2] - a[2]];
    let edge_b = [c[0] - a[0], c[1] - a[1], c[2] - a[2]];
    cross(edge_a, edge_b)
}

fn vertex<T: Copy + Into<f64>>(index: usize, vertices: &[T]) -> [f64; AXIS_COUNT] {
    let start = index * AXIS_COUNT;
    [
        vertices[start].into(),
        vertices[start + 1].into(),
        vertices[start + 2].into(),
    ]
}

/// Detect exact zero-area triangles, subtracting and multiplying in float64.
pub fn zero_area_triangle_mask<T, I>(vertices: &[T], faces: &[I]) -> Result<Vec<bool>, &'static str>
where
    T: Copy + Into<f64> + Sync,
    I: Copy + Into<i64> + Sync,
{
    let vertex_count = (vertices.len() / AXIS_COUNT) as i64;
    if vertices.len() % AXIS_COUNT != 0 || faces.len() % AXIS_COUNT != 0 {
        return Err("Expected three coordinates and three indices per triangle.");
    }
    let resolve = |index: I| {
        let index = index.into();
        let index = if index < 0 {
            vertex_count + index
        } else {
            index
        };
        if (0..vertex_count).contains(&index) {
            Ok(vertex(index as usize, vertices))
        } else {
            Err("Face index is outside the vertex array.")
        }
    };
    faces
        .par_chunks_exact(AXIS_COUNT)
        .with_min_len(4096)
        .map(|face| {
            let normal = triangle_normal(resolve(face[0])?, resolve(face[1])?, resolve(face[2])?);
            Ok(normal == [0.0; AXIS_COUNT])
        })
        .collect()
}

fn cross(a: [f64; AXIS_COUNT], b: [f64; AXIS_COUNT]) -> [f64; AXIS_COUNT] {
    [
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    ]
}
