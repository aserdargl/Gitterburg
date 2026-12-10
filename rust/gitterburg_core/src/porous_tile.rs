//! Numeric operations on bounded Porous fields and geometry inputs.

use ndarray::{Array3, ArrayD, ArrayView3, ArrayViewD, Axis, NdFloat, Zip};
use rayon::prelude::*;

use crate::fusion_tile::{clip_signed_value, Morphology};

const SHAPE_ERROR: &str = "Porous tile field shapes do not match.";

/// Match the CPU Voronoi field: round each Euclidean distance before subtracting.
pub fn voronoi_gap(
    [x, y, z]: [ArrayView3<'_, f32>; 3],
    seeds: &[[f32; 3]],
) -> Result<Array3<f32>, &'static str> {
    let shape = x.dim();
    if y.dim() != shape || z.dim() != shape {
        return Err(SHAPE_ERROR);
    }
    if seeds.len() < 2 || seeds.iter().flatten().any(|value| !value.is_finite()) {
        return Err("Voronoi requires at least two finite seeds.");
    }
    if x.is_empty() {
        return Ok(Array3::zeros(shape));
    }
    let seeds: Vec<_> = seeds.iter().map(|seed| seed.map(f64::from)).collect();
    let mut output = vec![0.0; x.len()];
    output
        .par_chunks_exact_mut(shape.1 * shape.2)
        .enumerate()
        .try_for_each(|(plane, output)| {
            let x = x.index_axis(Axis(0), plane);
            let y = y.index_axis(Axis(0), plane);
            let z = z.index_axis(Axis(0), plane);
            for (((&x, &y), &z), output) in x.iter().zip(y.iter()).zip(z.iter()).zip(output) {
                if !x.is_finite() || !y.is_finite() || !z.is_finite() {
                    return Err("Voronoi coordinates must be finite.");
                }
                *output = nearest_gap([x as f64, y as f64, z as f64], &seeds);
            }
            Ok(())
        })?;
    Array3::from_shape_vec(shape, output).map_err(|_| SHAPE_ERROR)
}

fn nearest_gap([x, y, z]: [f64; 3], seeds: &[[f64; 3]]) -> f32 {
    let mut first = f64::INFINITY;
    let mut second = f64::INFINITY;
    for &[sx, sy, sz] in seeds {
        let (dx, dy, dz) = (x - sx, y - sy, z - sz);
        let distance = dx * dx + dy * dy + dz * dz;
        if distance < first {
            (first, second) = (distance, first);
        } else if distance < second {
            second = distance;
        }
    }
    second.sqrt() as f32 - first.sqrt() as f32
}

pub fn signed_field(
    field: ArrayViewD<'_, f32>,
    boundary: ArrayViewD<'_, f32>,
    threshold: f32,
    morphology: Morphology,
) -> Result<ArrayD<f32>, &'static str> {
    if field.shape() != boundary.shape() {
        return Err(SHAPE_ERROR);
    }
    Ok(Zip::from(field)
        .and(boundary)
        .map_collect(|&value, &limit| {
            clip_signed_value(morphology.signed(value, threshold), limit)
        }))
}

pub fn threshold_binary<T: NdFloat>(
    field: ArrayViewD<'_, T>,
    mask: ArrayViewD<'_, bool>,
    threshold: T,
) -> Result<ArrayD<bool>, &'static str> {
    if field.shape() != mask.shape() {
        return Err(SHAPE_ERROR);
    }
    Ok(Zip::from(field)
        .and(mask)
        .map_collect(|&value, &inside| inside && value >= threshold))
}

pub fn binary_surface(
    core: ArrayView3<'_, bool>,
    mask: ArrayView3<'_, bool>,
    layer: ArrayView3<'_, bool>,
) -> Result<(Array3<bool>, Array3<f32>), &'static str> {
    let shape = core.dim();
    if mask.dim() != shape || layer.dim() != shape {
        return Err(SHAPE_ERROR);
    }
    let mut valid = Array3::from_elem(shape, false);
    let mut signed = Array3::zeros(shape);
    Zip::from(&mut valid)
        .and(&mut signed)
        .and(core)
        .and(mask)
        .and(layer)
        .for_each(|valid, signed, &solid, &inside, &layer| {
            *valid = inside || layer;
            *signed = if (inside && solid) || layer {
                -1.0
            } else {
                1.0
            };
        });
    Ok((valid, signed))
}
