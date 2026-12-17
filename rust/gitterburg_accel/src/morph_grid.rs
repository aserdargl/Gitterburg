use crate::tpms_morph::{MorphField, MorphTransition, MorphVariant};
use crate::value_error;
use numpy::{IntoPyArray, PyArray3, PyReadonlyArray1};
use pyo3::prelude::*;

type MorphGrid<'py> = (
    Bound<'py, PyArray3<f64>>,
    Bound<'py, PyArray3<f64>>,
    Bound<'py, PyArray3<f64>>,
);

#[pyfunction]
pub fn sample_tpms_morph_grid<'py>(
    py: Python<'py>,
    axes: [PyReadonlyArray1<'py, f64>; 3],
    materials: [String; 2],
    cells: [f64; 2],
    variant: &str,
    axis: usize,
    interval: [f64; 2],
    amplitude: f64,
    phase_target: usize,
    phase_shift: [f64; 3],
    fixed_blend: Option<f64>,
    periods: Option<[f64; 3]>,
    geometry: Option<([f64; 5], bool)>,
) -> PyResult<MorphGrid<'py>> {
    let variant = match variant {
        "Normal" => MorphVariant::Normal,
        "Phased" => MorphVariant::Phased,
        "TransitionPhase" => MorphVariant::TransitionPhase,
        "Gyroid" => MorphVariant::FirstMaterial,
        "Diamond" => MorphVariant::SecondMaterial,
        _ => return Err(value_error("Unknown Morph variant.")),
    };
    let phase_material = phase_target
        .checked_sub(1)
        .ok_or_else(|| value_error("Unknown phase target."))?;
    let field = MorphField::with_periods(
        [&materials[0], &materials[1]],
        [cells[0]; 3],
        periods.unwrap_or([cells[1]; 3]),
        MorphTransition {
            axis,
            variant,
            interval,
            fixed_blend,
            amplitude,
            phase_material,
            phase_shift,
        },
        geometry,
    )
    .map_err(value_error)?;
    let [x, y, z] = &axes;
    let axes = [x.as_slice()?, y.as_slice()?, z.as_slice()?];
    let grid = py
        .allow_threads(|| field.sample_grid(axes))
        .map_err(value_error)?;
    Ok((
        grid.distance.into_pyarray_bound(py),
        grid.blend.into_pyarray_bound(py),
        grid.phase.into_pyarray_bound(py),
    ))
}
