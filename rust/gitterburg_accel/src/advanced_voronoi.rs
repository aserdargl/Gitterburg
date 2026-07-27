use rayon::prelude::*;

const AXIS_COUNT: usize = 3;

/// Evaluate the exact gap between the two lowest weighted power distances.
pub fn evaluate_field(points: &[f32], seeds: &[f32], weights: &[f32]) -> Result<Vec<f32>, String> {
    validate_inputs(points, seeds, weights)?;
    Ok(points
        .par_chunks_exact(AXIS_COUNT)
        .map(|point| power_gap(point, seeds, weights))
        .collect())
}

fn validate_inputs(points: &[f32], seeds: &[f32], weights: &[f32]) -> Result<(), String> {
    if points.len() % AXIS_COUNT != 0 || seeds.len() != weights.len() * AXIS_COUNT {
        return Err("Weighted Voronoi arrays have incompatible shapes.".to_string());
    }
    if weights.len() < 2 {
        return Err("Weighted Voronoi requires at least two seeds.".to_string());
    }
    Ok(())
}

fn power_gap(point: &[f32], seeds: &[f32], weights: &[f32]) -> f32 {
    let mut nearest = f32::INFINITY;
    let mut second = f32::INFINITY;
    for (seed, weight) in seeds.chunks_exact(AXIS_COUNT).zip(weights) {
        let value = power_distance(point, seed, *weight);
        if value < nearest {
            (nearest, second) = (value, nearest);
        } else if value < second {
            second = value;
        }
    }
    second - nearest
}

fn power_distance(point: &[f32], seed: &[f32], weight: f32) -> f32 {
    let dx = point[0] - seed[0];
    let dy = point[1] - seed[1];
    let dz = point[2] - seed[2];
    dx * dx + dy * dy + dz * dz - weight
}

#[cfg(test)]
mod tests {
    use super::evaluate_field;

    #[test]
    fn weighted_gap_uses_power_distance_order() {
        let points = [0.0, 0.0, 0.0];
        let seeds = [0.1, 0.0, 0.0, 0.4, 0.0, 0.0, 0.8, 0.0, 0.0];
        let weights = [0.0, 0.2, 0.0];
        let values = evaluate_field(&points, &seeds, &weights).unwrap();
        assert!((values[0] - 0.05).abs() < 1.0e-6);
    }
}
