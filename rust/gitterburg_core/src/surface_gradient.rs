use ndarray::ArrayView3;
use rayon::prelude::*;

use crate::{density::compare_f32, AXIS_COUNT};

const MIN_GRADIENT: f32 = 1e-9;
const NEAR_SURFACE_PERCENTILE: f64 = 20.0;
const MIN_SURFACE_SAMPLES: usize = 16;

/// Robust gradient median near the zero contour without dense derivative volumes.
pub fn surface_gradient_median(
    field: ArrayView3<'_, f32>,
    mask: ArrayView3<'_, bool>,
    [xs, ys, zs]: [&[f32]; AXIS_COUNT],
) -> Result<Option<f64>, &'static str> {
    let (nx, ny, nz) = field.dim();
    if mask.dim() != (nx, ny, nz) {
        return Err("Field and mask shapes must match.");
    }
    if xs.len() != nx || ys.len() != ny || zs.len() != nz {
        return Err("Axis lengths must match the field shape.");
    }
    if nx < 2 || ny < 2 || nz < 2 {
        return Ok(None);
    }

    let samples: Vec<(f32, f32)> = (0..nx)
        .into_par_iter()
        .flat_map_iter(|i| {
            let field = &field;
            let mask = &mask;
            (0..ny).flat_map(move |j| {
                (0..nz).filter_map(move |k| {
                    if !mask[[i, j, k]] {
                        return None;
                    }
                    let value = field[[i, j, k]];
                    if !value.is_finite() {
                        return None;
                    }
                    let gx = axis_derivative(
                        field[[i.saturating_sub(1), j, k]],
                        value,
                        neighbor_hi(field, i, nx, |m| [m, j, k]),
                        i,
                        nx,
                        xs,
                    );
                    let gy = axis_derivative(
                        field[[i, j.saturating_sub(1), k]],
                        value,
                        neighbor_hi(field, j, ny, |m| [i, m, k]),
                        j,
                        ny,
                        ys,
                    );
                    let gz = axis_derivative(
                        field[[i, j, k.saturating_sub(1)]],
                        value,
                        neighbor_hi(field, k, nz, |m| [i, j, m]),
                        k,
                        nz,
                        zs,
                    );
                    let magnitude = (gx * gx + gy * gy + gz * gz).sqrt();
                    if magnitude.is_finite() && magnitude > MIN_GRADIENT {
                        Some((value.abs(), magnitude))
                    } else {
                        None
                    }
                })
            })
        })
        .collect();

    Ok(robust_median(samples))
}

fn neighbor_hi<F>(
    field: &ndarray::ArrayView3<'_, f32>,
    index: usize,
    count: usize,
    locate: F,
) -> f32
where
    F: Fn(usize) -> [usize; AXIS_COUNT],
{
    let hi = if index + 1 < count { index + 1 } else { index };
    field[locate(hi)]
}

/// First-order (boundary) / non-uniform second-order (interior) derivative,
/// matching ``numpy.gradient(..., edge_order=1)`` with coordinate spacing.
fn axis_derivative(
    f_lo: f32,
    f_mid: f32,
    f_hi: f32,
    index: usize,
    count: usize,
    coords: &[f32],
) -> f32 {
    if index == 0 {
        return (f_hi - f_mid) / (coords[1] - coords[0]);
    }
    if index == count - 1 {
        return (f_mid - f_lo) / (coords[count - 1] - coords[count - 2]);
    }
    let dx1 = coords[index] - coords[index - 1];
    let dx2 = coords[index + 1] - coords[index];
    let a = -dx2 / (dx1 * (dx1 + dx2));
    let b = (dx2 - dx1) / (dx1 * dx2);
    let c = dx1 / (dx2 * (dx1 + dx2));
    a * f_lo + b * f_mid + c * f_hi
}

fn robust_median(samples: Vec<(f32, f32)>) -> Option<f64> {
    if samples.is_empty() {
        return None;
    }
    let mut abs_values: Vec<f32> = samples.iter().map(|(value, _)| *value).collect();
    abs_values.sort_by(compare_f32);
    let limit = percentile_linear(&abs_values, NEAR_SURFACE_PERCENTILE).max(1e-6);

    let mut near: Vec<f32> = samples
        .iter()
        .filter_map(|(value, grad)| ((*value as f64) <= limit).then_some(*grad))
        .collect();
    if near.len() < MIN_SURFACE_SAMPLES {
        near = samples.iter().map(|(_, grad)| *grad).collect();
    }
    near.sort_by(compare_f32);
    let robust = percentile_linear(&near, 50.0);
    if robust.is_finite() && robust > MIN_GRADIENT as f64 {
        Some(robust)
    } else {
        None
    }
}

/// Linear-interpolated percentile over a pre-sorted slice (NumPy default).
fn percentile_linear(sorted: &[f32], q: f64) -> f64 {
    let n = sorted.len();
    if n == 0 {
        return 0.0;
    }
    if n == 1 {
        return sorted[0] as f64;
    }
    let rank = q / 100.0 * (n - 1) as f64;
    let lower = rank.floor() as usize;
    let upper = rank.ceil() as usize;
    let frac = rank - lower as f64;
    let lo = sorted[lower] as f64;
    let hi = sorted[upper] as f64;
    lo + (hi - lo) * frac
}
