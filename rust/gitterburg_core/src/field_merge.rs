//! Operations shared by Fusion, Hybrid and sampled contact fields.

use ndarray::{ArrayD, ArrayViewD, Axis, IxDyn, Slice, Zip};

#[derive(Clone, Copy)]
pub enum WeightedMerge {
    Linear,
    SmoothUnion {
        smoothing: f32,
        envelope_scale: f32,
    },
    RFunction {
        power: f64,
        emphasis: f64,
        intersection: bool,
    },
}

pub fn merge_weighted(
    left: ArrayViewD<'_, f32>,
    right: ArrayViewD<'_, f32>,
    weight: ArrayViewD<'_, f32>,
    method: WeightedMerge,
) -> Result<ArrayD<f32>, &'static str> {
    match method {
        WeightedMerge::Linear => map_weighted(left, right, weight, lerp),
        WeightedMerge::SmoothUnion {
            smoothing,
            envelope_scale,
        } => map_weighted(left, right, weight, |left, right, weight| {
            smooth_union(left, right, weight, smoothing, envelope_scale)
        }),
        WeightedMerge::RFunction {
            power,
            emphasis,
            intersection,
        } => {
            let inverse_power = (1.0 / power) as f32;
            map_weighted(left, right, weight, |left, right, weight| {
                localized_r_function(
                    left,
                    right,
                    weight,
                    power as f32,
                    inverse_power,
                    emphasis,
                    intersection,
                )
            })
        }
    }
}

/// NumPy's mixed-precision interpolation keeps float64 weights until the float32 output cast.
pub fn merge_wide_weights(
    left: ArrayViewD<'_, f32>,
    right: ArrayViewD<'_, f32>,
    weight: ArrayViewD<'_, f64>,
) -> Result<ArrayD<f32>, &'static str> {
    map_weighted(left, right, weight, |left, right, weight| {
        lerp(f64::from(left), f64::from(right), weight) as f32
    })
}

pub(crate) fn lerp<T>(left: T, right: T, weight: T) -> T
where
    T: From<f32>
        + Copy
        + std::ops::Sub<Output = T>
        + std::ops::Mul<Output = T>
        + std::ops::Add<Output = T>,
{
    (T::from(1.0) - weight) * left + weight * right
}

fn map_weighted<T: Copy>(
    left: ArrayViewD<'_, f32>,
    right: ArrayViewD<'_, f32>,
    weight: ArrayViewD<'_, T>,
    blend: impl Fn(f32, f32, T) -> f32,
) -> Result<ArrayD<f32>, &'static str> {
    let shape = broadcast_shape(&[left.shape(), right.shape(), weight.shape()])?;
    let left = left.broadcast(IxDyn(&shape)).ok_or(INCOMPATIBLE_SHAPES)?;
    let right = right.broadcast(IxDyn(&shape)).ok_or(INCOMPATIBLE_SHAPES)?;
    let weight = weight.broadcast(IxDyn(&shape)).ok_or(INCOMPATIBLE_SHAPES)?;
    Ok(Zip::from(left)
        .and(right)
        .and(weight)
        .map_collect(|&left, &right, &weight| blend(left, right, weight)))
}

pub(crate) fn smooth_union(left: f32, right: f32, weight: f32, smoothing: f32, envelope_scale: f32) -> f32 {
    let base = lerp(left, right, weight);
    let contrast = ((left - right).abs() / smoothing).clamp(0.0, 1.0);
    let envelope = envelope_scale * weight * (1.0 - weight) * contrast;
    let h = (0.5 + 0.5 * (right - left) / smoothing).clamp(0.0, 1.0);
    let union = if h <= 0.0 || h >= 1.0 {
        minimum(left, right)
    } else {
        left * h + right * (1.0 - h) - smoothing * h * (1.0 - h)
    };
    lerp(base, union, envelope)
}

pub(crate) fn localized_r_function(
    left: f32,
    right: f32,
    weight: f32,
    power: f32,
    inverse_power: f32,
    emphasis: f64,
    intersection: bool,
) -> f32 {
    if weight <= 0.0 {
        return left;
    }
    if weight >= 1.0 {
        return right;
    }
    let a = left.abs();
    let b = right.abs();
    let scale = maximum(a, b);
    let radius = if scale > 0.0 {
        let safe = maximum(scale, f32::MIN_POSITIVE);
        let normalized = (a / safe).powf(power) + (b / safe).powf(power);
        safe * normalized.powf(inverse_power)
    } else {
        0.0
    };
    let (exact, smooth) = if intersection {
        (maximum(left, right), left + right + radius)
    } else {
        (minimum(left, right), left + right - radius)
    };
    (f64::from(exact) + emphasis * f64::from(smooth - exact)) as f32
}

#[derive(Clone, Copy)]
pub enum VoxelBoolean {
    Union,
    Intersection,
    Difference,
}

pub type BooleanFields = (ArrayD<f32>, ArrayD<f32>);

/// Return the composed signed field and the threshold of each contributing source.
pub fn merge_boolean(
    left: ArrayViewD<'_, f32>,
    right: ArrayViewD<'_, f32>,
    left_threshold: ArrayViewD<'_, f32>,
    right_threshold: ArrayViewD<'_, f32>,
    method: VoxelBoolean,
) -> Result<Option<BooleanFields>, &'static str> {
    let shape = broadcast_shape(&[left.shape(), right.shape()])?;
    let left = left.broadcast(IxDyn(&shape)).ok_or(INCOMPATIBLE_SHAPES)?;
    let right = right.broadcast(IxDyn(&shape)).ok_or(INCOMPATIBLE_SHAPES)?;
    let (Some(left_threshold), Some(right_threshold)) = (
        left_threshold.broadcast(IxDyn(&shape)),
        right_threshold.broadcast(IxDyn(&shape)),
    ) else {
        // NumPy permits visualization thresholds with a wider shape than the signed field.
        return Ok(None);
    };

    let mut signed = Vec::with_capacity(left.len());
    let mut threshold = Vec::with_capacity(left.len());
    for ((&left, &right), (&a, &b)) in left
        .iter()
        .zip(right.iter())
        .zip(left_threshold.iter().zip(right_threshold.iter()))
    {
        let (value, use_right) = match method {
            VoxelBoolean::Union => (minimum(left, right), right < left),
            VoxelBoolean::Intersection => (maximum(left, right), right > left),
            VoxelBoolean::Difference => (maximum(left, -right), -right > left),
        };
        signed.push(value);
        threshold.push(if use_right { b } else { a });
    }
    let signed = ArrayD::from_shape_vec(IxDyn(&shape), signed).map_err(|_| INCOMPATIBLE_SHAPES)?;
    let threshold =
        ArrayD::from_shape_vec(IxDyn(&shape), threshold).map_err(|_| INCOMPATIBLE_SHAPES)?;
    Ok(Some((signed, threshold)))
}

pub(crate) fn minimum(left: f32, right: f32) -> f32 {
    if left.is_nan() || left < right {
        left
    } else {
        right
    }
}

fn maximum(left: f32, right: f32) -> f32 {
    if left.is_nan() || left > right {
        left
    } else {
        right
    }
}

const INCOMPATIBLE_SHAPES: &str = "Merge field shapes cannot be broadcast together.";

pub(crate) fn broadcast_shape(shapes: &[&[usize]]) -> Result<Vec<usize>, &'static str> {
    let mut shape = vec![1; shapes.iter().map(|shape| shape.len()).max().unwrap_or(0)];
    for input in shapes {
        for (size, &next) in shape.iter_mut().rev().zip(input.iter().rev()) {
            if *size == 1 {
                *size = next;
            } else if next != 1 && next != *size {
                return Err(INCOMPATIBLE_SHAPES);
            }
        }
    }
    Ok(shape)
}

/// Prefer the sole owning volume and use the blended field where ownership agrees.
pub fn owned_values(
    merged: ArrayViewD<'_, f32>,
    left: ArrayViewD<'_, f32>,
    right: ArrayViewD<'_, f32>,
    left_mask: ArrayViewD<'_, bool>,
    right_mask: ArrayViewD<'_, bool>,
) -> Result<ArrayD<f32>, &'static str> {
    let shape = broadcast_shape(&[
        merged.shape(),
        left.shape(),
        right.shape(),
        left_mask.shape(),
        right_mask.shape(),
    ])?;
    let merged = merged.broadcast(IxDyn(&shape)).ok_or(INCOMPATIBLE_SHAPES)?;
    let left = left.broadcast(IxDyn(&shape)).ok_or(INCOMPATIBLE_SHAPES)?;
    let right = right.broadcast(IxDyn(&shape)).ok_or(INCOMPATIBLE_SHAPES)?;
    let left_mask = left_mask
        .broadcast(IxDyn(&shape))
        .ok_or(INCOMPATIBLE_SHAPES)?;
    let right_mask = right_mask
        .broadcast(IxDyn(&shape))
        .ok_or(INCOMPATIBLE_SHAPES)?;
    Ok(Zip::from(merged)
        .and(left)
        .and(right)
        .and(left_mask)
        .and(right_mask)
        .map_collect(|&merged, &left, &right, &owns_left, &owns_right| {
            match (owns_left, owns_right) {
                (true, false) => left,
                (false, true) => right,
                _ => merged,
            }
        }))
}

/// Normalize a signed field with first-order differences at the grid boundary
/// and central differences at interior points.
pub fn pseudo_distance(field: ArrayViewD<'_, f32>, lengths: &[f64], floor: f64) -> ArrayD<f32> {
    let mut gradient_sq = ArrayD::<f32>::zeros(field.raw_dim());
    for (axis, (&count, &length)) in field.shape().iter().zip(lengths).enumerate() {
        if count < 2 {
            continue;
        }
        let axis = Axis(axis);
        let spacing = length / (count - 1) as f64;
        let spacing = if floor > spacing { floor } else { spacing };
        let accumulate = |target: &mut f32, &low: &f32, &high: &f32, span: f32| {
            let gradient = (high - low) / span;
            *target += gradient * gradient;
        };
        Zip::from(gradient_sq.index_axis_mut(axis, 0))
            .and(field.index_axis(axis, 0))
            .and(field.index_axis(axis, 1))
            .for_each(|target, low, high| accumulate(target, low, high, spacing as f32));
        Zip::from(gradient_sq.index_axis_mut(axis, count - 1))
            .and(field.index_axis(axis, count - 2))
            .and(field.index_axis(axis, count - 1))
            .for_each(|target, low, high| accumulate(target, low, high, spacing as f32));
        if count > 2 {
            Zip::from(gradient_sq.slice_axis_mut(axis, Slice::new(1, Some(-1), 1)))
                .and(field.slice_axis(axis, Slice::new(0, Some(-2), 1)))
                .and(field.slice_axis(axis, Slice::new(2, None, 1)))
                .for_each(|target, low, high| {
                    accumulate(target, low, high, (2.0 * spacing) as f32)
                });
        }
    }
    Zip::from(&mut gradient_sq)
        .and(field)
        .for_each(|out, &value| {
            *out = value / maximum(out.sqrt(), floor as f32);
        });
    gradient_sq
}
