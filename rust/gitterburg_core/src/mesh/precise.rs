//! Double-precision processing for Morph and other precisely contoured meshes.

use super::{
    compact_mesh, root, triangle_edge_keys, triangle_normal, union, unique_vertices, validate_mesh,
};
use std::collections::HashMap;

type TriangleMesh = (Vec<f64>, Vec<i32>);

fn triangle(vertices: &[f64], face: &[i32]) -> [[f64; 3]; 3] {
    std::array::from_fn(|i| {
        let offset = face[i] as usize * 3;
        [vertices[offset], vertices[offset + 1], vertices[offset + 2]]
    })
}

fn face_six_volume(vertices: &[f64], face: &[i32]) -> f64 {
    let [a, b, c] = triangle(vertices, face);
    triangle_normal(a, b, c)[0] * (a[0] + b[0] + c[0])
}

/// Integrate the oriented surface along X, including open partition fragments.
pub fn signed_volume(vertices: &[f64], faces: &[i32]) -> Result<f64, String> {
    validate_mesh(vertices, faces)?;
    Ok(faces
        .chunks_exact(3)
        .map(|face| face_six_volume(vertices, face))
        .sum::<f64>()
        / 6.0)
}

/// Collapse the exterior seal onto the specimen planes and weld the boundary.
pub fn clip_morph_mesh(
    vertices: &[f64],
    faces: &[i32],
    dimensions: [f64; 3],
) -> Result<TriangleMesh, String> {
    validate_mesh(vertices, faces)?;
    if !dimensions.into_iter().all(|v| v.is_finite() && v > 0.0) {
        return Err("Invalid Morph dimensions.".into());
    }
    const SCALE: f64 = 10_000_000.0;
    let keys: Vec<_> = vertices
        .chunks_exact(3)
        .map(|point| {
            std::array::from_fn(|axis| {
                let coordinate = point[axis].clamp(0.0, dimensions[axis]);
                let rounded = (coordinate * SCALE).round_ties_even() / SCALE;
                if rounded == 0.0 {
                    0
                } else {
                    rounded.to_bits() as i64
                }
            })
        })
        .collect();
    let (unique, remap) = unique_vertices(&keys);
    let vertices: Vec<_> = unique
        .iter()
        .flat_map(|&i| keys[i].map(|bits| f64::from_bits(bits as u64)))
        .collect();
    let mut kept = Vec::with_capacity(faces.len());
    for face in faces.chunks_exact(3) {
        let face: [i32; 3] = std::array::from_fn(|i| remap[face[i] as usize]);
        let [a, b, c] = triangle(&vertices, &face);
        if triangle_normal(a, b, c) != [0.0; 3] {
            kept.extend(face);
        }
    }
    Ok(compact_mesh(&vertices, &kept))
}

/// Apply half-open cell ownership after clipping triangles onto the boundary.
pub fn crop_partition_surface(
    vertices: &[f64],
    faces: &[i32],
    lower: [f64; 3],
    upper: [f64; 3],
    lower_active: [bool; 3],
    upper_active: [bool; 3],
) -> Result<TriangleMesh, String> {
    validate_mesh(vertices, faces)?;
    let kept: Vec<_> = faces
        .chunks_exact(3)
        .filter(|face| {
            let [a, b, c] = triangle(vertices, face);
            (0..3).all(|axis| {
                let center = (a[axis] + b[axis] + c[axis]) / 3.0;
                (!lower_active[axis] || center >= lower[axis])
                    && (!upper_active[axis] || center < upper[axis])
            })
        })
        .flatten()
        .copied()
        .collect();
    Ok(compact_mesh(vertices, &kept))
}

/// Retain the shell with the greatest oriented volume.
pub fn retain_morph_body(
    vertices: &[f64],
    faces: &[i32],
) -> Result<Option<(TriangleMesh, usize)>, String> {
    validate_mesh(vertices, faces)?;
    let labels = manifold_face_components(faces);
    let mut volumes = vec![None; labels.len()];
    for (face, &label) in faces.chunks_exact(3).zip(&labels) {
        *volumes[label].get_or_insert(0.0) += face_six_volume(vertices, face);
    }
    let mut components = labels
        .iter()
        .filter_map(|&id| volumes[id].take().map(|value| (id, value)));
    let Some((mut largest, mut volume)) = components.next() else {
        return Ok(None);
    };
    let mut removed = 0;
    for (id, value) in components {
        removed += 1;
        if value > volume {
            largest = id;
            volume = value;
        }
    }
    if removed == 0 {
        return Ok(None);
    }
    let kept: Vec<_> = faces
        .chunks_exact(3)
        .zip(&labels)
        .filter(|(_, label)| **label == largest)
        .flat_map(|(face, _)| face.iter().copied())
        .collect();
    Ok(Some((compact_mesh(vertices, &kept), removed)))
}

fn manifold_face_components(faces: &[i32]) -> Vec<usize> {
    let count = faces.len() / 3;
    let mut parents: Vec<_> = (0..count).collect();
    let mut edges: HashMap<_, [usize; 2]> = HashMap::new();
    let missing = usize::MAX;
    for (id, face) in faces.chunks_exact(3).enumerate() {
        for edge in triangle_edge_keys(face) {
            let pair = edges.entry(edge).or_insert([missing; 2]);
            match *pair {
                [_, right] if right != missing => pair[0] = missing,
                [left, _] if left != missing => pair[1] = id,
                _ => pair[0] = id,
            }
        }
    }
    for [left, right] in edges.into_values() {
        if left != missing && right != missing {
            union(&mut parents, left, right);
        }
    }
    (0..count).map(|i| root(&mut parents, i)).collect()
}
