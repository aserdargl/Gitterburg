//! Bulk energy and semi-implicit spectral updates shared by the CPU solvers.

use ndarray::{ArrayD, ArrayView1, ArrayViewD, Ix3, Zip};
use rustfft::num_complex::Complex64;

/// Calculate the bulk chemical field and the local stabilization bound in one pass.
pub fn chemical_bulk(field: ArrayViewD<'_, f64>) -> Option<(ArrayD<f64>, f64)> {
    if field.is_empty() {
        return None;
    }
    let mut max_curvature = 0.0;
    let mut finite = true;
    let bulk = field.mapv(|value| {
        let square = value * value;
        let curvature = (3.0 * square - 1.0).abs();
        if curvature > max_curvature {
            max_curvature = curvature;
        }
        let chemical = square * value - value;
        finite &= curvature.is_finite() && chemical.is_finite();
        chemical
    });
    finite.then_some((bulk, 0.5 * max_curvature))
}

#[derive(Clone, Copy)]
pub struct SpectralStep {
    pub time_mobility: f64,
    pub epsilon_squared: f64,
    pub stabilization: f64,
}

pub enum WaveNumbers<'a> {
    Dense(ArrayViewD<'a, f64>),
    Separable([ArrayView1<'a, f64>; 3]),
}

pub fn step_spectrum(
    field: ArrayViewD<'_, Complex64>,
    bulk: ArrayViewD<'_, Complex64>,
    waves: WaveNumbers<'_>,
    step: SpectralStep,
) -> Result<Option<ArrayD<Complex64>>, &'static str> {
    if field.shape() != bulk.shape() {
        return Err("Phase and chemical spectra have different shapes.");
    }
    let mut finite = true;
    let update = |field: Complex64, bulk: Complex64, squared: f64| {
        let scale = step.time_mobility * squared;
        let numerator = field - (bulk - field * step.stabilization) * scale;
        let denominator = 1.0 + scale * (step.stabilization + step.epsilon_squared * squared);
        let value = numerator * (1.0 / denominator);
        finite &= numerator.is_finite() && denominator.is_finite() && value.is_finite();
        value
    };
    let output = match waves {
        WaveNumbers::Dense(waves) => {
            if field.shape() != waves.shape() {
                return Err("Wave grid does not match the spectrum.");
            }
            let mut update = update;
            Zip::from(field)
                .and(bulk)
                .and(waves)
                .map_collect(|&field, &bulk, &squared| update(field, bulk, squared))
        }
        WaveNumbers::Separable([kx, ky, kz]) => {
            if field.shape() != [kx.len(), ky.len(), kz.len()] {
                return Err("Wave axes do not match the spectrum tile.");
            }
            let field = field
                .into_dimensionality::<Ix3>()
                .map_err(|_| "Expected a three-axis spectrum tile.")?;
            let bulk = bulk
                .into_dimensionality::<Ix3>()
                .map_err(|_| "Expected a three-axis chemical tile.")?;
            let mut update = update;
            Zip::indexed(field)
                .and(bulk)
                .map_collect(|(i, j, k), &field, &bulk| {
                    update(field, bulk, (kx[i] + ky[j]) + kz[k])
                })
                .into_dyn()
        }
    };
    Ok(finite.then_some(output))
}
