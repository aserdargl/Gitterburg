//! Prepare, blend and mask the fields of a bounded Fusion tile.

use ndarray::{ArrayD, ArrayViewD, Zip};

use crate::field_merge::lerp;

pub type Fields = [ArrayD<f32>; 3];
pub type FieldViews<'a> = [ArrayViewD<'a, f32>; 3];

#[derive(Clone, Copy)]
pub enum Morphology {
    Surface,
    Sheet,
    PhaseA,
    PhaseB,
}

impl Morphology {
    pub(crate) fn signed(self, raw: f32, threshold: f32) -> f32 {
        match self {
            Self::Surface => raw,
            Self::Sheet => raw.abs() - threshold,
            Self::PhaseA => raw - threshold,
            Self::PhaseB => threshold - raw,
        }
    }
}

pub fn component_signed(
    field: ArrayViewD<'_, f32>,
    threshold: f32,
    morphology: Morphology,
    negative: bool,
) -> ArrayD<f32> {
    field.mapv(|raw| {
        let value = morphology.signed(raw, threshold);
        if negative {
            -value
        } else {
            value
        }
    })
}

const SHAPE_ERROR: &str = "Fusion tile field shapes do not match.";

/// Interpolate raw, threshold and signed fields in the same traversal.
pub fn interpolate_single(
    left: FieldViews<'_>,
    right: FieldViews<'_>,
    weight: ArrayViewD<'_, f32>,
) -> Result<Fields, &'static str> {
    interpolate(left, right, weight, lerp)
}

pub fn interpolate_double(
    left: FieldViews<'_>,
    right: FieldViews<'_>,
    weight: ArrayViewD<'_, f64>,
) -> Result<Fields, &'static str> {
    interpolate(left, right, weight, |l, r, w| {
        lerp(f64::from(l), f64::from(r), w) as f32
    })
}

fn interpolate<T: Copy>(
    [left_raw, left_threshold, left_signed]: FieldViews<'_>,
    [right_raw, right_threshold, right_signed]: FieldViews<'_>,
    weight: ArrayViewD<'_, T>,
    blend: impl Fn(f32, f32, T) -> f32,
) -> Result<Fields, &'static str> {
    let shape = left_raw.raw_dim();
    let left_threshold = left_threshold.broadcast(shape.clone()).ok_or(SHAPE_ERROR)?;
    let left_signed = left_signed.broadcast(shape.clone()).ok_or(SHAPE_ERROR)?;
    let right_raw = right_raw.broadcast(shape.clone()).ok_or(SHAPE_ERROR)?;
    let right_threshold = right_threshold
        .broadcast(shape.clone())
        .ok_or(SHAPE_ERROR)?;
    let right_signed = right_signed.broadcast(shape.clone()).ok_or(SHAPE_ERROR)?;
    let weight = weight.broadcast(shape.clone()).ok_or(SHAPE_ERROR)?;
    let [mut raw, mut threshold, mut signed] =
        std::array::from_fn(|_| Vec::with_capacity(left_raw.len()));
    let left = left_raw
        .iter()
        .zip(left_threshold.iter())
        .zip(left_signed.iter());
    let right = right_raw
        .iter()
        .zip(right_threshold.iter())
        .zip(right_signed.iter());
    for ((((&lr, &lt), &ls), ((&rr, &rt), &rs)), &w) in left.zip(right).zip(weight.iter()) {
        raw.push(blend(lr, rr, w));
        threshold.push(blend(lt, rt, w));
        signed.push(blend(ls, rs, w));
    }
    let array = |values| ArrayD::from_shape_vec(shape.clone(), values).map_err(|_| SHAPE_ERROR);
    Ok([array(raw)?, array(threshold)?, array(signed)?])
}

/// Apply the shared morphology and cut the composed fields to the physical Fusion domain.
pub fn mask_fields(
    [raw, threshold, signed]: FieldViews<'_>,
    mask: ArrayViewD<'_, bool>,
    morphology: Option<Morphology>,
) -> Result<Fields, &'static str> {
    let shape = raw.raw_dim();
    if threshold.shape() != raw.shape()
        || signed.shape() != raw.shape()
        || mask.shape() != raw.shape()
    {
        return Err(SHAPE_ERROR);
    }
    let [mut output_raw, mut output_threshold, mut output_signed] =
        std::array::from_fn(|_| Vec::with_capacity(raw.len()));
    for (((&raw, &threshold), &signed), &inside) in raw
        .iter()
        .zip(threshold.iter())
        .zip(signed.iter())
        .zip(mask.iter())
    {
        if inside {
            output_raw.push(raw);
            output_threshold.push(threshold);
            output_signed.push(morphology.map_or(signed, |kind| kind.signed(raw, threshold)));
        } else {
            output_raw.push(0.0);
            output_threshold.push(0.0);
            output_signed.push(1.0);
        }
    }
    let array = |values| ArrayD::from_shape_vec(shape.clone(), values).map_err(|_| SHAPE_ERROR);
    Ok([
        array(output_raw)?,
        array(output_threshold)?,
        array(output_signed)?,
    ])
}

pub fn clip_boundary(
    signed: ArrayViewD<'_, f32>,
    boundary: ArrayViewD<'_, f32>,
) -> Result<ArrayD<f32>, &'static str> {
    if signed.shape() != boundary.shape() {
        return Err(SHAPE_ERROR);
    }
    Ok(Zip::from(signed)
        .and(boundary)
        .map_collect(|&value, &limit| clip_signed_value(value, limit)))
}

pub(crate) fn clip_signed_value(value: f32, limit: f32) -> f32 {
    if value.is_nan() || value > limit {
        value
    } else {
        limit
    }
}
