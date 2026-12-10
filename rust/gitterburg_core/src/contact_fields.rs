//! Signed-field reductions for dense and tiled CAD contact merging.

use ndarray::{ArrayD, ArrayViewD, Axis, Zip};

use crate::{density::compare_f32, field_merge::minimum};

const CONTACT_PERCENTILE: f64 = 0.90;
const CONTACT_FIELD_LIMIT: f32 = 4.0;

/// Scale a field by the 90th percentile of its finite magnitudes or by a
/// percentile already resolved over a tiled source.
pub fn normalize_contact_field(
    field: ArrayViewD<'_, f32>,
    scale: Option<f64>,
    minimum_scale: f64,
) -> ArrayD<f32> {
    let scale = scale.unwrap_or_else(|| finite_magnitude_percentile(field.view()));
    let scale = if scale < minimum_scale {
        minimum_scale
    } else {
        scale
    } as f32;
    field.mapv(|value| (value / scale).clamp(-CONTACT_FIELD_LIMIT, CONTACT_FIELD_LIMIT))
}

fn finite_magnitude_percentile(field: ArrayViewD<'_, f32>) -> f64 {
    let mut finite: Vec<_> = field
        .iter()
        .filter(|value| value.is_finite())
        .map(|value| value.abs())
        .collect();
    if finite.is_empty() {
        return 1.0;
    }
    let rank = CONTACT_PERCENTILE * (finite.len() - 1) as f64;
    let lower = rank.floor() as usize;
    let fraction = rank - lower as f64;
    let (_, low, upper) = finite.select_nth_unstable_by(lower, compare_f32);
    if fraction == 0.0 {
        return f64::from(*low);
    }
    let high = upper
        .iter()
        .copied()
        .min_by(compare_f32)
        .expect("a fractional rank has an upper neighbor");
    let difference = f64::from(high - *low);
    if fraction < 0.5 {
        f64::from(*low) + difference * fraction
    } else {
        f64::from(high) - difference * (1.0 - fraction)
    }
}

/// Union disconnected contact components in their original order.
pub fn minimum_contact_field(fields: &[ArrayViewD<'_, f32>]) -> Result<ArrayD<f32>, &'static str> {
    let (first, rest) = matching_fields(fields)?;
    let mut combined = first.to_owned();
    for field in rest {
        Zip::from(&mut combined)
            .and(field)
            .for_each(|value, &other| {
                *value = minimum(*value, other);
            });
    }
    Ok(combined)
}

/// Choose the closest region per point, preserving the first index on ties.
pub fn closest_region_indices(fields: &[ArrayViewD<'_, f32>]) -> Result<ArrayD<i64>, &'static str> {
    let (first, rest) = matching_fields(fields)?;
    let mut closest = first.mapv(f32::abs);
    let mut owners = ArrayD::<i64>::zeros(first.raw_dim());
    for (index, field) in rest.iter().enumerate() {
        Zip::from(&mut owners)
            .and(&mut closest)
            .and(field)
            .for_each(|owner, distance, &candidate| {
                let candidate = candidate.abs();
                // Argmin selects the first NaN, including over any finite sample.
                if !distance.is_nan() && (candidate.is_nan() || candidate < *distance) {
                    *distance = candidate;
                    *owner = index as i64 + 1;
                }
            });
    }
    Ok(owners)
}

type FieldGroup<'a, 'view> = (&'a ArrayViewD<'view, f32>, &'a [ArrayViewD<'view, f32>]);

fn matching_fields<'a, 'view>(
    fields: &'a [ArrayViewD<'view, f32>],
) -> Result<FieldGroup<'a, 'view>, &'static str> {
    let (first, rest) = fields
        .split_first()
        .ok_or("CAD contact merge has no source fields.")?;
    if rest.iter().any(|field| field.shape() != first.shape()) {
        return Err("CAD contact fields must share one shape.");
    }
    Ok((first, rest))
}

/// Extend a finite signed field by the union with a linearly shifted copy.
pub fn extend_contact_field(
    field: ArrayViewD<'_, f32>,
    axis: usize,
    voxels: f64,
) -> Result<Option<ArrayD<f32>>, &'static str> {
    let count = *field
        .shape()
        .get(axis)
        .ok_or("Invalid CAD contact shift axis.")?;
    if field.is_empty() || !voxels.is_finite() {
        return Ok(None);
    }
    let mut exterior = f32::NEG_INFINITY;
    for &value in &field {
        if !value.is_finite() {
            return Ok(None);
        }
        exterior = exterior.max(value);
    }
    let samples: Vec<_> = (0..count)
        .map(|index| shifted_sample(index, count, voxels))
        .collect();
    let axis = Axis(axis);
    let mut result = ArrayD::zeros(field.raw_dim());
    Zip::from(result.lanes_mut(axis))
        .and(field.lanes(axis))
        .for_each(|mut output, source| {
            for ((value, &original), sample) in output.iter_mut().zip(source.iter()).zip(&samples) {
                let shifted = match *sample {
                    Some((low, high, low_weight)) => {
                        (f64::from(source[low]) * low_weight
                            + f64::from(source[high]) * (1.0 - low_weight))
                            as f32
                    }
                    None => exterior,
                };
                *value = minimum(original, shifted);
            }
        });
    Ok(Some(result))
}

fn shifted_sample(index: usize, count: usize, voxels: f64) -> Option<(usize, usize, f64)> {
    let coordinate = index as f64 - voxels;
    let last = count - 1;
    if coordinate < 0.0 || coordinate > last as f64 {
        return None;
    }
    let low = coordinate.floor() as usize;
    let low_weight = 1.0 - (coordinate - low as f64);
    Some((low, (low + 1).min(last), low_weight))
}
