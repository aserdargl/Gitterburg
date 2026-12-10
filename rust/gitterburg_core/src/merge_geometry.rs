//! Coordinate and occupancy fields for Fusion, Hybrid and Core Layers.

use ndarray::{ArrayD, ArrayViewD, IxDyn, NdFloat, Zip};

use crate::field_merge::broadcast_shape;
use crate::merge_transition::{clamp01, maximum, scalar};

pub fn axial_coordinate<T: NdFloat>(
    values: ArrayViewD<'_, T>,
    start: f64,
    span: f64,
    reversed: bool,
) -> ArrayD<T> {
    let start = scalar::<T>(start);
    let span = scalar::<T>(span);
    if reversed {
        values.mapv(|value| T::one() - (value - start) / span)
    } else {
        values.mapv(|value| (value - start) / span)
    }
}

#[derive(Clone, Copy)]
pub enum Projection {
    Cartesian,
    Cylindrical,
    Spherical,
}

pub fn projected_coordinate<T: NdFloat>(
    axes: &[ArrayViewD<'_, T>],
    center: [f64; 3],
    span: [f64; 3],
    projection: Projection,
) -> Result<ArrayD<T>, &'static str> {
    let [cx, cy, cz] = center.map(scalar::<T>);
    let [sx, sy, _] = span.map(scalar::<T>);
    match (projection, axes) {
        (Projection::Cartesian, [x, y]) if x.shape() == y.shape() => Ok(Zip::from(x.view())
            .and(y.view())
            .map_collect(|&x, &y| clamp01(maximum((x - cx).abs() / sx, (y - cy).abs() / sy)))),
        (Projection::Cylindrical, [x, y]) => {
            let shape = broadcast_shape(&[x.shape(), y.shape()])?;
            let x = x.broadcast(IxDyn(&shape)).ok_or(INVALID_COORDINATES)?;
            let y = y.broadcast(IxDyn(&shape)).ok_or(INVALID_COORDINATES)?;
            Ok(Zip::from(x).and(y).map_collect(|&x, &y| {
                let dx = x - cx;
                let dy = y - cy;
                clamp01((dx * dx + dy * dy).sqrt() / sx)
            }))
        }
        (Projection::Spherical, [x, y, z]) => map_xyz([x.view(), y.view(), z.view()], |x, y, z| {
            clamp01(radius_3d(x - cx, y - cy, z - cz) / sx)
        }),
        _ => Err(INVALID_COORDINATES),
    }
}

#[derive(Clone, Copy)]
pub enum VolumeShape {
    Box,
    Cylinder,
    Sphere,
}

#[derive(Clone, Copy)]
pub struct Volume {
    pub shape: VolumeShape,
    pub center: [f64; 3],
    pub half_size: [f64; 3],
}

pub fn volume_coordinate<T: NdFloat>(
    axes: [ArrayViewD<'_, T>; 3],
    volume: Volume,
    minimum_span: f64,
) -> Result<ArrayD<f32>, &'static str> {
    let [cx, cy, cz] = volume.center.map(scalar::<T>);
    let [hx, hy, hz] = volume.half_size.map(|half| maximum(half, minimum_span));
    match volume.shape {
        VolumeShape::Box => {
            if axes[0].shape() != axes[1].shape() || axes[0].shape() != axes[2].shape() {
                return Err(INVALID_COORDINATES);
            }
            // The stacked NumPy offsets were divided by a float64 array of half sizes.
            map_xyz(axes, |x, y, z| {
                let dx = (x - cx).abs().to_f64().unwrap() / hx;
                let dy = (y - cy).abs().to_f64().unwrap() / hy;
                let dz = (z - cz).abs().to_f64().unwrap() / hz;
                maximum(maximum(dx, dy), dz) as f32
            })
        }
        VolumeShape::Cylinder => {
            let radius = scalar::<T>(hx);
            let height = scalar::<T>(hz);
            map_xyz(axes, |x, y, z| {
                let radial = (x - cx).hypot(y - cy) / radius;
                let axial = (z - cz).abs() / height;
                maximum(radial, axial).to_f32().unwrap()
            })
        }
        VolumeShape::Sphere => {
            let radius = scalar::<T>(hx);
            map_xyz(axes, |x, y, z| {
                (radius_3d(x - cx, y - cy, z - cz) / radius)
                    .to_f32()
                    .unwrap()
            })
        }
    }
}

pub fn volume_mask<T: NdFloat>(
    axes: [ArrayViewD<'_, T>; 3],
    volume: Volume,
    subtract: Option<Volume>,
) -> Result<ArrayD<bool>, &'static str> {
    let contains = volume_predicate(volume);
    match subtract {
        Some(subtract) => {
            let is_cutout = volume_predicate(subtract);
            map_xyz(axes, |x, y, z| contains(x, y, z) && !is_cutout(x, y, z))
        }
        None => map_xyz(axes, contains),
    }
}

pub fn range_mask<T: NdFloat>(
    axes: [ArrayViewD<'_, T>; 3],
    center: [f64; 3],
    range: (f64, f64),
    half_height: f64,
) -> Result<ArrayD<bool>, &'static str> {
    let [cx, cy, cz] = center.map(scalar::<T>);
    let lower = scalar::<T>(range.0);
    let upper = scalar::<T>(range.1);
    let half_height = scalar::<T>(half_height);
    map_xyz(axes, |x, y, z| {
        let distance = maximum((x - cx).abs(), (y - cy).abs());
        distance >= lower && distance <= upper && (z - cz).abs() <= half_height
    })
}

fn volume_predicate<T: NdFloat>(volume: Volume) -> impl Fn(T, T, T) -> bool {
    let [cx, cy, cz] = volume.center.map(scalar::<T>);
    let [hx, hy, hz] = volume.half_size.map(scalar::<T>);
    move |x: T, y: T, z: T| {
        let dx = x - cx;
        let dy = y - cy;
        let dz = z - cz;
        match volume.shape {
            VolumeShape::Box => dx.abs() <= hx && dy.abs() <= hy && dz.abs() <= hz,
            VolumeShape::Cylinder => (dx * dx + dy * dy).sqrt() <= hx && dz.abs() <= hz,
            VolumeShape::Sphere => radius_3d(dx, dy, dz) <= hx,
        }
    }
}

fn radius_3d<T: NdFloat>(x: T, y: T, z: T) -> T {
    (x * x + y * y + z * z).sqrt()
}

const INVALID_COORDINATES: &str = "Invalid coordinate shapes for this merge geometry.";

fn map_xyz<T: NdFloat, U>(
    [x, y, z]: [ArrayViewD<'_, T>; 3],
    sample: impl Fn(T, T, T) -> U,
) -> Result<ArrayD<U>, &'static str> {
    let shape = broadcast_shape(&[x.shape(), y.shape(), z.shape()])?;
    let x = x.broadcast(IxDyn(&shape)).ok_or(INVALID_COORDINATES)?;
    let y = y.broadcast(IxDyn(&shape)).ok_or(INVALID_COORDINATES)?;
    let z = z.broadcast(IxDyn(&shape)).ok_or(INVALID_COORDINATES)?;
    Ok(Zip::from(x)
        .and(y)
        .and(z)
        .map_collect(|&x, &y, &z| sample(x, y, z)))
}
