//! Transition weights for sampled implicit fields.

use ndarray::{ArrayD, ArrayViewD, Axis, IxDyn, NdFloat, Slice, Zip};

use crate::field_merge::broadcast_shape;

#[derive(Clone, Copy)]
pub enum TransitionProfile {
    Linear,
    Smoothstep,
    Smootherstep { exponent: f64 },
    Cosine,
    Wendland { epsilon: f64 },
}

pub fn transition_weights<T: NdFloat>(
    coordinate: ArrayViewD<'_, T>,
    start: f64,
    width: f64,
    profile: TransitionProfile,
) -> ArrayD<T> {
    let start = scalar::<T>(start);
    let width = scalar::<T>(width);
    let position = |value| clamp01((value - start) / width);
    match profile {
        TransitionProfile::Linear => coordinate.mapv(position),
        TransitionProfile::Smoothstep => coordinate.mapv(|value| smoothstep(position(value))),
        TransitionProfile::Smootherstep { exponent: 1.0 } => {
            coordinate.mapv(|value| smootherstep(position(value)))
        }
        TransitionProfile::Smootherstep { exponent } => {
            let exponent = scalar(exponent);
            coordinate.mapv(|value| smootherstep(clamp01(position(value).powf(exponent))))
        }
        TransitionProfile::Cosine => {
            let pi = scalar::<T>(std::f64::consts::PI);
            coordinate.mapv(|value| scalar::<T>(0.5) * (T::one() - (pi * position(value)).cos()))
        }
        TransitionProfile::Wendland { epsilon } => {
            let epsilon = scalar(epsilon);
            coordinate.mapv(|value| {
                let t = position(value);
                let left = wendland_c2(t);
                let right = wendland_c2(T::one() - t);
                right / maximum(left + right, epsilon)
            })
        }
    }
}

/// The float64 phase widens the oscillation after evaluating the base angle.
pub fn periodic_weights<T: NdFloat>(
    coordinate: ArrayViewD<'_, T>,
    start: f64,
    width: f64,
    frequency: f64,
    phase: f64,
    amplitude: f64,
) -> ArrayD<f64> {
    let start = scalar::<T>(start);
    let width = scalar::<T>(width);
    let angular_frequency = scalar::<T>(2.0 * std::f64::consts::PI * frequency);
    let amplitude = scalar::<T>(amplitude);
    Zip::from(coordinate).map_collect(|&value| {
        let t = clamp01((value - start) / width);
        let envelope = smoothstep(t);
        let angle = (angular_frequency * t).to_f64().unwrap() + phase;
        let strength = (amplitude * envelope * (T::one() - envelope))
            .to_f64()
            .unwrap();
        clamp01(envelope.to_f64().unwrap() + strength * angle.sin())
    })
}

pub fn gaussian_mask<T: NdFloat>(
    [x, y, z]: [ArrayViewD<'_, T>; 3],
    lengths: [f64; 3],
    center: [f64; 3],
    anisotropy: [f64; 3],
    sigma_sq: f64,
) -> Result<ArrayD<f32>, &'static str> {
    const SHAPE_ERROR: &str = "Gaussian coordinate shapes cannot be broadcast together.";
    let shape = broadcast_shape(&[x.shape(), y.shape(), z.shape()])?;
    let x = x.broadcast(IxDyn(&shape)).ok_or(SHAPE_ERROR)?;
    let y = y.broadcast(IxDyn(&shape)).ok_or(SHAPE_ERROR)?;
    let z = z.broadcast(IxDyn(&shape)).ok_or(SHAPE_ERROR)?;
    let [lx, ly, lz] = lengths.map(scalar::<T>);
    let [cx, cy, cz] = center.map(scalar::<T>);
    let [ax, ay, az] = anisotropy.map(scalar::<T>);
    let sigma_sq = scalar::<T>(sigma_sq);
    let factor = scalar::<T>(-0.5);
    Ok(Zip::from(x).and(y).and(z).map_collect(|&x, &y, &z| {
        let dx = (x / lx - cx) / ax;
        let dy = (y / ly - cy) / ay;
        let dz = (z / lz - cz) / az;
        let radius_sq = dx * dx + dy * dy + dz * dz;
        (factor * radius_sq / sigma_sq).exp().to_f32().unwrap()
    }))
}

pub fn coordinate_spacing<T: NdFloat>(coordinate: ArrayViewD<'_, T>, epsilon: f64) -> f64 {
    let mut minimum: Option<f64> = None;
    let cutoff = scalar::<T>(epsilon);
    for (axis, &size) in coordinate.shape().iter().enumerate() {
        if size < 2 {
            continue;
        }
        let before = coordinate.slice_axis(Axis(axis), Slice::new(0, Some(-1), 1));
        let after = coordinate.slice_axis(Axis(axis), Slice::new(1, None, 1));
        Zip::from(before).and(after).for_each(|&before, &after| {
            let distance = (after - before).abs();
            if distance > cutoff {
                let distance = distance.to_f64().unwrap();
                minimum = Some(minimum.map_or(distance, |current| current.min(distance)));
            }
        });
    }
    minimum.unwrap_or(epsilon)
}

pub(crate) fn clamp01<T: NdFloat>(value: T) -> T {
    if value < T::zero() {
        T::zero()
    } else if value > T::one() {
        T::one()
    } else {
        value
    }
}

pub(crate) fn maximum<T: NdFloat>(left: T, right: T) -> T {
    if left.is_nan() || left > right {
        left
    } else {
        right
    }
}

fn smoothstep<T: NdFloat>(t: T) -> T {
    t * t * (scalar::<T>(3.0) - scalar::<T>(2.0) * t)
}

fn smootherstep<T: NdFloat>(t: T) -> T {
    t * t * t * (t * (t * scalar::<T>(6.0) - scalar::<T>(15.0)) + scalar::<T>(10.0))
}

fn wendland_c2<T: NdFloat>(radius: T) -> T {
    let radius = clamp01(radius);
    let support = T::one() - radius;
    let square = support * support;
    square * square * (scalar::<T>(4.0) * radius + T::one())
}

pub(crate) fn scalar<T: NdFloat>(value: f64) -> T {
    T::from(value).expect("ndarray floats support conversion from f64")
}
