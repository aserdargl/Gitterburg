use ndarray::{Array3, ArrayView3};

use crate::AXIS_COUNT;

const TWO_PI: f32 = std::f32::consts::PI * 2.0;

pub fn uniform_grid(
    cells: [f32; AXIS_COUNT],
    dims: [f32; AXIS_COUNT],
    counts: [usize; AXIS_COUNT],
) -> Result<[Array3<f32>; 6], &'static str> {
    if counts.iter().any(|&count| count < 2) {
        return Err("Point counts must be at least two.");
    }
    let axes = build_axes(cells, axis_lengths(cells, dims), counts);
    Ok(build_meshgrids(&axes, counts))
}

pub fn boundary_field(
    x: ArrayView3<'_, f32>,
    y: ArrayView3<'_, f32>,
    z: ArrayView3<'_, f32>,
    lengths: [f32; AXIS_COUNT],
    boundary_type: &str,
    radius: f32,
) -> Result<Array3<f32>, &'static str> {
    if x.dim() != y.dim() || x.dim() != z.dim() {
        return Err("Boundary coordinate arrays must have the same shape.");
    }
    Ok(Array3::from_shape_fn(x.dim(), |index| {
        boundary_value(x[index], y[index], z[index], lengths, boundary_type, radius)
    }))
}

fn axis_lengths(cells: [f32; AXIS_COUNT], dims: [f32; AXIS_COUNT]) -> [f32; AXIS_COUNT] {
    [cells[0] * dims[0], cells[1] * dims[1], cells[2] * dims[2]]
}

fn build_axes(
    cells: [f32; AXIS_COUNT],
    lengths: [f32; AXIS_COUNT],
    counts: [usize; AXIS_COUNT],
) -> ([Vec<f32>; AXIS_COUNT], [Vec<f32>; AXIS_COUNT]) {
    let real = [
        linspace(lengths[0], counts[0]),
        linspace(lengths[1], counts[1]),
        linspace(lengths[2], counts[2]),
    ];
    let phase = [
        phase_axis(&real[0], cells[0]),
        phase_axis(&real[1], cells[1]),
        phase_axis(&real[2], cells[2]),
    ];
    (phase, real)
}

fn linspace(length: f32, count: usize) -> Vec<f32> {
    let step = f64::from(length) / ((count - 1) as f64);
    (0..count)
        .map(|index| (step * (index as f64)) as f32)
        .collect()
}

fn phase_axis(axis: &[f32], cell: f32) -> Vec<f32> {
    axis.iter().map(|value| TWO_PI * *value / cell).collect()
}

fn build_meshgrids(
    axes: &([Vec<f32>; AXIS_COUNT], [Vec<f32>; AXIS_COUNT]),
    counts: [usize; AXIS_COUNT],
) -> [Array3<f32>; 6] {
    let shape = (counts[0], counts[1], counts[2]);
    [
        Array3::from_shape_fn(shape, |(i, _, _)| axes.0[0][i]),
        Array3::from_shape_fn(shape, |(_, j, _)| axes.0[1][j]),
        Array3::from_shape_fn(shape, |(_, _, k)| axes.0[2][k]),
        Array3::from_shape_fn(shape, |(i, _, _)| axes.1[0][i]),
        Array3::from_shape_fn(shape, |(_, j, _)| axes.1[1][j]),
        Array3::from_shape_fn(shape, |(_, _, k)| axes.1[2][k]),
    ]
}

fn boundary_value(
    x: f32,
    y: f32,
    z: f32,
    lengths: [f32; AXIS_COUNT],
    boundary_type: &str,
    radius: f32,
) -> f32 {
    let center = [lengths[0] / 2.0, lengths[1] / 2.0, lengths[2] / 2.0];
    if boundary_type == "Cylindrical" {
        let r = if radius > 0.0 {
            radius
        } else {
            lengths[0].min(lengths[1]) / 2.0
        };
        return ((x - center[0]).powi(2) + (y - center[1]).powi(2)).sqrt() - r;
    }
    if boundary_type == "Spherical" {
        let r = if radius > 0.0 {
            radius
        } else {
            lengths[0].min(lengths[1]).min(lengths[2]) / 2.0
        };
        return ((x - center[0]).powi(2) + (y - center[1]).powi(2) + (z - center[2]).powi(2))
            .sqrt()
            - r;
    }
    -1.0
}
