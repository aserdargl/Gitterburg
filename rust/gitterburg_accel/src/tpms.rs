use rayon::prelude::*;

const GYROID: &str = "Gyroid";
const SCHWARZ_PRIMITIVE: &str = "S. Primitive";
const SCHWARZ_DIAMOND_SURFACE: &str = "S. Diamond Surface";
const SCHWARZ_DIAMOND: &str = "S. Diamond";
const NEOVIUS: &str = "Neovius";
const LIDINOID: &str = "Lidinoid";
const IWP: &str = "IWP";
const FRD: &str = "FRD";
const PMY: &str = "PMY";
const FISCHER_KOCH_S: &str = "Fischer Koch S";
const FISCHER_KOCH_Y: &str = "Fischer Koch Y";
const SPLIT_P: &str = "Split P";
const TUBULAR_P: &str = "Tubular P";
const TUBULAR_G: &str = "Tubular G";
const SCHWARZ_CLP: &str = "Schwarz CLP";
const LONSDALEITE: &str = "Lonsdaleite";
const OCTO: &str = "Octo";
const SCHWARZ_H: &str = "Schwarz H";
const KP_MINIMAL: &str = "KP Minimal";
const BATWING: &str = "Batwing (genus 25)";
const MANTA: &str = "Manta (genus 19)";
const C_I2_Y: &str = "C(I₂−Y**) (PNS)";

pub(crate) type FieldEvaluator<T> = fn(T, T, T) -> T;

trait Trig:
    Copy + std::ops::Add<Output = Self> + std::ops::Sub<Output = Self> + std::ops::Mul<Output = Self>
{
    fn constant(value: f64) -> Self;
    fn sin(self) -> Self;
    fn cos(self) -> Self;
}

impl Trig for f32 {
    fn constant(value: f64) -> Self {
        value as f32
    }
    fn sin(self) -> Self {
        self.sin()
    }
    fn cos(self) -> Self {
        self.cos()
    }
}

/// A nodal value and its three analytic partial derivatives.
#[derive(Clone, Copy)]
pub(crate) struct FieldGradient {
    pub value: f64,
    pub partials: [f64; 3],
}

impl Trig for FieldGradient {
    fn constant(value: f64) -> Self {
        Self {
            value,
            partials: [0.0; 3],
        }
    }

    fn sin(self) -> Self {
        let (value, slope) = self.value.sin_cos();
        Self {
            value,
            partials: self.partials.map(|d| d * slope),
        }
    }

    fn cos(self) -> Self {
        let (slope, value) = self.value.sin_cos();
        Self {
            value,
            partials: self.partials.map(|d| -d * slope),
        }
    }
}

impl std::ops::Add for FieldGradient {
    type Output = Self;

    fn add(self, rhs: Self) -> Self {
        Self {
            value: self.value + rhs.value,
            partials: std::array::from_fn(|i| self.partials[i] + rhs.partials[i]),
        }
    }
}

impl std::ops::Sub for FieldGradient {
    type Output = Self;

    fn sub(self, rhs: Self) -> Self {
        Self {
            value: self.value - rhs.value,
            partials: std::array::from_fn(|i| self.partials[i] - rhs.partials[i]),
        }
    }
}

impl std::ops::Mul for FieldGradient {
    type Output = Self;

    fn mul(self, rhs: Self) -> Self {
        Self {
            value: self.value * rhs.value,
            partials: std::array::from_fn(|i| {
                self.partials[i] * rhs.value + self.value * rhs.partials[i]
            }),
        }
    }
}

const fn supported_fields<T: Trig>() -> [(&'static str, FieldEvaluator<T>); 22] {
    [
        (GYROID, gyroid),
        (SCHWARZ_PRIMITIVE, schwarz_primitive),
        (SCHWARZ_DIAMOND_SURFACE, schwarz_diamond_surface),
        (SCHWARZ_DIAMOND, schwarz_diamond),
        (NEOVIUS, neovius),
        (LIDINOID, lidinoid),
        (IWP, iwp),
        (FRD, frd),
        (PMY, pmy),
        (FISCHER_KOCH_S, fischer_koch_s),
        (FISCHER_KOCH_Y, fischer_koch_y),
        (SPLIT_P, split_p),
        (TUBULAR_P, tubular_p),
        (TUBULAR_G, tubular_g),
        (SCHWARZ_CLP, schwarz_clp),
        (LONSDALEITE, lonsdaleite),
        (OCTO, octo),
        (SCHWARZ_H, schwarz_h),
        (KP_MINIMAL, kp_minimal),
        (BATWING, batwing),
        (MANTA, manta),
        (C_I2_Y, c_i2_y),
    ]
}

/// Return all supported TPMS family names in display order.
pub fn supported_names() -> Vec<&'static str> {
    supported_fields::<f32>()
        .iter()
        .map(|(name, _)| *name)
        .collect()
}

/// Evaluate a supported TPMS field over equally sized coordinate arrays.
pub fn evaluate_field(name: &str, x: &[f32], y: &[f32], z: &[f32]) -> Option<Vec<f32>> {
    let evaluator = evaluator_for(name)?;
    Some(
        x.par_iter()
            .zip(y.par_iter())
            .zip(z.par_iter())
            .map(|((x_value, y_value), z_value)| evaluator(*x_value, *y_value, *z_value))
            .collect(),
    )
}

pub(crate) fn evaluator_for(name: &str) -> Option<FieldEvaluator<f32>> {
    evaluator(name)
}

pub(crate) fn gradient_evaluator_for(name: &str) -> Option<FieldEvaluator<FieldGradient>> {
    evaluator(name)
}

fn evaluator<T: Trig>(name: &str) -> Option<FieldEvaluator<T>> {
    supported_fields::<T>()
        .iter()
        .find_map(|(field_name, evaluator)| (*field_name == name).then_some(*evaluator))
}

fn gyroid<T: Trig>(x: T, y: T, z: T) -> T {
    x.sin() * y.cos() + y.sin() * z.cos() + z.sin() * x.cos()
}

fn schwarz_primitive<T: Trig>(x: T, y: T, z: T) -> T {
    x.cos() + y.cos() + z.cos()
}

fn schwarz_diamond_surface<T: Trig>(x: T, y: T, z: T) -> T {
    x.cos() * y.cos() * z.cos() - x.sin() * y.sin() * z.sin()
}

fn schwarz_diamond<T: Trig>(x: T, y: T, z: T) -> T {
    x.sin() * y.sin() * z.sin()
        + x.sin() * y.cos() * z.cos()
        + x.cos() * y.sin() * z.cos()
        + x.cos() * y.cos() * z.sin()
}

fn neovius<T: Trig>(x: T, y: T, z: T) -> T {
    T::constant(3.0) * (x.cos() + y.cos() + z.cos())
        + T::constant(4.0) * x.cos() * y.cos() * z.cos()
}

fn lidinoid<T: Trig>(x: T, y: T, z: T) -> T {
    x.sin() * (T::constant(2.0) * y).sin() * z.cos()
        + (T::constant(2.0) * x).sin() * y.cos() * z.sin()
        + x.cos() * y.sin() * (T::constant(2.0) * z).sin()
        - (T::constant(2.0) * x).cos() * (T::constant(2.0) * y).cos()
        - (T::constant(2.0) * x).cos() * (T::constant(2.0) * z).cos()
        - (T::constant(2.0) * y).cos() * (T::constant(2.0) * z).cos()
        + T::constant(0.3)
}

fn iwp<T: Trig>(x: T, y: T, z: T) -> T {
    T::constant(2.0) * (x.cos() * y.cos() + y.cos() * z.cos() + z.cos() * x.cos())
        - ((T::constant(2.0) * x).cos()
            + (T::constant(2.0) * y).cos()
            + (T::constant(2.0) * z).cos())
}

fn frd<T: Trig>(x: T, y: T, z: T) -> T {
    T::constant(4.0) * x.cos() * y.cos() * z.cos()
        - ((T::constant(2.0) * x).cos() * (T::constant(2.0) * y).cos()
            + (T::constant(2.0) * y).cos() * (T::constant(2.0) * z).cos()
            + (T::constant(2.0) * z).cos() * (T::constant(2.0) * x).cos())
}

fn pmy<T: Trig>(x: T, y: T, z: T) -> T {
    T::constant(2.0) * x.cos() * y.cos() * z.cos()
        + (T::constant(2.0) * x).sin() * y.sin()
        + (T::constant(2.0) * y).sin() * z.sin()
        + (T::constant(2.0) * z).sin() * x.sin()
}

fn fischer_koch_s<T: Trig>(x: T, y: T, z: T) -> T {
    (T::constant(2.0) * x).cos() * y.sin() * z.cos()
        + x.cos() * (T::constant(2.0) * y).cos() * z.sin()
        + x.sin() * y.cos() * (T::constant(2.0) * z).cos()
}

fn fischer_koch_y<T: Trig>(x: T, y: T, z: T) -> T {
    x.cos() * y.cos() * z.cos()
        + x.sin() * y.sin() * z.sin()
        + (T::constant(2.0) * x).sin() * y.sin()
        + x.cos() * (T::constant(2.0) * y).sin()
        + x.sin() * (T::constant(2.0) * z).sin()
        + (T::constant(2.0) * x).sin() * z.cos()
        + (T::constant(2.0) * y).sin() * z.sin()
        + y.cos() * (T::constant(2.0) * z).sin()
}

fn split_p<T: Trig>(x: T, y: T, z: T) -> T {
    T::constant(1.1)
        * ((T::constant(2.0) * x).sin() * y.cos() * z.sin()
            + (T::constant(2.0) * y).sin() * z.cos() * x.sin()
            + (T::constant(2.0) * z).sin() * x.cos() * y.sin())
        - T::constant(0.2)
            * ((T::constant(2.0) * x).cos() * (T::constant(2.0) * y).cos()
                + (T::constant(2.0) * y).cos() * (T::constant(2.0) * z).cos()
                + (T::constant(2.0) * z).cos() * (T::constant(2.0) * x).cos())
        - T::constant(0.4)
            * ((T::constant(2.0) * x).cos()
                + (T::constant(2.0) * y).cos()
                + (T::constant(2.0) * z).cos())
}

fn tubular_p<T: Trig>(x: T, y: T, z: T) -> T {
    x.cos() + y.cos() + z.cos()
        - T::constant(0.5) * (x.cos() * y.cos() + y.cos() * z.cos() + z.cos() * x.cos())
}

fn tubular_g<T: Trig>(x: T, y: T, z: T) -> T {
    gyroid(x, y, z)
        - T::constant(0.2)
            * ((T::constant(2.0) * x).cos()
                + (T::constant(2.0) * y).cos()
                + (T::constant(2.0) * z).cos())
}

fn schwarz_clp<T: Trig>(x: T, y: T, z: T) -> T {
    gyroid(x, y, z)
        + T::constant(0.3)
            * ((T::constant(2.0) * x).cos() * (T::constant(2.0) * y).cos()
                + (T::constant(2.0) * y).cos() * (T::constant(2.0) * z).cos()
                + (T::constant(2.0) * z).cos() * (T::constant(2.0) * x).cos())
}

fn lonsdaleite<T: Trig>(x: T, y: T, z: T) -> T {
    x.cos() * y.cos()
        + y.cos() * z.cos()
        + z.cos() * x.cos()
        + T::constant(0.5) * (x.cos() + y.cos() + z.cos())
}

fn octo<T: Trig>(x: T, y: T, z: T) -> T {
    T::constant(4.0) * (x.cos() * y.cos() + y.cos() * z.cos() + z.cos() * x.cos())
        - T::constant(3.0) * x.cos() * y.cos() * z.cos()
}

fn schwarz_h<T: Trig>(x: T, y: T, z: T) -> T {
    x.cos() + y.cos() + z.cos() + x.cos() * y.cos() + y.cos() * z.cos() + z.cos() * x.cos()
}

fn kp_minimal<T: Trig>(x: T, y: T, z: T) -> T {
    T::constant(0.5) * (x.cos() + y.cos() + z.cos()) + x.cos() * y.cos() * z.cos()
}

// Brakke model fits and the harmonic order are documented in core/tpms_nodal_fields.py.
fn batwing<T: Trig>(x: T, y: T, z: T) -> T {
    cubic_fourier(
        x,
        y,
        z,
        [-0.0069, 1.0, -0.0209, 0.0130, -0.0077, 0.0422, -0.0296],
    )
}

fn manta<T: Trig>(x: T, y: T, z: T) -> T {
    cubic_fourier(
        x,
        y,
        z,
        [-0.0641, 1.0, -0.2492, 0.0218, 0.0979, 0.0466, 0.0145],
    )
}

fn cubic_fourier<T: Trig>(x: T, y: T, z: T, [a, b, c, d, e, f, g]: [f64; 7]) -> T {
    let [a, b, c, d, e, f, g] = [a, b, c, d, e, f, g].map(T::constant);
    let (cx, cy, cz) = (x.cos(), y.cos(), z.cos());
    let (c2x, c2y, c2z) = (
        (T::constant(2.0) * x).cos(),
        (T::constant(2.0) * y).cos(),
        (T::constant(2.0) * z).cos(),
    );
    let (c3x, c3y, c3z) = (
        (T::constant(3.0) * x).cos(),
        (T::constant(3.0) * y).cos(),
        (T::constant(3.0) * z).cos(),
    );
    a * (cx + cy + cz)
        + b * cx * cy * cz
        + c * (cx * (c2y + c2z) + cy * (c2x + c2z) + cz * (c2x + c2y))
        + d * (c3x + c3y + c3z)
        + e * (cx * c2y * c2z + cy * c2x * c2z + cz * c2x * c2y)
        + f * (c3x * cy * cz + c3y * cx * cz + c3z * cx * cy)
        + g * (c3x * (c2y + c2z) + c3y * (c2x + c2z) + c3z * (c2x + c2y))
}

fn c_i2_y<T: Trig>(x: T, y: T, z: T) -> T {
    let (c2x, c2y, c2z) = (
        (T::constant(2.0) * x).cos(),
        (T::constant(2.0) * y).cos(),
        (T::constant(2.0) * z).cos(),
    );
    T::constant(2.0)
        * ((T::constant(2.0) * x).sin() * y.cos() * z.sin()
            + x.sin() * (T::constant(2.0) * y).sin() * z.cos()
            + x.cos() * y.sin() * (T::constant(2.0) * z).sin())
        + c2x * c2y
        + c2y * c2z
        + c2x * c2z
}

#[cfg(test)]
mod tests {
    use super::{evaluate_field, GYROID, SCHWARZ_PRIMITIVE};

    const TOLERANCE: f32 = 1.0e-6;

    #[test]
    fn evaluates_gyroid_reference_point() {
        let values = evaluate_field(GYROID, &[0.0], &[0.0], &[0.0]).unwrap();
        assert!(values[0].abs() < TOLERANCE);
    }

    #[test]
    fn evaluates_schwarz_primitive_reference_point() {
        let values = evaluate_field(SCHWARZ_PRIMITIVE, &[0.0], &[0.0], &[0.0]).unwrap();
        assert!((values[0] - 3.0).abs() < TOLERANCE);
    }

    #[test]
    fn rejects_unknown_surface() {
        assert!(evaluate_field("Unknown", &[0.0], &[0.0], &[0.0]).is_none());
    }
}
