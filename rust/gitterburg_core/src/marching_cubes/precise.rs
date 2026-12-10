use std::collections::HashMap;

use super::{CORNER_OFFSETS, EDGE_CORNERS, EDGE_SLOTS, TRI_TABLE};

/// Contour a C-order scalar grid with double-precision physical coordinates.
pub fn extract_precise_triangle_grid(
    values: &[f32],
    shape: [usize; 3],
    origin: [f64; 3],
    spacing: [f64; 3],
) -> Result<(Vec<f64>, Vec<i32>), String> {
    let [nx, ny, nz] = shape;
    if shape.into_iter().any(|n| n < 2)
        || nx.checked_mul(ny).and_then(|n| n.checked_mul(nz)) != Some(values.len())
        || !origin.into_iter().all(f64::is_finite)
        || !spacing.into_iter().all(|d| d.is_finite() && d > 0.0)
    {
        return Err("Invalid precise contour grid.".into());
    }
    let stride_x = ny * nz;
    let offsets = CORNER_OFFSETS.map(|[x, y, z]| x * stride_x + y * nz + z);
    let mut vertices = Vec::new();
    let mut faces = Vec::new();
    let mut bottom = HashMap::new();
    let mut top = HashMap::new();
    for z in 0..nz - 1 {
        for x in 0..nx - 1 {
            for y in 0..ny - 1 {
                let base = x * stride_x + y * nz + z;
                let corners = offsets.map(|offset| f64::from(values[base + offset]));
                // The positive corners select the same ambiguous cases as
                // the structured hexahedral contour used for planar caps.
                let case = corners.iter().enumerate().fold(0, |bits, (i, &value)| {
                    bits | (usize::from(value >= 0.0) << i)
                });
                for &edge in TRI_TABLE[case].iter().take_while(|&&edge| edge >= 0) {
                    let edge = edge as usize;
                    let (dx, dy, dz, axis) = EDGE_SLOTS[edge];
                    let key = 3 * (base + dx * stride_x + dy * nz + dz) + axis;
                    let slots = if dz == 0 { &mut bottom } else { &mut top };
                    let index = slots.entry(key).or_insert_with(|| {
                        let (mut a, mut b) = EDGE_CORNERS[edge];
                        if corners[a] > corners[b] {
                            std::mem::swap(&mut a, &mut b);
                        }
                        let t = -corners[a] / (corners[b] - corners[a]);
                        let cell = [x, y, z];
                        let start = CORNER_OFFSETS[a];
                        let end = CORNER_OFFSETS[b];
                        let point: [f64; 3] = std::array::from_fn(|axis| {
                            let p =
                                origin[axis] + (cell[axis] + start[axis]) as f64 * spacing[axis];
                            let q = origin[axis] + (cell[axis] + end[axis]) as f64 * spacing[axis];
                            p + t * (q - p)
                        });
                        let index = vertices.len() / 3;
                        vertices.extend(point);
                        index
                    });
                    faces.push(
                        i32::try_from(*index)
                            .map_err(|_| "Precise contour has too many vertices.")?,
                    );
                }
            }
        }
        std::mem::swap(&mut bottom, &mut top);
        top.clear();
    }
    Ok((vertices, faces))
}
