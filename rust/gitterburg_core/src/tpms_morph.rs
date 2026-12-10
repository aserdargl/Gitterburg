//! TPMS Morph sampling in physical coordinates.

use std::f64::consts::TAU;

use ndarray::Array3;
use rayon::prelude::*;

use crate::tpms::{gradient_evaluator_for, FieldEvaluator, FieldGradient};

/// Match sheet thickness against the actual volume returned by a mesh trial.
/// The caller can sample one grid or stream and integrate owned mesh bricks.
pub fn solve_thickness<T, E>(
    thickness: f64,
    cell: f64,
    target: Option<f64>,
    mut sample: impl FnMut(f64) -> Result<(T, f64), E>,
    estimate: impl FnOnce() -> Result<f64, E>,
    error: impl Fn(String) -> E,
) -> Result<(T, f64, f64, usize), E> {
    if ![thickness, cell]
        .into_iter()
        .all(|value| value.is_finite() && value > 0.0)
    {
        return Err(error(
            "Morph thickness and cell size must be positive and finite.".into(),
        ));
    }
    let Some(target) = target else {
        let (sample, density) = sample(thickness)?;
        return Ok((sample, density, thickness, 0));
    };
    if !(target > 0.0 && target < 1.0) {
        return Err(error(
            "Target relative density must be between 0 and 1.".into(),
        ));
    }
    let (mut low, mut low_density) = (0.0, 0.0);
    let mut high = cell.max(thickness);
    let mut high_density = 0.0;
    for _ in 0..20 {
        high_density = sample(high)?.1;
        if high_density >= target {
            break;
        }
        let next = high * 2.0;
        if !next.is_finite() {
            break;
        }
        high = next;
    }
    if high_density < target || !high_density.is_finite() {
        return Err(error("Morph density target could not be bracketed.".into()));
    }
    let estimate = estimate()?;
    let mut density = high_density;
    for iteration in 1..=30 {
        let width = high - low;
        let thickness = if iteration == 1 {
            estimate.clamp(low + 0.01 * width, high - 0.01 * width)
        } else {
            let fraction =
                ((target - low_density) / (high_density - low_density)).clamp(0.05, 0.95);
            low + fraction * width
        };
        let trial = sample(thickness)?;
        density = trial.1;
        if (density - target).abs() <= 0.001 {
            return Ok((trial.0, density, thickness, iteration));
        }
        if density < target {
            (low, low_density) = (thickness, density);
        } else {
            (high, high_density) = (thickness, density);
        }
    }
    Err(error(format!(
        "Morph density matching failed: target {target:.4}, actual {density:.4}."
    )))
}

#[derive(Clone, Copy)]
pub enum MorphVariant {
    Normal,
    Phased,
    TransitionPhase,
    FirstMaterial,
    SecondMaterial,
}

pub struct MorphTransition {
    pub axis: usize,
    pub variant: MorphVariant,
    pub interval: [f64; 2],
    pub fixed_blend: Option<f64>,
    pub amplitude: f64,
    pub phase_material: usize,
    pub phase_shift: [f64; 3],
}

pub struct MorphField {
    transition: MorphTransition,
    first: FieldEvaluator<FieldGradient>,
    second: FieldEvaluator<FieldGradient>,
    first_frequency: [f64; 3],
    second_frequency: f64,
    phase_shift: [f64; 3],
}

pub struct MorphGrid {
    pub distance: Array3<f64>,
    pub blend: Array3<f64>,
    pub phase: Array3<f64>,
}

impl MorphField {
    pub fn new(
        materials: [&str; 2],
        first_cells: [f64; 3],
        second_cell: f64,
        transition: MorphTransition,
    ) -> Result<Self, &'static str> {
        let [start, end] = transition.interval;
        let valid_blend = match transition.fixed_blend {
            Some(ratio) => (0.0..=1.0).contains(&ratio),
            None => end > start && (end - start).is_finite(),
        };
        if transition.axis >= 3 || transition.phase_material >= 2 || !valid_blend {
            return Err("Invalid Morph transition parameters.");
        }
        if !first_cells
            .into_iter()
            .chain([second_cell])
            .all(|v| v > 0.0 && v.is_finite())
        {
            return Err("Morph cell sizes must be positive and finite.");
        }
        Ok(Self {
            first: gradient_evaluator_for(materials[0]).ok_or("Unknown primary TPMS material.")?,
            second: gradient_evaluator_for(materials[1])
                .ok_or("Unknown secondary TPMS material.")?,
            first_frequency: first_cells.map(|cell| TAU / cell),
            second_frequency: TAU / second_cell,
            phase_shift: transition.phase_shift.map(|ratio| TAU * ratio),
            transition,
        })
    }

    fn blend_at(&self, coordinate: f64) -> (f64, f64) {
        match self.transition.variant {
            MorphVariant::FirstMaterial => return (0.0, 0.0),
            MorphVariant::SecondMaterial => return (1.0, 0.0),
            _ => {}
        }
        if let Some(ratio) = self.transition.fixed_blend {
            return (ratio, 0.0);
        }
        let [start, end] = self.transition.interval;
        let t = ((coordinate - start) / (end - start)).clamp(0.0, 1.0);
        let blend = t.powi(3) * (10.0 + t * (-15.0 + 6.0 * t));
        let derivative = 30.0 * t.powi(2) * (1.0 - t).powi(2) / (end - start);
        (blend, derivative)
    }

    fn has_phase(&self) -> bool {
        self.transition.amplitude != 0.0
            && matches!(
                self.transition.variant,
                MorphVariant::Phased | MorphVariant::TransitionPhase
            )
    }

    fn phase_at(&self, angles: [f64; 3], blend: f64, derivative: f64) -> FieldGradient {
        if !self.has_phase() {
            return FieldGradient {
                value: 0.0,
                partials: [0.0; 3],
            };
        }
        let (envelope, slope) = match self.transition.variant {
            _ if self.transition.fixed_blend.is_some() => (1.0, 0.0),
            MorphVariant::Phased if self.transition.phase_material == 1 => (blend, derivative),
            MorphVariant::Phased => (1.0 - blend, -derivative),
            _ => (
                16.0 * blend.powi(2) * (1.0 - blend).powi(2),
                32.0 * blend * (1.0 - blend) * (1.0 - 2.0 * blend) * derivative,
            ),
        };
        let [(sx, cx), (sy, cy), (sz, cz)] = angles.map(f64::sin_cos);
        let product = sx * sy * sz;
        let amplitude = self.transition.amplitude;
        let [kx, ky, kz] = self.first_frequency;
        let mut partials = [kx * cx * sy * sz, ky * sx * cy * sz, kz * sx * sy * cz]
            .map(|d| amplitude * envelope * d);
        partials[self.transition.axis] += amplitude * slope * product;
        FieldGradient {
            value: amplitude * envelope * product,
            partials,
        }
    }

    fn distance(&self, point: [f64; 3], (blend, derivative): (f64, f64)) -> (f64, f64) {
        let first_angles = std::array::from_fn(|i| point[i] * self.first_frequency[i]);
        let phase = self.phase_at(first_angles, blend, derivative);
        let material =
            |mut angles: [f64; 3], frequency: [f64; 3], index, evaluate: FieldEvaluator<_>| {
                let shifted = self.transition.phase_material == index;
                if shifted {
                    for (angle, shift) in angles.iter_mut().zip(self.phase_shift) {
                        *angle += shift;
                    }
                    angles[2] += phase.value;
                }
                let [x, y, z] = std::array::from_fn(|axis| {
                    let mut partials = [0.0; 3];
                    partials[axis] = frequency[axis];
                    if shifted && axis == 2 {
                        for (d, shift) in partials.iter_mut().zip(phase.partials) {
                            *d += shift;
                        }
                    }
                    FieldGradient {
                        value: angles[axis],
                        partials,
                    }
                });
                evaluate(x, y, z)
            };
        let first = || material(first_angles, self.first_frequency, 0, self.first);
        let second = || {
            material(
                point.map(|v| v * self.second_frequency),
                [self.second_frequency; 3],
                1,
                self.second,
            )
        };
        let field = match self.transition.variant {
            MorphVariant::FirstMaterial => first(),
            MorphVariant::SecondMaterial => second(),
            _ => {
                let a = first();
                let b = second();
                let mut partials =
                    std::array::from_fn(|i| (1.0 - blend) * a.partials[i] + blend * b.partials[i]);
                partials[self.transition.axis] += derivative * (b.value - a.value);
                FieldGradient {
                    value: (1.0 - blend) * a.value + blend * b.value,
                    partials,
                }
            }
        };
        let [x, y, z] = field.partials;
        let norm = (x * x + y * y + z * z).sqrt();
        (
            field.value.abs() / norm.max(self.first_frequency[0] * 1e-6),
            phase.value,
        )
    }

    pub(crate) fn distance_at(&self, point: [f64; 3]) -> f64 {
        self.distance(point, self.blend_at(point[self.transition.axis]))
            .0
    }

    pub fn sample_grid(&self, axes: [&[f64]; 3]) -> Result<MorphGrid, &'static str> {
        let [nx, ny, nz] = axes.map(<[f64]>::len);
        let size = nx
            .checked_mul(ny)
            .and_then(|n| n.checked_mul(nz))
            .filter(|&n| n > 0 && n <= isize::MAX as usize / size_of::<f64>())
            .ok_or("Invalid Morph grid shape.")?;
        let shape = (nx, ny, nz);
        let axis = self.transition.axis;
        let blends: Vec<_> = axes[axis].iter().map(|&v| self.blend_at(v)).collect();
        let sample = |i| {
            let indices = [i / (ny * nz), (i / nz) % ny, i % nz];
            let point = std::array::from_fn(|a| axes[a][indices[a]]);
            self.distance(point, blends[indices[axis]])
        };
        let indices = (0..size).into_par_iter().with_min_len(2048);
        let (distance, phase) = if self.has_phase() {
            let (distance, phase) = indices.map(sample).unzip();
            (
                distance,
                Array3::from_shape_vec(shape, phase).expect("grid shape"),
            )
        } else {
            (
                indices.map(|i| sample(i).0).collect(),
                Array3::zeros((1, 1, 1)),
            )
        };
        let mut blend_shape = [1; 3];
        blend_shape[axis] = blends.len();
        Ok(MorphGrid {
            distance: Array3::from_shape_vec(shape, distance).expect("grid shape"),
            blend: Array3::from_shape_vec(blend_shape, blends.into_iter().map(|v| v.0).collect())
                .expect("blend axis shape"),
            phase,
        })
    }
}
