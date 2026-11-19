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

type FieldEvaluator = fn(f32, f32, f32) -> f32;

const SUPPORTED_FIELDS: &[(&str, FieldEvaluator)] = &[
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
];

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

fn evaluator_for(name: &str) -> Option<FieldEvaluator> {
    SUPPORTED_FIELDS
        .iter()
        .find_map(|(field_name, evaluator)| (*field_name == name).then_some(*evaluator))
}

fn gyroid(x: f32, y: f32, z: f32) -> f32 {
    x.sin() * y.cos() + y.sin() * z.cos() + z.sin() * x.cos()
}

fn schwarz_primitive(x: f32, y: f32, z: f32) -> f32 {
    x.cos() + y.cos() + z.cos()
}

fn schwarz_diamond_surface(x: f32, y: f32, z: f32) -> f32 {
    x.cos() * y.cos() * z.cos() - x.sin() * y.sin() * z.sin()
}

fn schwarz_diamond(x: f32, y: f32, z: f32) -> f32 {
    x.sin() * y.sin() * z.sin()
        + x.sin() * y.cos() * z.cos()
        + x.cos() * y.sin() * z.cos()
        + x.cos() * y.cos() * z.sin()
}

fn neovius(x: f32, y: f32, z: f32) -> f32 {
    3.0 * (x.cos() + y.cos() + z.cos()) + 4.0 * x.cos() * y.cos() * z.cos()
}

fn lidinoid(x: f32, y: f32, z: f32) -> f32 {
    x.sin() * (2.0 * y).sin() * z.cos()
        + (2.0 * x).sin() * y.cos() * z.sin()
        + x.cos() * y.sin() * (2.0 * z).sin()
        - (2.0 * x).cos() * (2.0 * y).cos()
        - (2.0 * x).cos() * (2.0 * z).cos()
        - (2.0 * y).cos() * (2.0 * z).cos()
        + 0.3
}

fn iwp(x: f32, y: f32, z: f32) -> f32 {
    2.0 * (x.cos() * y.cos() + y.cos() * z.cos() + z.cos() * x.cos())
        - ((2.0 * x).cos() + (2.0 * y).cos() + (2.0 * z).cos())
}

fn frd(x: f32, y: f32, z: f32) -> f32 {
    4.0 * x.cos() * y.cos() * z.cos()
        - ((2.0 * x).cos() * (2.0 * y).cos()
            + (2.0 * y).cos() * (2.0 * z).cos()
            + (2.0 * z).cos() * (2.0 * x).cos())
}

fn pmy(x: f32, y: f32, z: f32) -> f32 {
    2.0 * x.cos() * y.cos() * z.cos()
        + (2.0 * x).sin() * y.sin()
        + (2.0 * y).sin() * z.sin()
        + (2.0 * z).sin() * x.sin()
}

fn fischer_koch_s(x: f32, y: f32, z: f32) -> f32 {
    (2.0 * x).cos() * y.sin() * z.cos()
        + x.cos() * (2.0 * y).cos() * z.sin()
        + x.sin() * y.cos() * (2.0 * z).cos()
}

fn fischer_koch_y(x: f32, y: f32, z: f32) -> f32 {
    x.cos() * y.cos() * z.cos()
        + x.sin() * y.sin() * z.sin()
        + (2.0 * x).sin() * y.sin()
        + x.cos() * (2.0 * y).sin()
        + x.sin() * (2.0 * z).sin()
        + (2.0 * x).sin() * z.cos()
        + (2.0 * y).sin() * z.sin()
        + y.cos() * (2.0 * z).sin()
}

fn split_p(x: f32, y: f32, z: f32) -> f32 {
    1.1 * ((2.0 * x).sin() * y.cos() * z.sin()
        + (2.0 * y).sin() * z.cos() * x.sin()
        + (2.0 * z).sin() * x.cos() * y.sin())
        - 0.2
            * ((2.0 * x).cos() * (2.0 * y).cos()
                + (2.0 * y).cos() * (2.0 * z).cos()
                + (2.0 * z).cos() * (2.0 * x).cos())
        - 0.4 * ((2.0 * x).cos() + (2.0 * y).cos() + (2.0 * z).cos())
}

fn tubular_p(x: f32, y: f32, z: f32) -> f32 {
    x.cos() + y.cos() + z.cos() - 0.5 * (x.cos() * y.cos() + y.cos() * z.cos() + z.cos() * x.cos())
}

fn tubular_g(x: f32, y: f32, z: f32) -> f32 {
    gyroid(x, y, z) - 0.2 * ((2.0 * x).cos() + (2.0 * y).cos() + (2.0 * z).cos())
}

fn schwarz_clp(x: f32, y: f32, z: f32) -> f32 {
    gyroid(x, y, z)
        + 0.3
            * ((2.0 * x).cos() * (2.0 * y).cos()
                + (2.0 * y).cos() * (2.0 * z).cos()
                + (2.0 * z).cos() * (2.0 * x).cos())
}

fn lonsdaleite(x: f32, y: f32, z: f32) -> f32 {
    x.cos() * y.cos() + y.cos() * z.cos() + z.cos() * x.cos() + 0.5 * (x.cos() + y.cos() + z.cos())
}

fn octo(x: f32, y: f32, z: f32) -> f32 {
    4.0 * (x.cos() * y.cos() + y.cos() * z.cos() + z.cos() * x.cos())
        - 3.0 * x.cos() * y.cos() * z.cos()
}

fn schwarz_h(x: f32, y: f32, z: f32) -> f32 {
    x.cos() + y.cos() + z.cos() + x.cos() * y.cos() + y.cos() * z.cos() + z.cos() * x.cos()
}

fn kp_minimal(x: f32, y: f32, z: f32) -> f32 {
    0.5 * (x.cos() + y.cos() + z.cos()) + x.cos() * y.cos() * z.cos()
}

// Brakke model fits and the harmonic order are documented in core/tpms_nodal_fields.py.
fn batwing(x: f32, y: f32, z: f32) -> f32 {
    cubic_fourier(
        x,
        y,
        z,
        [-0.0069, 1.0, -0.0209, 0.0130, -0.0077, 0.0422, -0.0296],
    )
}

fn manta(x: f32, y: f32, z: f32) -> f32 {
    cubic_fourier(
        x,
        y,
        z,
        [-0.0641, 1.0, -0.2492, 0.0218, 0.0979, 0.0466, 0.0145],
    )
}

fn cubic_fourier(x: f32, y: f32, z: f32, [a, b, c, d, e, f, g]: [f32; 7]) -> f32 {
    let (cx, cy, cz) = (x.cos(), y.cos(), z.cos());
    let (c2x, c2y, c2z) = ((2.0 * x).cos(), (2.0 * y).cos(), (2.0 * z).cos());
    let (c3x, c3y, c3z) = ((3.0 * x).cos(), (3.0 * y).cos(), (3.0 * z).cos());
    a * (cx + cy + cz)
        + b * cx * cy * cz
        + c * (cx * (c2y + c2z) + cy * (c2x + c2z) + cz * (c2x + c2y))
        + d * (c3x + c3y + c3z)
        + e * (cx * c2y * c2z + cy * c2x * c2z + cz * c2x * c2y)
        + f * (c3x * cy * cz + c3y * cx * cz + c3z * cx * cy)
        + g * (c3x * (c2y + c2z) + c3y * (c2x + c2z) + c3z * (c2x + c2y))
}

fn c_i2_y(x: f32, y: f32, z: f32) -> f32 {
    let (c2x, c2y, c2z) = ((2.0 * x).cos(), (2.0 * y).cos(), (2.0 * z).cos());
    2.0 * ((2.0 * x).sin() * y.cos() * z.sin()
        + x.sin() * (2.0 * y).sin() * z.cos()
        + x.cos() * y.sin() * (2.0 * z).sin())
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
