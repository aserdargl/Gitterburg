use ndarray::ArrayViewD;

use crate::AXIS_COUNT;

/// Match the volume-percent rank used for generated implicit surfaces.
pub fn find_density_threshold(
    field_values: ArrayViewD<'_, f32>,
    mask: ArrayViewD<'_, bool>,
    density_pct: f64,
) -> Result<f32, &'static str> {
    if density_pct <= 0.0 || density_pct >= 100.0 {
        return Err("Relative density must be between 0 and 100.");
    }
    let mut values = masked_abs_values(field_values, mask)?;
    if values.is_empty() {
        return Err("Boundary mask contains no valid voxels.");
    }
    let target = ((density_pct / 100.0) * values.len() as f64).ceil() as usize;
    let index = target.saturating_sub(1).min(values.len() - 1);
    let (_, value, _) = values.select_nth_unstable_by(index, compare_f32);
    Ok(*value)
}

fn masked_abs_values(
    field_values: ArrayViewD<'_, f32>,
    mask: ArrayViewD<'_, bool>,
) -> Result<Vec<f32>, &'static str> {
    same_len(field_values.len(), mask.len())?;
    Ok(field_values
        .iter()
        .zip(mask.iter())
        .filter_map(|(value, inside)| inside.then_some(value.abs()))
        .collect())
}

pub(crate) fn compare_f32(left: &f32, right: &f32) -> std::cmp::Ordering {
    left.partial_cmp(right).unwrap_or(std::cmp::Ordering::Equal)
}

pub fn count_valid(mask: ArrayViewD<'_, bool>) -> usize {
    mask.iter().filter(|inside| **inside).count()
}

pub fn count_solid_voxels(
    field_values: ArrayViewD<'_, f32>,
    thickness_array: Option<ArrayViewD<'_, f32>>,
    thickness_scalar: Option<f64>,
    mask: ArrayViewD<'_, bool>,
    signed_field_override: Option<ArrayViewD<'_, f32>>,
) -> Result<usize, &'static str> {
    same_len(field_values.len(), mask.len())?;
    if let Some(signed_field) = signed_field_override {
        return count_signed_solid(signed_field, mask);
    }
    match thickness_array {
        Some(thickness) => count_array_thickness_solid(field_values, thickness, mask),
        None => {
            count_scalar_thickness_solid(field_values, thickness_scalar.unwrap_or(0.0) as f32, mask)
        }
    }
}

fn count_signed_solid(
    signed_field: ArrayViewD<'_, f32>,
    mask: ArrayViewD<'_, bool>,
) -> Result<usize, &'static str> {
    same_len(signed_field.len(), mask.len())?;
    Ok(signed_field
        .iter()
        .zip(mask.iter())
        .filter(|(value, inside)| **inside && **value <= 0.0)
        .count())
}

fn count_array_thickness_solid(
    field_values: ArrayViewD<'_, f32>,
    thickness: ArrayViewD<'_, f32>,
    mask: ArrayViewD<'_, bool>,
) -> Result<usize, &'static str> {
    same_len(field_values.len(), thickness.len())?;
    Ok(field_values
        .iter()
        .zip(thickness.iter())
        .zip(mask.iter())
        .filter(|((value, limit), inside)| **inside && value.abs() <= **limit)
        .count())
}

fn count_scalar_thickness_solid(
    field_values: ArrayViewD<'_, f32>,
    thickness: f32,
    mask: ArrayViewD<'_, bool>,
) -> Result<usize, &'static str> {
    Ok(field_values
        .iter()
        .zip(mask.iter())
        .filter(|(value, inside)| **inside && value.abs() <= thickness)
        .count())
}

pub fn density_value(solid_count: usize, total_valid: usize) -> f64 {
    if total_valid == 0 {
        0.0
    } else {
        solid_count as f64 / total_valid as f64
    }
}

pub fn solid_volume(
    solid_count: usize,
    cells: [f32; AXIS_COUNT],
    dims: [f32; AXIS_COUNT],
    counts: [usize; AXIS_COUNT],
) -> f64 {
    let voxel = (cells[0] * dims[0] / counts[0] as f32)
        * (cells[1] * dims[1] / counts[1] as f32)
        * (cells[2] * dims[2] / counts[2] as f32);
    solid_count as f64 * voxel as f64
}

fn same_len(left: usize, right: usize) -> Result<(), &'static str> {
    if left != right {
        return Err("Array sizes must match.");
    }
    Ok(())
}
