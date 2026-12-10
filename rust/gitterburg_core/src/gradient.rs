use rayon::prelude::*;

use crate::AXIS_COUNT;

pub fn cartesian_gradient_values(
    axes: [&[f32]; AXIS_COUNT],
    starts: [f32; AXIS_COUNT],
    middles: [f32; AXIS_COUNT],
    ends: [f32; AXIS_COUNT],
    active: [bool; AXIS_COUNT],
) -> Vec<f32> {
    let ny = axes[1].len();
    let nz = axes[2].len();
    let count = axes[0].len() * ny * nz;
    let active_count = active.iter().filter(|enabled| **enabled).count();
    (0..count)
        .into_par_iter()
        .map(|index| {
            gradient_value(
                index,
                ny,
                nz,
                axes,
                starts,
                middles,
                ends,
                active,
                active_count,
            )
        })
        .collect()
}

fn gradient_value(
    index: usize,
    ny: usize,
    nz: usize,
    axes: [&[f32]; AXIS_COUNT],
    starts: [f32; AXIS_COUNT],
    middles: [f32; AXIS_COUNT],
    ends: [f32; AXIS_COUNT],
    active: [bool; AXIS_COUNT],
    active_count: usize,
) -> f32 {
    if active_count == 0 {
        return starts[0];
    }
    let coordinates = [index / (ny * nz), (index / nz) % ny, index % nz];
    let total: f32 = (0..AXIS_COUNT)
        .filter(|axis| active[*axis])
        .map(|axis| {
            piecewise_gradient(
                axes[axis][coordinates[axis]],
                starts[axis],
                middles[axis],
                ends[axis],
            )
        })
        .sum();
    total / active_count as f32
}

fn piecewise_gradient(position: f32, start: f32, middle: f32, end: f32) -> f32 {
    if position <= 0.5 {
        start + (middle - start) * position * 2.0
    } else {
        middle + (end - middle) * (position - 0.5) * 2.0
    }
}

pub fn cartesian_gradient_signed_values(
    field: &[f32],
    boundary: &[f32],
    axes: [&[f32]; AXIS_COUNT],
    starts: [f32; AXIS_COUNT],
    middles: [f32; AXIS_COUNT],
    ends: [f32; AXIS_COUNT],
    active: [bool; AXIS_COUNT],
    morphology: &str,
    phase: &str,
) -> Vec<f32> {
    let ny = axes[1].len();
    let nz = axes[2].len();
    let active_count = active.iter().filter(|enabled| **enabled).count();
    field
        .par_iter()
        .zip(boundary.par_iter())
        .enumerate()
        .map(|(index, (value, limit))| {
            let threshold = gradient_value(
                index,
                ny,
                nz,
                axes,
                starts,
                middles,
                ends,
                active,
                active_count,
            );
            signed_gradient_value(*value, threshold, *limit, morphology, phase)
        })
        .collect()
}

fn signed_gradient_value(
    field: f32,
    threshold: f32,
    boundary: f32,
    morphology: &str,
    phase: &str,
) -> f32 {
    let signed = if morphology == "Sheet" {
        field.abs() - threshold
    } else if phase == "Phase B" {
        threshold - field
    } else {
        field - threshold
    };
    signed.max(boundary)
}
