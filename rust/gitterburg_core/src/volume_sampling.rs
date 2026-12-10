//! Trilinear sampling of dense and memory-mapped scalar volumes.

use ndarray::{ArrayD, ArrayView2, ArrayView3, ArrayViewD, IxDyn, NdFloat};

use crate::{field_merge::broadcast_shape, merge_transition::scalar};

#[derive(Clone, Copy)]
pub enum Boundary {
    Nearest,
    Constant(f32),
}

#[derive(Clone, Copy)]
pub enum Sampling {
    Dense,
    Disk,
}

pub fn sample_volume<T: NdFloat>(
    field: ArrayView3<'_, f32>,
    coordinates: [ArrayViewD<'_, T>; 3],
    boundary: Boundary,
    sampling: Sampling,
) -> Result<Option<ArrayD<f32>>, &'static str> {
    let as_indices = |point: [T; 3]| point.map(|value| value.to_f64().unwrap());
    let fields = match sampling {
        Sampling::Dense => sample_fields::<_, 1, false>([field], coordinates, boundary, as_indices),
        Sampling::Disk => sample_fields::<_, 1, true>([field], coordinates, boundary, as_indices),
    }?;
    Ok(fields.map(|[field]| field))
}

/// Sample mesh vertices in physical coordinates, clamping to the field extent.
pub fn sample_mesh_scalar_field(
    field: ArrayView3<'_, f32>,
    vertices: ArrayView2<'_, f32>,
    lower: [f32; 3],
    upper: [f32; 3],
) -> Result<Option<ArrayD<f32>>, &'static str> {
    if vertices.ncols() != 3 {
        return Err("Mesh vertices must have three coordinates.");
    }
    let intervals = [field.shape()[0], field.shape()[1], field.shape()[2]]
        .map(|count| count as f32 - 1.0);
    let span: [f32; 3] = std::array::from_fn(|axis| {
        let length = upper[axis] - lower[axis];
        if length < f32::EPSILON {
            f32::EPSILON
        } else {
            length
        }
    });
    let to_indices = |point: [f32; 3]| {
        std::array::from_fn(|axis| {
            let normalized = ((point[axis] - lower[axis]) / span[axis]).clamp(0.0, 1.0);
            f64::from(normalized * intervals[axis])
        })
    };
    let coordinates = [0, 1, 2].map(|axis| vertices.column(axis).into_dyn());
    let samples =
        sample_fields::<_, 1, false>([field], coordinates, Boundary::Nearest, to_indices)?;
    Ok(samples.map(|[values]| values))
}

/// Sample the raw, threshold and signed fields of a single placed source.
/// Convert physical positions to grid indices in the precision of the query axes.
pub fn sample_placed_fields<T: NdFloat>(
    fields: [ArrayView3<'_, f32>; 3],
    coordinates: [ArrayViewD<'_, T>; 3],
    origin: [f64; 3],
    lengths: [f64; 3],
) -> Result<Option<[ArrayD<f32>; 3]>, &'static str> {
    let (nx, ny, nz) = fields[0].dim();
    let intervals = [nx, ny, nz].map(|count| scalar::<T>(count.saturating_sub(1) as f64));
    let origin = origin.map(scalar::<T>);
    let lengths = lengths.map(scalar::<T>);
    let to_indices = |point: [T; 3]| {
        std::array::from_fn(|axis| {
            let index = (point[axis] - origin[axis]) * intervals[axis] / lengths[axis];
            index.to_f64().unwrap()
        })
    };
    sample_fields::<_, 3, false>(fields, coordinates, Boundary::Nearest, to_indices)
}

const SHAPE_ERROR: &str = "Scalar volume coordinates cannot be broadcast together.";

fn sample_fields<T: NdFloat, const N: usize, const DISK: bool>(
    fields: [ArrayView3<'_, f32>; N],
    [x, y, z]: [ArrayViewD<'_, T>; 3],
    boundary: Boundary,
    to_indices: impl Fn([T; 3]) -> [f64; 3],
) -> Result<Option<[ArrayD<f32>; N]>, &'static str> {
    let (nx, ny, nz) = fields[0].dim();
    if nx == 0 || ny == 0 || nz == 0 || fields.iter().any(|field| field.dim() != (nx, ny, nz)) {
        return Ok(None);
    }
    let last = [nx - 1, ny - 1, nz - 1];
    let shape = broadcast_shape(&[x.shape(), y.shape(), z.shape()])?;
    let x = x.broadcast(IxDyn(&shape)).ok_or(SHAPE_ERROR)?;
    let y = y.broadcast(IxDyn(&shape)).ok_or(SHAPE_ERROR)?;
    let z = z.broadcast(IxDyn(&shape)).ok_or(SHAPE_ERROR)?;
    let mut outputs: [Vec<f32>; N] = std::array::from_fn(|_| Vec::with_capacity(x.len()));
    for ((&x, &y), &z) in x.iter().zip(y.iter()).zip(z.iter()) {
        let indices = to_indices([x, y, z]);
        if indices
            .iter()
            .any(|&value| value.is_nan() || (!DISK && value.abs() >= isize::MAX as f64))
        {
            return Ok(None);
        }
        if let Boundary::Constant(exterior) = boundary {
            if indices
                .iter()
                .zip(last)
                .any(|(&value, last)| value < 0.0 || value > last as f64)
            {
                for output in &mut outputs {
                    output.push(exterior);
                }
                continue;
            }
        }
        let [x, y, z] =
            std::array::from_fn(|axis| axis_stencil::<DISK>(indices[axis], last[axis], boundary));
        let mut sums = [0.0; N];
        for (ix, wx) in x {
            for (iy, wy) in y {
                for (iz, wz) in z {
                    for (sum, field) in sums.iter_mut().zip(&fields) {
                        let value = f64::from(field[[ix, iy, iz]]);
                        // The dense and disk implementations accumulate weights in different orders.
                        *sum += if DISK {
                            (wx * wy * wz) * value
                        } else {
                            value * wx * wy * wz
                        };
                    }
                }
            }
        }
        for (output, value) in outputs.iter_mut().zip(sums) {
            output.push(value as f32);
        }
    }
    Ok(Some(outputs.map(|values| {
        ArrayD::from_shape_vec(IxDyn(&shape), values)
            .expect("one scalar value was produced for each broadcast query")
    })))
}

fn axis_stencil<const DISK: bool>(
    coordinate: f64,
    last: usize,
    boundary: Boundary,
) -> [(usize, f64); 2] {
    let coordinate = if DISK {
        coordinate.clamp(0.0, last as f64)
    } else {
        coordinate
    };
    let lower = coordinate.floor();
    let fraction = coordinate - lower;
    let low = (lower as usize).min(last);
    let high = if !DISK && matches!(boundary, Boundary::Constant(_)) && low == last {
        // Dense constant mode mirrors the interpolation footprint at the upper endpoint.
        last.saturating_sub(1)
    } else {
        ((lower + 1.0) as usize).min(last)
    };
    let low_weight = 1.0 - fraction;
    let high_weight = if DISK { fraction } else { 1.0 - low_weight };
    [(low, low_weight), (high, high_weight)]
}
