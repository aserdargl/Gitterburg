use rayon::prelude::*;

use crate::research_lattice;

const BCC: &str = "BCC";
const FCC: &str = "FCC";
const OCTET_TRUSS: &str = "Octet Truss";
const CUBIC: &str = "Cubic";
const TWO_PI: f32 = std::f32::consts::PI * 2.0;

type FieldEvaluator = fn(f32, f32, f32) -> f32;

const SUPPORTED_FIELDS: &[(&str, FieldEvaluator)] = &[
    (BCC, bcc),
    (FCC, fcc),
    (OCTET_TRUSS, octet_truss),
    (CUBIC, cubic),
];

/// Return all supported truss lattice family names in display order.
pub fn supported_names() -> Vec<&'static str> {
    let mut names: Vec<&'static str> = SUPPORTED_FIELDS.iter().map(|(name, _)| *name).collect();
    names.extend_from_slice(research_lattice::SUPPORTED_RESEARCH_LATTICES);
    names
}

/// Evaluate a supported strut-lattice distance field.
pub fn evaluate_field(name: &str, x: &[f32], y: &[f32], z: &[f32]) -> Option<Vec<f32>> {
    if let Some(evaluator) = evaluator_for(name) {
        return Some(
            x.par_iter()
                .zip(y)
                .zip(z)
                .map(|((x_value, y_value), z_value)| evaluator(*x_value, *y_value, *z_value))
                .collect(),
        );
    }
    research_lattice::evaluate_field(name, x, y, z)
}

fn evaluator_for(name: &str) -> Option<FieldEvaluator> {
    SUPPORTED_FIELDS
        .iter()
        .find_map(|(field_name, evaluator)| (*field_name == name).then_some(*evaluator))
}

fn periodic(value: f32) -> f32 {
    (value + std::f32::consts::PI).rem_euclid(TWO_PI) - std::f32::consts::PI
}

fn bcc_distance_squared(a: f32, b: f32) -> f32 {
    let wrapped_a = periodic(a);
    let wrapped_b = periodic(b);
    2.0 * (wrapped_a.powi(2) - wrapped_a * wrapped_b + wrapped_b.powi(2)) / 3.0
}

fn bcc(x: f32, y: f32, z: f32) -> f32 {
    let (xc, yc, zc) = (
        x - std::f32::consts::PI,
        y - std::f32::consts::PI,
        z - std::f32::consts::PI,
    );
    bcc_distance_squared(xc - yc, xc - zc)
        .min(bcc_distance_squared(xc + yc, xc + zc))
        .min(bcc_distance_squared(xc + yc, xc - zc))
        .min(bcc_distance_squared(xc - yc, xc + zc))
        .sqrt()
}

fn fcc_distance_squared(a: f32, b: f32) -> f32 {
    periodic(a).powi(2) / 2.0 + periodic(b).powi(2)
}

fn fcc(x: f32, y: f32, z: f32) -> f32 {
    fcc_distance_squared(x - y, z)
        .min(fcc_distance_squared(x + y, z))
        .min(fcc_distance_squared(x - z, y))
        .min(fcc_distance_squared(x + z, y))
        .min(fcc_distance_squared(y - z, x))
        .min(fcc_distance_squared(y + z, x))
        .sqrt()
}

fn octet_truss(x: f32, y: f32, z: f32) -> f32 {
    bcc(x, y, z).min(fcc(x, y, z))
}

fn cubic_distance_squared(a: f32, b: f32) -> f32 {
    periodic(a).powi(2) + periodic(b).powi(2)
}

fn cubic(x: f32, y: f32, z: f32) -> f32 {
    cubic_distance_squared(y, z)
        .min(cubic_distance_squared(x, z))
        .min(cubic_distance_squared(x, y))
        .sqrt()
}

#[cfg(test)]
mod tests {
    use super::{evaluate_field, BCC, CUBIC, FCC, OCTET_TRUSS};

    #[test]
    fn evaluates_supported_lattices_at_the_cell_center() {
        for name in [BCC, FCC, OCTET_TRUSS, CUBIC] {
            let values = evaluate_field(name, &[0.0], &[0.0], &[0.0]).unwrap();
            assert!(values[0].is_finite());
        }
    }

    #[test]
    fn rejects_unknown_lattice() {
        assert!(evaluate_field("Unknown", &[0.0], &[0.0], &[0.0]).is_none());
    }
}
