//! Native field and surface operations for a precise TPMS partition.

use crate::{mesh_block::group_vertices, surface_stats::triangle_normal, tpms};
use rayon::prelude::*;

pub enum ThresholdLevels<'a> {
    Constant(f32),
    PerVoxel(&'a [f32]),
}

pub enum Threshold {
    Sheet,
    Lower,
    Upper,
}

/// Evaluate the TPMS and intersect its thresholded field with the part boundary.
pub fn signed_field(
    name: &str,
    axes: [&[f32]; 3],
    boundary: &[f32],
    threshold: Threshold,
    levels: ThresholdLevels<'_>,
) -> Option<Vec<f32>> {
    let [x, y, z] = axes;
    if axes.iter().any(|axis| axis.is_empty())
        || x.len().checked_mul(y.len())?.checked_mul(z.len())? != boundary.len()
        || matches!(levels, ThresholdLevels::PerVoxel(values) if values.len() != boundary.len())
    {
        return None;
    }
    let evaluate = tpms::evaluator_for(name)?;
    let signed = match threshold {
        Threshold::Sheet => evaluate_levels(axes, boundary, levels, |x, y, z, level| {
            evaluate(x, y, z).abs() - level
        }),
        Threshold::Lower => evaluate_levels(axes, boundary, levels, |x, y, z, level| {
            evaluate(x, y, z) - level
        }),
        Threshold::Upper => evaluate_levels(axes, boundary, levels, |x, y, z, level| {
            level - evaluate(x, y, z)
        }),
    };
    Some(signed)
}

fn evaluate_levels(
    axes: [&[f32]; 3],
    boundary: &[f32],
    levels: ThresholdLevels<'_>,
    evaluate: impl Fn(f32, f32, f32, f32) -> f32 + Sync,
) -> Vec<f32> {
    match levels {
        ThresholdLevels::Constant(level) => {
            evaluate_signed(axes, boundary, |x, y, z, _| evaluate(x, y, z, level))
        }
        ThresholdLevels::PerVoxel(levels) => evaluate_signed(axes, boundary, |x, y, z, index| {
            evaluate(x, y, z, levels[index])
        }),
    }
}

fn evaluate_signed(
    [x, y, z]: [&[f32]; 3],
    boundary: &[f32],
    evaluate: impl Fn(f32, f32, f32, usize) -> f32 + Sync,
) -> Vec<f32> {
    let plane_size = y.len() * z.len();
    let mut field = vec![0.0; boundary.len()];
    field
        .par_chunks_exact_mut(plane_size)
        .zip(boundary.par_chunks_exact(plane_size))
        .zip(x.par_iter())
        .enumerate()
        .for_each(|(plane, ((field, boundary), &x))| {
            for (row, ((line, boundary), &y)) in field
                .chunks_exact_mut(z.len())
                .zip(boundary.chunks_exact(z.len()))
                .zip(y)
                .enumerate()
            {
                let offset = plane * plane_size + row * z.len();
                for (column, ((output, &boundary), &z)) in
                    line.iter_mut().zip(boundary).zip(z).enumerate()
                {
                    let value = evaluate(x, y, z, offset + column);
                    *output = if value.is_nan() || value > boundary {
                        value
                    } else {
                        boundary
                    };
                }
            }
        });
    field
}

pub struct Ownership {
    pub lower: [f64; 3],
    pub upper: [f64; 3],
    pub lower_active: [bool; 3],
    pub upper_active: [bool; 3],
}

impl Ownership {
    fn includes(&self, [a, b, c]: [[f64; 3]; 3]) -> bool {
        (0..3).all(|axis| {
            let center = (a[axis] + b[axis] + c[axis]) / 3.0;
            (!self.lower_active[axis] || center >= self.lower[axis])
                && (!self.upper_active[axis] || center < self.upper[axis])
        })
    }
}

pub struct PreciseTileMesh {
    pub vertices: Vec<f64>,
    pub faces: Vec<i32>,
}

/// Remove exact zero-area faces, weld when required and keep owned faces in contour order.
pub fn clean_mesh(
    vertices: &[[f64; 3]],
    faces: &[[i32; 3]],
    ownership: Ownership,
) -> Result<PreciseTileMesh, &'static str> {
    if vertices.len() > i32::MAX as usize {
        return Err("TPMS tile has too many vertices.");
    }
    let mut kept = Vec::with_capacity(faces.len() * 3);
    let mut degenerate = false;
    for &[a, b, c] in faces {
        let [a_point, b_point, c_point] = [
            *vertices.get(a as usize).ok_or("Invalid TPMS tile face.")?,
            *vertices.get(b as usize).ok_or("Invalid TPMS tile face.")?,
            *vertices.get(c as usize).ok_or("Invalid TPMS tile face.")?,
        ];
        if triangle_normal(a_point, b_point, c_point) == [0.0; 3] {
            degenerate = true;
        } else if ownership.includes([a_point, b_point, c_point]) {
            kept.extend([a, b, c]);
        }
    }
    let mut output = Vec::new();
    if degenerate && !kept.is_empty() {
        // Match the precise fallback's bytewise key order and first coordinate.
        let keys: Vec<u8> = vertices
            .iter()
            .flatten()
            .flat_map(|&value| (value + 0.0).to_ne_bytes())
            .collect();
        let groups = group_vertices(&keys)?;
        for index in &mut kept {
            *index = groups.inverse[*index as usize];
        }
        compact(
            &mut kept,
            groups.first.into_iter().map(|index| vertices[index]),
            &mut output,
        );
    } else {
        compact(&mut kept, vertices.iter().copied(), &mut output);
    }
    Ok(PreciseTileMesh {
        vertices: output,
        faces: kept,
    })
}

fn compact(
    faces: &mut [i32],
    vertices: impl ExactSizeIterator<Item = [f64; 3]>,
    output: &mut Vec<f64>,
) {
    let mut map = vec![-1; vertices.len()];
    for &index in faces.iter() {
        map[index as usize] = 0;
    }
    for (index, vertex) in vertices.enumerate() {
        if map[index] == 0 {
            map[index] = (output.len() / 3) as i32;
            output.extend(vertex);
        }
    }
    for index in faces {
        *index = map[*index as usize];
    }
}
