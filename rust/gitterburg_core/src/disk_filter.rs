//! Separable Gaussian filtering over a core tile of a disk-backed volume.

use ndarray::{Array3, ArrayView3, Axis, NdFloat, Slice};

use crate::merge_transition::scalar;

#[derive(Clone, Copy)]
pub enum BoundaryMode {
    Wrap,
    Reflect,
    Nearest,
    Constant,
}

/// Read just the lines intersecting the tile and their halos. The half-kernel
/// runs from the farthest offset to the center and is symmetric about zero.
pub fn gaussian_tile<T: NdFloat>(
    volume: ArrayView3<'_, T>,
    origin: [usize; 3],
    shape: [usize; 3],
    axis: usize,
    weights: &[f64],
    boundary: BoundaryMode,
) -> Result<Array3<T>, &'static str> {
    if axis >= shape.len() {
        return Err("Invalid Gaussian filter axis.");
    }
    let (&center_weight, pairs) = weights
        .split_last()
        .ok_or("The Gaussian kernel is empty.")?;
    let mut lines = volume.view();
    for (dimension, (&start, &length)) in origin.iter().zip(&shape).enumerate() {
        let size = volume.shape()[dimension];
        if start > size || length > size - start {
            return Err("Gaussian filter tile exceeds the volume bounds.");
        }
        if dimension != axis {
            lines.slice_axis_inplace(Axis(dimension), Slice::from(start..start + length));
        }
    }
    let mut output = Array3::zeros(shape);
    if output.is_empty() {
        return Ok(output);
    }
    let radius = pairs.len();
    let window = radius
        .checked_mul(2)
        .ok_or("Gaussian kernel is too large.")?;
    let buffered = shape[axis]
        .checked_add(window)
        .ok_or("Gaussian filter line is too large.")?;
    let start = origin[axis] as i128 - radius as i128;
    let axis_length = volume.shape()[axis] as i128;
    let neighbors: Vec<_> = (0..buffered)
        .map(|offset| boundary_index(start + offset as i128, axis_length, boundary))
        .collect();
    let mut line = vec![0.0; buffered];
    for (source, mut dest) in lines
        .lanes(Axis(axis))
        .into_iter()
        .zip(output.lanes_mut(Axis(axis)))
    {
        for (value, &neighbor) in line.iter_mut().zip(&neighbors) {
            *value = neighbor.map_or(0.0, |index| source[index].to_f64().unwrap());
        }
        for (value, samples) in dest.iter_mut().zip(line.windows(window + 1)) {
            let mut sum = samples[radius] * center_weight;
            for (offset, &weight) in pairs.iter().enumerate() {
                sum += (samples[offset] + samples[window - offset]) * weight;
            }
            *value = scalar::<T>(sum);
        }
    }
    Ok(output)
}

fn boundary_index(index: i128, length: i128, boundary: BoundaryMode) -> Option<usize> {
    if (0..length).contains(&index) {
        return Some(index as usize);
    }
    match boundary {
        BoundaryMode::Wrap => Some(index.rem_euclid(length) as usize),
        BoundaryMode::Reflect => {
            let period = length * 2;
            let offset = index.rem_euclid(period);
            Some(offset.min(period - 1 - offset) as usize)
        }
        BoundaryMode::Nearest => Some(index.clamp(0, length - 1) as usize),
        BoundaryMode::Constant => None,
    }
}
